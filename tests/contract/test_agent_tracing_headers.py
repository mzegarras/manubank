"""Contrato de cabeceras de correlación de trazas en el egress MCP ([011]).

Verifica `contracts/propagacion-agente.md` (INV-A6): el cliente MCP envía `x-conversation-id`
(= `conversacionId`, dato no sensible) junto al `Authorization` de borde, y **nunca** el `sub`.
El `traceparent` (INV-A5) lo inyecta la instrumentación httpx cuando el tracing está activo; no se
ejercita aquí (dependería de OpenTelemetry y de un span activo).

Transporte MCP doblado: sin red ni gateway real.
"""

from __future__ import annotations

from typing import ClassVar

import mcp_types as _mcp_types
from mcp.shared.exceptions import MCPError

import src.agent.clients.gateway_bridge as mod_cuentas
import src.agent.clients.gateway_bridge as mod_tarjetas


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
            name = "x_tool"

        class _Listado:
            tools: ClassVar[list] = [_Tool()]

        return _Listado()

    async def call_tool(self, name, args):
        class _Resultado:
            structured_content: ClassVar[dict] = {"resultado": "ok", "cuentas": [], "tarjetas": []}
            isError = False

        return _Resultado()


def _capturar_headers(monkeypatch, mod, hacer_llamada):
    capturado: dict = {}

    def fake_transport(url, *, http_client=None, **_kw):
        capturado["headers"] = dict(http_client.headers) if http_client is not None else {}
        return _TransporteCM()

    monkeypatch.setattr(mod, "streamable_http_client", fake_transport)
    monkeypatch.setattr(mod, "ClientSession", _SesionFake)
    hacer_llamada()
    return capturado["headers"]


def test_cuentas_envia_x_conversation_id_y_no_el_sub(monkeypatch):
    cliente = mod_cuentas.GatewayMcpBridge(
        "http://agentgateway:3000/mcp", app_token="tok", conversacion_id="conv-xyz"
    )
    headers = _capturar_headers(
        monkeypatch,
        mod_cuentas,
        lambda: cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"}),
    )
    # httpx normaliza las claves a minúsculas.
    assert headers.get("x-conversation-id") == "conv-xyz"
    assert headers.get("authorization") == "Bearer tok"
    # Nunca el sub ni ningún otro dato sensible en las cabeceras.
    assert "cli-001" not in str(headers)
    assert "sub" not in {k.lower() for k in headers}


def test_tarjetas_envia_x_conversation_id(monkeypatch):
    cliente = mod_tarjetas.GatewayMcpBridge(
        "http://agentgateway:3000/mcp", app_token="tok", conversacion_id="conv-xyz"
    )
    headers = _capturar_headers(
        monkeypatch,
        mod_tarjetas,
        lambda: cliente.invocar("consultar_tarjetas_tool", {"jwt_usuario": "jwt"}),
    )
    assert headers.get("x-conversation-id") == "conv-xyz"


def test_sin_conversacion_id_no_rompe(monkeypatch):
    cliente = mod_cuentas.GatewayMcpBridge("http://agentgateway:3000/mcp", app_token="tok")
    headers = _capturar_headers(
        monkeypatch,
        mod_cuentas,
        lambda: cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"}),
    )
    assert "x-conversation-id" not in headers
    assert headers.get("authorization") == "Bearer tok"
