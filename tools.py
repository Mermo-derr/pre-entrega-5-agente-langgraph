"""Herramientas del agente.

El LLM elige qué herramienta usar leyendo solo el nombre, el docstring y la
descripción de los parámetros. Los errores no se capturan acá: los convierte en
texto el nodo de herramientas (ver `error_como_texto` en graph.py).
"""

from dataclasses import asdict
from typing import Annotated, Any

from langchain_core.tools import BaseTool, tool
from pydantic import Field

from database import BaseDatosPedidos

db = BaseDatosPedidos()


@tool
async def buscar_clientes(
    nombre: Annotated[
        str,
        Field(min_length=2, description="Nombre, apellido o ambos. Ejemplo: 'Lucía Fernández'"),
    ],
) -> dict[str, Any]:
    """Busca clientes por nombre o apellido y devuelve su id numérico.

    Úsala cuando el usuario mencione a un cliente por su nombre y todavía no
    conozcas su id, porque las consultas de pedidos solo aceptan el id. No hace
    falta si el usuario ya dio el número de cliente.

    Devuelve `coincidencias` (cuántos clientes se encontraron) y `clientes`, una
    lista con `id`, `nombre` y `ciudad`. Puede haber varias coincidencias si
    comparten apellido, o ninguna si el nombre no está registrado.
    """
    clientes = await db.buscar_clientes(nombre)
    return {"coincidencias": len(clientes), "clientes": [asdict(c) for c in clientes]}


@tool
async def buscar_pedidos(
    cliente_id: Annotated[int, Field(gt=0, description="Id numérico del cliente. Ejemplo: 102")],
) -> dict[str, Any]:
    """Consulta el resumen de pedidos de UN cliente a partir de su id numérico.

    Úsala para saber cuántos pedidos hizo un cliente, cuánto gastó en total o
    cuál fue su último pedido. Para comparar varios clientes, llámala una vez
    por cada uno.

    Devuelve `cliente_id`, `pedidos` (cantidad), `total` (suma en pesos de todos
    los pedidos) y `ultimo_pedido_id` (id del más reciente, o null si no tiene
    pedidos). No incluye productos, fechas ni estados: para eso usa
    `obtener_detalle_pedido` con el id del pedido.
    """
    pedidos = await db.pedidos_de_cliente(cliente_id)
    return {
        "cliente_id": cliente_id,
        "pedidos": len(pedidos),
        "total": sum(p.total for p in pedidos),
        "ultimo_pedido_id": pedidos[-1].id if pedidos else None,
    }


@tool
async def obtener_detalle_pedido(
    pedido_id: Annotated[int, Field(gt=0, description="Id numérico del pedido. Ejemplo: 5001")],
) -> dict[str, Any]:
    """Obtiene el detalle completo de UN pedido a partir de su id numérico.

    Úsala cuando el usuario pregunte qué productos incluía un pedido, en qué
    fecha se hizo, en qué estado está o cuánto costó. Si solo conoces al
    cliente, consigue antes el id del pedido con `buscar_pedidos`.

    Devuelve `id`, `cliente_id`, `fecha` (AAAA-MM-DD), `estado`, `items` (con
    `producto`, `cantidad` y `precio_unitario`) y `total` en pesos.
    """
    pedido = await db.pedido(pedido_id)
    return {**asdict(pedido), "total": pedido.total}


TOOLS: list[BaseTool] = [buscar_clientes, buscar_pedidos, obtener_detalle_pedido]
