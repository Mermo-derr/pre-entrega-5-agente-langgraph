"""Grafo ReAct con memoria persistente.

    START -> modelo -> tools_condition -> herramientas -> modelo -> ... -> END
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.managed import RemainingSteps
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.prebuilt.tool_node import ToolInvocationError

from config import CHECKPOINTS_DB, LLM_MODEL, MAX_TURNOS
from database import ErrorBaseDatos
from tools import TOOLS

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = SystemMessage(
    """Eres un asistente de ventas que responde consultas sobre clientes y pedidos.

- Responde solo con datos obtenidos de las herramientas. Nunca inventes ids, montos ni productos.
- Si una herramienta devuelve un error temporal, repite la misma llamada una vez más.
- Si el error no es temporal, o si falta información o hay varios clientes posibles, no elijas por \
tu cuenta: explica qué encontraste y pide al usuario la aclaración que necesitas.
- Usa el historial para entender referencias como "¿y el último?".
- Responde en español, de forma breve, con los montos en pesos así: $14.500."""
)

SIN_PASOS = (
    "No pude completar la consulta dentro del límite de pasos. "
    "Prueba con una pregunta más acotada o dividida en partes."
)


class AgentState(MessagesState):
    """Estado del agente: `messages` (con el reducer add_messages) viene de MessagesState."""

    # Lo calcula LangGraph a partir de recursion_limit; no se guarda en SQLite.
    remaining_steps: RemainingSteps


def ultimos_turnos(messages: list[AnyMessage], maximo: int) -> list[AnyMessage]:
    """Conserva los últimos `maximo` turnos, para que el contexto no crezca sin límite.

    Corta siempre en un mensaje del usuario: así ningún resultado de herramienta
    queda separado de la llamada que lo pidió, algo que la API rechaza.
    """
    inicios = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
    return messages[inicios[-maximo] :] if len(inicios) > maximo else messages


def error_como_texto(error: Exception) -> str:
    """Convierte la excepción de una herramienta en una observación para el LLM.

    Así el error vuelve al modelo, que decide si reintenta o pide aclaraciones.
    """
    if isinstance(error, (ErrorBaseDatos, ToolInvocationError)):
        return f"Error: {error}"
    # Un fallo inesperado queda en el log; al modelo no se le muestran detalles internos.
    logger.error("Fallo inesperado en una herramienta", exc_info=error)
    return "Error: fallo interno de la herramienta. No es temporal."


def construir_grafo(
    checkpointer: BaseCheckpointSaver[Any], llm: BaseChatModel | None = None
) -> CompiledStateGraph:
    """Arma y compila el grafo. `llm` permite inyectar otro modelo (p. ej., uno simulado)."""
    modelo = (llm or ChatOpenAI(model=LLM_MODEL, temperature=0)).bind_tools(TOOLS)

    async def llamar_modelo(state: AgentState) -> dict[str, list[AIMessage]]:
        contexto = ultimos_turnos(state["messages"], MAX_TURNOS)
        respuesta = await modelo.ainvoke([SYSTEM_PROMPT, *contexto])
        # remaining_steps incluye el nodo actual. Pedir una herramienta exige dos más
        # (ejecutarla y leer el resultado): si no alcanzan, se cierra el turno con un
        # aviso en vez de terminar con GraphRecursionError.
        if respuesta.tool_calls and state["remaining_steps"] < 3:
            respuesta = AIMessage(SIN_PASOS)
        return {"messages": [respuesta]}

    workflow = StateGraph(AgentState)
    workflow.add_node("modelo", llamar_modelo)
    workflow.add_node("herramientas", ToolNode(TOOLS, handle_tool_errors=error_como_texto))

    workflow.add_edge(START, "modelo")
    # tools_condition devuelve "tools" si el modelo pidió una herramienta, o END si no.
    workflow.add_conditional_edges(
        "modelo", tools_condition, {"tools": "herramientas", END: END}
    )
    workflow.add_edge("herramientas", "modelo")  # cierra el ciclo ReAct

    return workflow.compile(checkpointer=checkpointer)


@asynccontextmanager
async def abrir_agente(
    ruta_db: Path = CHECKPOINTS_DB, llm: BaseChatModel | None = None
) -> AsyncIterator[CompiledStateGraph]:
    """Abre la base SQLite de checkpoints y entrega el agente listo para usar."""
    async with AsyncSqliteSaver.from_conn_string(str(ruta_db)) as checkpointer:
        yield construir_grafo(checkpointer, llm)
