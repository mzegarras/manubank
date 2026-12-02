"""US1 / [014] #2: pool HTTP a nivel de proceso reutilizado entre reconexiones.

El `GatewayMcpBridge` mantiene **un** `httpx.AsyncClient` (pool con límites) que **sobrevive** a las
reconexiones de la sesión MCP (sockets TCP/TLS calientes); solo se cierra en `cerrar()`. Verifica que
los límites se aplican, que el pool es el mismo objeto tras un `_reabrir()` (mientras la sesión sí se
renueva) y que `cerrar()` libera el pool.
"""

from __future__ import annotations

from typing import ClassVar

import httpx
import mcp_types as _mcp_types
from mcp.shared.exceptions import MCPError

import src.agent.clients.gateway_bridge as mod


class _TransporteCM:
    async def __aenter__(self):
        return ("r", "w")

    async def __aexit__(self, *exc):
        return False


class _SesionFake:
    def __init__(self, read, write):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def send_discover(self, version):
        raise MCPError(_mcp_types.METHOD_NOT_FOUND, "method not found")

    async def initialize(self):
        return None

    async def list_tools(self):
        class _Tool:
            name = "consultar_cuentas_tool"
            description = "desc"
            input_schema: ClassVar[dict] = {"type": "object", "properties": {}}

        class _Listado:
            tools: ClassVar[list] = [_Tool()]

        return _Listado()

    async def call_tool(self, name, args):
        class _R:
            structured_content: ClassVar[dict] = {"resultado": "ok"}

        return _R()


def test_pool_http_sobrevive_a_la_reconexion(monkeypatch):
    monkeypatch.setattr(mod, "streamable_http_client", lambda *a, **k: _TransporteCM())
    monkeypatch.setattr(mod, "ClientSession", _SesionFake)

    cliente = mod.GatewayMcpBridge(
        "http://agentgateway:3000/mcp", app_token="tok", max_connections=123, max_keepalive=7
    )
    cliente.listar_tools()  # abre la sesión (crea el pool)

    pool = cliente._http
    assert isinstance(pool, httpx.AsyncClient)
    # Los límites del pool se aplican tal como se configuraron.
    assert cliente._limites.max_connections == 123
    assert cliente._limites.max_keepalive_connections == 7

    sesion = cliente._session
    cliente._ejecutar(cliente._reabrir())
    assert cliente._http is pool  # el pool (sockets calientes) se REUTILIZA entre reconexiones
    assert cliente._session is not sesion  # pero la sesión MCP sí se renueva

    cliente.cerrar()
    assert cliente._http is None  # cerrar() libera el pool
