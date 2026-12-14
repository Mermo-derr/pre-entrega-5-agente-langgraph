"""Parámetros del agente. Las claves se leen de variables de entorno o de .env."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# No sobrescribe variables que ya existan en la terminal.
load_dotenv(BASE_DIR / ".env")

LLM_MODEL = os.getenv("LLM_MODEL") or "gpt-4o-mini"

# Archivo SQLite donde el checkpointer guarda el estado de cada conversación.
CHECKPOINTS_DB = BASE_DIR / "checkpoints.db"

# Techo de pasos del grafo por pregunta: corta cualquier bucle infinito.
# Con 10, el agente puede hacer hasta 4 rondas de herramientas antes de responder.
RECURSION_LIMIT = 10

# Turnos (pregunta + todo lo que generó) que se le envían al modelo.
# El historial completo queda en SQLite; esto solo limita el contexto.
MAX_TURNOS = 8
