"""US1 / INV-A10 / SC-001 [014]: el bridge abre UNA sola sesión por proceso y la reutiliza.

Verifica que `listar_tools()` + N `invocar()` producen **un** solo handshake de transporte (no uno
por llamada) y que `cerrar()` detiene el bucle dedicado de forma ordenada (INV-A16).
"""

from __future__ import annotations

from typing import ClassVar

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
            structured_content: ClassVar[dict] = {"resultado": "ok", "cuentas": []}

        return _R()


def test_una_sola_sesion_para_listar_y_varias_invocaciones(monkeypatch):
    aperturas = {"n": 0}

    def fake_transport(url, *, http_client=None, **_kw):
        aperturas["n"] += 1
        return _TransporteCM()

    monkeypatch.setattr(mod, "streamable_http_client", fake_transport)
    monkeypatch.setattr(mod, "ClientSession", _SesionFake)

    cliente = mod.GatewayMcpBridge("http://agentgateway:3000/mcp", app_token="tok")
    cliente.listar_tools()  # primera apertura (descubrimiento)
    cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"})
    cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"})

    assert aperturas["n"] == 1  # SC-001: cero handshakes adicionales tras el primero
    assert cliente._hilo is not None and cliente._hilo.is_alive()

    cliente.cerrar()
    # INV-A16: cierre ordenado del bucle dedicado.
    assert cliente._hilo is None
    assert cliente._loop is None
