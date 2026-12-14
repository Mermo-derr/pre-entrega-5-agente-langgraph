"""Ejecuta una pregunta y registra cada paso del ciclo ReAct."""

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

from config import RECURSION_LIMIT


@dataclass(frozen=True)
class Paso:
    tipo: Literal["llamada", "observacion", "error", "respuesta"]
    contenido: Any  # argumentos, resultado de la herramienta o texto de la respuesta
    herramienta: str | None = None

    def __str__(self) -> str:
        match self.tipo:
            case "llamada":
                argumentos = ", ".join(f"{k}={v!r}" for k, v in self.contenido.items())
                return f"→ El agente decide usar la herramienta: {self.herramienta}({argumentos})"
            case "observacion":
                resultado = json.dumps(self.contenido, ensure_ascii=False)
                return f"→ {self.herramienta} devuelve: {resultado}"
            case "error":
                return f"→ {self.herramienta} falla: {self.contenido}"
            case "respuesta":
                return f"Respuesta: {self.contenido}"


def _pasos_de(mensaje: AnyMessage) -> list[Paso]:
    if isinstance(mensaje, AIMessage):
        if mensaje.tool_calls:
            return [Paso("llamada", c["args"], c["name"]) for c in mensaje.tool_calls]
        return [Paso("respuesta", mensaje.text)]
    if isinstance(mensaje, ToolMessage):
        if mensaje.status == "error":
            return [Paso("error", mensaje.text, mensaje.name)]
        return [Paso("observacion", json.loads(mensaje.text), mensaje.name)]
    return []


async def ejecutar(
    agente: CompiledStateGraph, pregunta: str, thread_id: str
) -> AsyncIterator[Paso]:
    """Envía la pregunta al agente y entrega los pasos a medida que ocurren."""
    config: RunnableConfig = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": RECURSION_LIMIT,
    }
    entradas: list[dict[str, Any] | None] = [{"messages": [HumanMessage(pregunta)]}]
    # Si la ejecución anterior se cortó a mitad de camino (Ctrl+C, caída de red), primero
    # se retoma desde el último checkpoint: entrada None = continuar donde quedó.
    if (await agente.aget_state(config)).next:
        entradas.insert(0, None)

    for entrada in entradas:
        async for actualizacion in agente.astream(entrada, config, stream_mode="updates"):
            for cambios in actualizacion.values():
                for mensaje in cambios["messages"]:
                    for paso in _pasos_de(mensaje):
                        yield paso
