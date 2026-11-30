"""Resolución del nombre real de una tool expuesta por el gateway (fix 003).

Con varios targets, **agentgateway puede prefijar** los nombres de tool por target (p. ej.
`mcp-cuentas_consultar_cuentas_tool`). El agente conoce el nombre "base" de la operación
(p. ej. `consultar_cuentas_tool`) pero no el prefijo ni el delimitador que añada el gateway.

Esta función pregunta al gateway qué tools publica (`list_tools`) y elige la que corresponde al
nombre base, tolerando cualquier prefijo. Si hay un único target (sin prefijo) devuelve el base
tal cual. Así el cliente invoca el nombre EXACTO que expone el gateway (Opción B) sin cablear el
formato del prefijo.
"""

from __future__ import annotations

from mcp import ClientSession


async def resolver_nombre_tool(session: ClientSession, base: str) -> str:
    """Devuelve el nombre de tool publicado por el gateway que corresponde a `base`."""
    listado = await session.list_tools()
    nombres = [t.name for t in listado.tools]

    # 1) Coincidencia exacta (un único target, sin prefijo).
    if base in nombres:
        return base
    # 2) Nombre prefijado por target: '<target><sep>consultar_cuentas_tool'.
    for nombre in nombres:
        if nombre.endswith(base):
            return nombre
    # 3) Último recurso: el base aparece como subcadena.
    for nombre in nombres:
        if base in nombre:
            return nombre
    # 4) No se encontró: se devuelve el base (el gateway responderá el error correspondiente).
    return base
