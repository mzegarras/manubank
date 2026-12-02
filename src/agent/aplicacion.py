"""Singleton de aplicación del agente [014].

El agente LangGraph y el **puente MCP** (`GatewayMcpBridge`) se instancian **una sola vez** al
arrancar el proceso, y las herramientas de los 3 MCP se descubren **una vez** (en esa construcción).
En cada petición, la identidad del usuario se inyecta de forma aislada vía `ContextVar`
(`contexto_identidad`), invisible para el LLM — ver `main`.

Esto evita reconstruir el grafo y repetir handshakes por petición (RF-01). Para un servidor de larga
vida, `obtener_app(constructor)` se llamaría en el *lifespan* de arranque; en el CLI/REPL actual se
llama una vez al inicio del proceso. `reiniciar()` existe solo para pruebas.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

_lock = threading.Lock()
_app: Any | None = None


def obtener_app(constructor: Callable[[], Any]) -> Any:
    """Devuelve la instancia única de aplicación, construyéndola la **primera** vez (doble-chequeo).

    `constructor` arma y devuelve lo que la app necesite (p. ej. `(agente, cliente, jwt)`); solo se
    invoca una vez por proceso, incluso ante llamadas concurrentes.
    """
    global _app
    if _app is None:
        with _lock:
            if _app is None:
                _app = constructor()
    return _app


def reiniciar() -> None:
    """Olvida la instancia construida (solo para pruebas; no cierra recursos)."""
    global _app
    with _lock:
        _app = None
