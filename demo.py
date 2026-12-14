"""Prueba de ejecución: recorre los criterios de la consigna y guarda la traza.

Genera trazas/traza_ejemplo.json y trazas/traza_ejemplo.log.

Uso:
    python demo.py
"""

import asyncio
import json
import sys
from dataclasses import asdict
from datetime import datetime
from typing import Any

from openai import OpenAIError

from config import BASE_DIR, LLM_MODEL, RECURSION_LIMIT
from graph import abrir_agente
from traza import ejecutar

CARPETA_TRAZAS = BASE_DIR / "trazas"

# (thread_id, qué demuestra, preguntas de la sesión)
ESCENARIOS: list[tuple[str, str, list[str]]] = [
    (
        "memoria",
        "Ejemplo de la consigna: recuerda el contexto con el mismo thread_id",
        ["¿Cuántos pedidos tuvo el cliente 102 y cuál fue el total?", "¿Y el último?"],
    ),
    (
        "multi-paso",
        "Razonamiento multi-paso: encadena varias herramientas",
        [
            "¿Quién gastó más en total, Lucía Fernández o Martín Gómez? "
            "¿Y qué compró esa persona en su último pedido?"
        ],
    ),
    (
        "reintento",
        "Ciclo de retorno: la herramienta falla y el agente reintenta",
        ["¿Cuántos pedidos tuvo el cliente 107?"],
    ),
    (
        "aclaracion",
        "Ciclo de retorno: la información es ambigua y el agente pide aclaraciones",
        ["¿Cuánto gastó Gómez en total?", "Me refiero a Carla"],
    ),
]


async def main() -> None:
    log: list[str] = []
    sesiones: list[dict[str, Any]] = []

    def registrar(linea: str = "") -> None:
        print(linea)
        log.append(linea)

    inicio = datetime.now()
    registrar(f"Modelo: {LLM_MODEL} | recursion_limit: {RECURSION_LIMIT} | {inicio:%Y-%m-%d %H:%M}")

    for nombre, descripcion, preguntas in ESCENARIOS:
        # El sufijo evita continuar una conversación guardada en una corrida anterior.
        thread_id = f"{nombre}-{inicio:%Y%m%d%H%M%S}"
        registrar(f"\n=== {descripcion} ===\nthread_id: {thread_id}")
        turnos: list[dict[str, Any]] = []
        for pregunta in preguntas:
            registrar(f'\nUsuario: "{pregunta}"')
            pasos = []
            # La base se abre de nuevo en cada pregunta: lo que el agente recuerda
            # sale del archivo SQLite, no de la memoria del proceso.
            async with abrir_agente() as agente:
                async for paso in ejecutar(agente, pregunta, thread_id):
                    registrar(str(paso))
                    pasos.append(asdict(paso))
            llamadas = sum(p["tipo"] == "llamada" for p in pasos)
            registrar(f"(llamadas a herramientas: {llamadas})")
            turnos.append(
                {"usuario": pregunta, "llamadas_a_herramientas": llamadas, "pasos": pasos}
            )
        sesiones.append({"thread_id": thread_id, "descripcion": descripcion, "turnos": turnos})

    traza = {
        "modelo": LLM_MODEL,
        "recursion_limit": RECURSION_LIMIT,
        "fecha": inicio.isoformat(timespec="seconds"),
        "sesiones": sesiones,
    }
    CARPETA_TRAZAS.mkdir(exist_ok=True)
    (CARPETA_TRAZAS / "traza_ejemplo.json").write_text(
        json.dumps(traza, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (CARPETA_TRAZAS / "traza_ejemplo.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"\nTraza guardada en {CARPETA_TRAZAS}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        asyncio.run(main())
    except OpenAIError as e:
        sys.exit(f"[Error {type(e).__name__}] {e}")
