"""[018] Token delegado entrante (cabecera `Authorization`) para la verificación resource-server.

El gateway, tras el canje OBO, adjunta el **token delegado** (`aud=manubank-mcp-<x>` + scope de
capacidad) al backend en `Authorization: Bearer`. El MCP lo verifica como resource server ANTES de
la lógica (INV-M1..M3). Se lee del `Context` de la petición MCP (la cabecera **no** figura en el
schema de la tool ni llega al LLM — Principio IV); fuera de una petición o sin cabecera devuelve
`None` y el llamador cae al `jwt_usuario` (modo prueba sin OBO, gating desactivado).

Es un helper puro (sin estado ni dependencias del transporte): recibe el mapeo de cabeceras del
`Context` (`ctx.headers`) y extrae el bearer. Case-insensitive y tolerante al prefijo `Bearer `.
"""

from __future__ import annotations

from typing import Any


def bearer_entrante(headers: Any) -> str | None:
    """Extrae el token de `Authorization` del mapeo de cabeceras (o `None`).

    `headers` suele ser el `ctx.headers` del `Context` MCP (mapeo case-insensitive) o `None` fuera
    de una petición. Acepta tanto `Bearer <token>` como el token pelado.
    """
    if headers is None:
        return None
    try:
        valor = headers.get("authorization") or headers.get("Authorization")
    except AttributeError:
        return None
    if not valor:
        return None
    partes = valor.split(" ", 1)
    if len(partes) == 2 and partes[0].lower() == "bearer":
        return partes[1].strip() or None
    return valor.strip() or None
