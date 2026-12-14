"""Agente de consultas sobre pedidos, por consola.

Uso:
    python main.py "¿Cuántos pedidos tuvo el cliente 102?"
    python main.py "¿Y el último?"                  # misma sesión: recuerda lo anterior
    python main.py "¿Y el último?" --thread otra    # otra sesión: no sabe de qué hablas
    python main.py --interactivo                    # chat (escribe 'salir' para terminar)
"""

import argparse
import asyncio
import sys

from langgraph.graph.state import CompiledStateGraph
from openai import OpenAIError

from config import LLM_MODEL
from graph import abrir_agente
from traza import ejecutar

COMANDOS_SALIDA = {"salir", "exit", "quit"}


async def responder(agente: CompiledStateGraph, pregunta: str, thread_id: str) -> bool:
    try:
        async for paso in ejecutar(agente, pregunta, thread_id):
            print(paso)
        return True
    except OpenAIError as e:
        print(f"[Error {type(e).__name__}] {e}", file=sys.stderr)
        return False


async def chat(agente: CompiledStateGraph, thread_id: str) -> None:
    print("Escribe tu pregunta y pulsa Enter. Escribe 'salir' (o pulsa Ctrl+C) para terminar.\n")
    while True:
        try:
            # input() bloquea, así que se ejecuta en un hilo para no frenar el event loop.
            pregunta = (await asyncio.to_thread(input, "Tú: ")).strip()
        except EOFError:
            break
        if pregunta.lower() in COMANDOS_SALIDA:
            break
        if pregunta:
            await responder(agente, pregunta, thread_id)
            print()


async def main() -> int:
    parser = argparse.ArgumentParser(description="Agente de consultas sobre pedidos")
    parser.add_argument("pregunta", nargs="*")
    parser.add_argument("--thread", default="principal", help="id de la conversación")
    parser.add_argument("--interactivo", action="store_true", help="abre un chat por consola")
    args = parser.parse_args()
    pregunta = " ".join(args.pregunta).strip()
    if bool(pregunta) == args.interactivo:
        parser.error("indica una pregunta o usa --interactivo")

    try:
        async with abrir_agente() as agente:
            print(f"Modelo: {LLM_MODEL} | thread_id: {args.thread}\n")
            if args.interactivo:
                await chat(agente, args.thread)
                return 0
            return 0 if await responder(agente, pregunta, args.thread) else 1
    except OpenAIError as e:  # p. ej., falta OPENAI_API_KEY al crear el modelo
        print(f"[Error {type(e).__name__}] {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        print("\nHasta luego.")
