# Pre-entrega 5: Agente de razonamiento cíclico con memoria persistente

Agente **ReAct** construido con **LangGraph** que responde consultas sobre clientes y pedidos. Decide por sí mismo qué herramienta usar, se recupera de los errores y recuerda la conversación en **SQLite**.

```mermaid
flowchart LR
    START([START]) --> modelo["modelo<br/>LLM + bind_tools"]
    modelo -->|"tools_condition: pidió una herramienta"| herramientas["herramientas<br/>ToolNode"]
    herramientas -->|observación| modelo
    modelo -->|"tools_condition: respuesta final"| FIN([END])
```

Después de cada nodo, el checkpointer guarda el estado en `checkpoints.db`.

## Estructura

| Archivo | Qué hace |
|---|---|
| `config.py` | Carga `.env` y centraliza los parámetros (modelo, `recursion_limit`, turnos de contexto) |
| `database.py` | Base de datos de pedidos simulada, asíncrona y en memoria |
| `tools.py` | Las tres herramientas con `@tool` |
| `graph.py` | Estado, nodos, `StateGraph` y checkpointer SQLite |
| `traza.py` | Ejecuta una pregunta y convierte los mensajes del grafo en pasos ReAct |
| `main.py` | Consola: una pregunta suelta o chat interactivo |
| `demo.py` | Prueba de ejecución; genera los archivos de `trazas/` |
| `trazas/` | Ejemplo de traza en `.json` y `.log` |

## Cómo levantar el entorno

Requisitos: Python 3.12 o superior (probado con 3.14) y una API key de OpenAI.

```powershell
# 1. Entorno
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Clave: copia la plantilla y completa OPENAI_API_KEY
copy .env.example .env

# 3. Prueba completa (regenera trazas/)
.\.venv\Scripts\python.exe demo.py

# 4. Preguntas propias
.\.venv\Scripts\python.exe main.py "¿Cuántos pedidos tuvo el cliente 102?"
.\.venv\Scripts\python.exe main.py "¿Y el último?"                  # recuerda la pregunta anterior
.\.venv\Scripts\python.exe main.py "¿Y el último?" --thread otra    # otra sesión: no tiene contexto
.\.venv\Scripts\python.exe main.py --interactivo
```

En Linux o macOS se usa `.venv/bin/python` en lugar de `.\.venv\Scripts\python.exe`.

| Variable | Obligatoria | Uso |
|---|---|---|
| `OPENAI_API_KEY` | sí | Modelo de chat |
| `LLM_MODEL` | no | Modelo de OpenAI (por defecto `gpt-4o-mini`) |

Si una variable ya existe en la terminal, tiene prioridad sobre la de `.env`. Para borrar la memoria del agente, elimina `checkpoints.db`.

## Cómo cumple los criterios

**Autonomía.** No hay rutas manuales: el LLM elige la herramienta a partir de los docstrings y `tools_condition` solo comprueba si pidió alguna. Las herramientas se complementan (nombre → id del cliente → id del pedido → detalle), así que las preguntas compuestas obligan a encadenarlas.

| Herramienta | Entrada | Devuelve |
|---|---|---|
| `buscar_clientes` | nombre o apellido | ids de los clientes que coinciden |
| `buscar_pedidos` | id del cliente | cantidad, total e id del último pedido |
| `obtener_detalle_pedido` | id del pedido | fecha, estado, productos y total |

**Ciclo de retorno.** Si una herramienta falla, `ToolNode` convierte la excepción en un mensaje para el LLM, que decide si reintenta o pide aclaraciones. Para poder verlo siempre, la base simulada falla a propósito la primera vez que se consultan los pedidos del cliente 107. También hay dos clientes de apellido Gómez, que obligan a preguntar a cuál se refiere el usuario.

**Resiliencia de estado.** `AsyncSqliteSaver` (la versión asíncrona de `SqliteSaver`) guarda un checkpoint por nodo, asociado al `thread_id`. `demo.py` cierra y vuelve a abrir la base entre una pregunta y la siguiente, de modo que el recuerdo sale del archivo y no de la RAM. Si una ejecución se corta a mitad de camino, la siguiente pregunta en ese `thread_id` primero retoma lo pendiente.

**Código limpio.** Type hints en todas las funciones y ejecución asíncrona de punta a punta: modelo, herramientas y checkpointer.

### Errores comunes que se evitan

- **Bucles infinitos:** `recursion_limit=10`, que permite hasta 4 rondas de herramientas. Si no alcanzan, el agente lo avisa en vez de terminar con `GraphRecursionError`.
- **Estado sucio:** al modelo se le envían solo los últimos 8 turnos. El historial completo sigue en SQLite.
- **Descripciones vagas:** cada docstring indica qué hace la herramienta, cuándo usarla, cuándo no y qué devuelve.

## Traza de ejemplo

Extracto de [`trazas/traza_ejemplo.log`](trazas/traza_ejemplo.log); la versión estructurada está en [`trazas/traza_ejemplo.json`](trazas/traza_ejemplo.json).

```
=== Ejemplo de la consigna: recuerda el contexto con el mismo thread_id ===
thread_id: memoria-20261213212708

Usuario: "¿Cuántos pedidos tuvo el cliente 102 y cuál fue el total?"
→ El agente decide usar la herramienta: buscar_pedidos(cliente_id=102)
→ buscar_pedidos devuelve: {"cliente_id": 102, "pedidos": 3, "total": 14500, "ultimo_pedido_id": 5009}
Respuesta: El cliente 102 tuvo 3 pedidos y el total gastado fue de $14.500.
(llamadas a herramientas: 1)

Usuario: "¿Y el último?"
→ El agente decide usar la herramienta: obtener_detalle_pedido(pedido_id=5009)
→ obtener_detalle_pedido devuelve: {"id": 5009, "cliente_id": 102, "fecha": "2026-11-21", "estado": "en camino", "items": [{"producto": "Auriculares", "cantidad": 1, "precio_unitario": 6000}, {"producto": "Cable USB-C", "cantidad": 2, "precio_unitario": 500}], "total": 7000}
Respuesta: El último pedido del cliente 102 fue el 21 de noviembre de 2026. Está en estado "en camino" y tuvo un total de $7.000. Incluía:

- 1 Auriculares a $6.000
- 2 Cable USB-C a $500 cada uno
(llamadas a herramientas: 1)

=== Ciclo de retorno: la herramienta falla y el agente reintenta ===
thread_id: reintento-20261213212708

Usuario: "¿Cuántos pedidos tuvo el cliente 107?"
→ El agente decide usar la herramienta: buscar_pedidos(cliente_id=107)
→ buscar_pedidos falla: Error: La base de datos no respondió a tiempo (timeout). Es un error temporal: se puede repetir la misma consulta.
→ El agente decide usar la herramienta: buscar_pedidos(cliente_id=107)
→ buscar_pedidos devuelve: {"cliente_id": 107, "pedidos": 2, "total": 37000, "ultimo_pedido_id": 5008}
Respuesta: El cliente 107 tuvo un total de 2 pedidos y gastó $37.000.
(llamadas a herramientas: 2)
```

El texto de las respuestas puede variar entre ejecuciones, porque lo redacta el modelo.
