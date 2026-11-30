"""Contrato agente→gateway (T003 de la feature 002).

Verifica el contrato `contracts/agent-gateway-conexion.md` a nivel del cliente HTTP real
(`McpCuentasHttp`), con el transporte MCP doblado (sin red ni gateway real):

- INV-A1: el único destino del cliente es la URL del gateway.
- INV-A2: el cliente envía la credencial de aplicación como cabecera `Authorization: Bearer`.
- INV-G3: el `jwt_usuario` se reenvía intacto como argumento de la tool.
- FR-008 / SC-007: si el gateway falla o rechaza (credencial ausente/ inválida), se mapea a
  `error_origen` en lugar de propagar una excepción.
"""

from __future__ import annotations

from typing import ClassVar

import src.agent.clients.mcp_cuentas_http as mod


class _TransporteCM:
    """Doble del context manager de `streamable_http_client`: cede (read, write)."""

    async def __aenter__(self):
        return ("read-doble", "write-doble")

    async def __aexit__(self, *exc):
        return False


class _SesionFake:
    """Doble de `ClientSession`: registra la llamada y devuelve una salida estructurada."""

    capturado: ClassVar[dict] = {}

    def __init__(self, read, write):
        self._read = read
        self._write = write

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def initialize(self):
        return None

    async def list_tools(self):
        # El cliente resuelve el nombre real de la tool vía list_tools (gateway multi-target).
        class _Tool:
            name = "consultar_cuentas_tool"

        class _Listado:
            tools: ClassVar[list] = [_Tool()]

        return _Listado()

    async def call_tool(self, name, args):
        _SesionFake.capturado["tool"] = name
        _SesionFake.capturado["args"] = args

        class _Resultado:
            structured_content: ClassVar[dict] = {"resultado": "ok", "cuentas": []}

        return _Resultado()


def test_envia_credencial_y_destino_unico_es_el_gateway(monkeypatch):
    capturado: dict = {}
    _SesionFake.capturado = capturado

    def fake_transport(url, *, http_client=None, **_kw):
        capturado["url"] = url
        capturado["headers"] = dict(http_client.headers) if http_client is not None else {}
        return _TransporteCM()

    monkeypatch.setattr(mod, "streamable_http_client", fake_transport)
    monkeypatch.setattr(mod, "ClientSession", _SesionFake)

    cliente = mod.McpCuentasHttp("http://agentgateway:3000/mcp", app_token="tok-123")
    salida = cliente.consultar_cuentas(jwt_usuario="jwt-del-usuario", tipo=None)

    assert salida["resultado"] == "ok"
    # INV-A1: el destino es el gateway, no el MCP.
    assert capturado["url"] == "http://agentgateway:3000/mcp"
    # INV-A2: credencial de aplicación como Bearer (httpx normaliza la clave en minúsculas).
    assert capturado["headers"].get("authorization") == "Bearer tok-123"
    # INV-G3: el JWT de usuario se reenvía intacto como argumento de la tool.
    assert capturado["args"]["jwt_usuario"] == "jwt-del-usuario"
    assert capturado["tool"] == "consultar_cuentas_tool"


def test_fallo_del_gateway_se_mapea_a_error_origen(monkeypatch):
    def fake_transport(url, *, http_client=None, **_kw):
        # Simula gateway caído o credencial rechazada (política apiKey mode strict).
        raise RuntimeError("gateway no disponible / credencial rechazada")

    monkeypatch.setattr(mod, "streamable_http_client", fake_transport)

    cliente = mod.McpCuentasHttp("http://agentgateway:3000/mcp", app_token=None)
    salida = cliente.consultar_cuentas(jwt_usuario="jwt-del-usuario", tipo=None)

    assert salida == {"resultado": "error_origen", "cuentas": []}
