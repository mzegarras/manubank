"""Identidad del usuario por-petición mediante `ContextVar` [014].

El agente (cliente MCP + grafo) se construye **una vez** por proceso (singleton, RF-01), pero la
identidad del usuario cambia **por petición**. Para no re-construir las tools por usuario, el JWT de
la petición vive en este `ContextVar`: `main` lo fija al inicio de cada turno y el wrapper de tool
(`agent/tools/fabrica._run`) lo lee para inyectarlo como argumento `jwt_usuario` del `tools/call`.

Clave de diseño (FR-011): el JWT **no** se guarda en el cliente del Gateway ni en la sesión MCP; va
en los argumentos de cada llamada. Así una sesión compartida es **identidad-agnóstica** y no puede
filtrar el JWT de una petición a otra. Nunca es visible para el LLM (Principio IV): sigue excluido
del schema (`excluir_identidad`).
"""

from __future__ import annotations

from contextvars import ContextVar, Token

# Identidad del usuario de la petición en curso; `None` fuera de una petición.
jwt_actual: ContextVar[str | None] = ContextVar("jwt_actual", default=None)


def fijar(jwt_usuario: str | None) -> Token:
    """Fija el JWT de la petición en curso. Devuelve el token para `reset()`."""
    return jwt_actual.set(jwt_usuario)


def leer() -> str | None:
    """JWT de la petición en curso (o `None` si no se fijó)."""
    return jwt_actual.get()


def reset(token: Token) -> None:
    """Restaura el `ContextVar` al estado previo a `fijar()` (al terminar el turno)."""
    jwt_actual.reset(token)
