"""Cliente real del MCP de Cuentas sobre streamable-http (vía MCP Gateway).

Implementa el protocolo `McpCuentasClient` llamando a la operación `consultar_cuentas_tool`
del servidor MCP. En producción `base_url` apunta al MCP Gateway, que proxya al MCP de
Cuentas (Principio IV: el agente nunca toca el core directamente).
"""

from __future__ import annotations

import asyncio
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


class McpCuentasHttp:
    def __init__(self, base_url: str) -> None:
        # p. ej. http://mcp-cuentas:8000/mcp (dev) o la URL del Gateway (producción)
        self._url = base_url

    def consultar_cuentas(self, *, jwt_usuario: str | None, tipo: str | None) -> dict:
        return asyncio.run(self._consultar(jwt_usuario, tipo))

    async def _consultar(self, jwt_usuario: str | None, tipo: str | None) -> dict:
        argumentos: dict[str, str] = {"jwt_usuario": jwt_usuario or ""}
        if tipo:
            argumentos["tipo"] = tipo

        async with (
            streamable_http_client(self._url) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            resultado = await session.call_tool("consultar_cuentas_tool", argumentos)
            return _extraer_dict(resultado)


def _extraer_dict(resultado) -> dict:
    """Obtiene el dict de salida del CallToolResult (structured o texto JSON)."""
    structured = getattr(resultado, "structured_content", None)
    if isinstance(structured, dict):
        return structured
    for bloque in getattr(resultado, "content", []) or []:
        texto = getattr(bloque, "text", None)
        if texto:
            try:
                return json.loads(texto)
            except json.JSONDecodeError:
                continue
    # Si el MCP reportó error de transporte, lo tratamos como fallo de origen.
    return {"resultado": "error_origen", "cuentas": []}
