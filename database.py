"""Base de datos de pedidos simulada, en memoria."""

import asyncio
import unicodedata
from dataclasses import dataclass


class ErrorBaseDatos(Exception):
    """Error esperable de la base. Su mensaje está pensado para que lo lea el LLM."""


@dataclass(frozen=True)
class Cliente:
    id: int
    nombre: str
    ciudad: str


@dataclass(frozen=True)
class Item:
    producto: str
    cantidad: int
    precio_unitario: int


@dataclass(frozen=True)
class Pedido:
    id: int
    cliente_id: int
    fecha: str  # ISO 8601: ordenar por texto equivale a ordenar por fecha
    estado: str
    items: tuple[Item, ...]

    @property
    def total(self) -> int:
        return sum(item.cantidad * item.precio_unitario for item in self.items)


CLIENTES = (
    Cliente(102, "Lucía Fernández", "Rosario"),
    Cliente(104, "Martín Gómez", "Córdoba"),
    Cliente(105, "Carla Gómez", "Mendoza"),
    Cliente(107, "Diego Ruiz", "La Plata"),
    Cliente(109, "Sofía Paz", "Salta"),  # sin pedidos
)

PEDIDOS = (
    Pedido(5001, 102, "2026-08-14", "entregado", (Item("Teclado mecánico", 1, 4500),)),
    Pedido(5002, 104, "2026-08-20", "entregado", (Item("Monitor 27 pulgadas", 1, 52000),)),
    Pedido(5003, 105, "2026-09-03", "entregado", (Item("Webcam HD", 1, 9500),)),
    Pedido(5004, 102, "2026-09-30", "entregado", (Item("Mouse inalámbrico", 2, 1500),)),
    Pedido(5005, 107, "2026-10-11", "entregado", (Item("Impresora láser", 1, 31000),)),
    Pedido(5007, 104, "2026-11-05", "entregado", (Item("Soporte para monitor", 1, 8000),)),
    Pedido(5008, 107, "2026-11-18", "en camino", (Item("Resma de papel A4", 5, 1200),)),
    Pedido(
        5009,
        102,
        "2026-11-21",
        "en camino",
        (Item("Auriculares", 1, 6000), Item("Cable USB-C", 2, 500)),
    ),
)


def _normalizar(texto: str) -> str:
    """Pasa a minúsculas y quita tildes, para que 'gomez' encuentre 'Gómez'."""
    descompuesto = unicodedata.normalize("NFD", texto.casefold())
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


class BaseDatosPedidos:
    """Consultas asíncronas sobre los datos de arriba.

    Los pedidos del cliente 107 fallan la primera vez que se consultan. Así se
    puede ver, de forma reproducible, cómo el agente se recupera de un error.
    """

    def __init__(self) -> None:
        self._fallas_pendientes = {107}

    async def buscar_clientes(self, nombre: str) -> list[Cliente]:
        await self._latencia()
        palabras = _normalizar(nombre).split()
        return [c for c in CLIENTES if all(p in _normalizar(c.nombre) for p in palabras)]

    async def pedidos_de_cliente(self, cliente_id: int) -> list[Pedido]:
        """Devuelve los pedidos del cliente, del más antiguo al más reciente."""
        await self._latencia()
        if cliente_id in self._fallas_pendientes:
            self._fallas_pendientes.remove(cliente_id)
            raise ErrorBaseDatos(
                "La base de datos no respondió a tiempo (timeout). "
                "Es un error temporal: se puede repetir la misma consulta."
            )
        if not any(c.id == cliente_id for c in CLIENTES):
            raise ErrorBaseDatos(f"No existe ningún cliente con id {cliente_id}.")
        return sorted((p for p in PEDIDOS if p.cliente_id == cliente_id), key=lambda p: p.fecha)

    async def pedido(self, pedido_id: int) -> Pedido:
        await self._latencia()
        for pedido in PEDIDOS:
            if pedido.id == pedido_id:
                return pedido
        raise ErrorBaseDatos(f"No existe ningún pedido con id {pedido_id}.")

    @staticmethod
    async def _latencia() -> None:
        await asyncio.sleep(0.1)
