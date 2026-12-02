"""Contrato agente→gateway (feature 002; portado a `GatewayMcpBridge` en [014]).

Verifica el contrato `contracts/agent-gateway-conexion.md` + `contracts/cliente-gateway.md` a nivel
del cliente HTTP real (`GatewayMcpBridge`), con el transporte MCP doblado (sin red ni gateway real):

- INV-A1: el único destino del cliente es la URL del gateway.
- INV-A2: el cliente envía la credencial de aplicación como cabecera `Authorization: Bearer`.
- INV-G3: el `jwt_usuario` se reenvía intacto como argumento de la tool.
- INV-A10 [014]: la sesión se abre UNA vez y se reutiliza (handshake único tras N invocaciones).
- FR-008 / SC-007: si el gateway falla o rechaza, se mapea a `error_origen` (sin propagar excepción).
"""

from __future__ import annotations

from typing import ClassVar

import mcp_types as _mcp_types
from mcp.shared.exceptions import MCPError

import src.agent.clients.gateway_bridge as mod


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

    async def send_discover(self, version):
        # Servidor legacy: no implementa `server/discover`. `negotiate_auto` degrada a `initialize`
        # (misma negociación que el gateway real cuando no soporta el protocolo moderno).
        raise MCPError(_mcp_types.METHOD_NOT_FOUND, "method not found")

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

    cliente = mod.GatewayMcpBridge("http://agentgateway:3000/mcp", app_token="tok-123")
    # [013] En producción las definiciones ya están memoizadas al construir el agente; aquí se siembra
    # la resolución de nombre para que `invocar` no vuelva a pedir `tools/list`.
    cliente._nombre_cache["consultar_cuentas_tool"] = "consultar_cuentas_tool"
    salida = cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt-del-usuario"})
    cliente.cerrar()

    assert salida["resultado"] == "ok"
    # INV-A1: el destino es el gateway, no el MCP.
    assert capturado["url"] == "http://agentgateway:3000/mcp"
    # INV-A2: credencial de aplicación como Bearer (httpx normaliza la clave en minúsculas).
    assert capturado["headers"].get("authorization") == "Bearer tok-123"
    # INV-G3: el JWT de usuario se reenvía intacto como argumento de la tool.
    assert capturado["args"]["jwt_usuario"] == "jwt-del-usuario"
    assert capturado["tool"] == "consultar_cuentas_tool"


def test_reutiliza_una_sola_sesion(monkeypatch):
    """INV-A10: dos invocaciones reutilizan la MISMA sesión (un solo handshake de transporte)."""
    _SesionFake.capturado = {}
    aperturas = {"n": 0}

    def fake_transport(url, *, http_client=None, **_kw):
        aperturas["n"] += 1
        return _TransporteCM()

    monkeypatch.setattr(mod, "streamable_http_client", fake_transport)
    monkeypatch.setattr(mod, "ClientSession", _SesionFake)

    cliente = mod.GatewayMcpBridge("http://agentgateway:3000/mcp", app_token="tok")
    cliente._nombre_cache["consultar_cuentas_tool"] = "consultar_cuentas_tool"
    cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"})
    cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"})
    cliente.cerrar()

    assert aperturas["n"] == 1  # una sola apertura de transporte para las dos invocaciones


def test_fallo_del_gateway_se_mapea_a_error_origen(monkeypatch):
    def fake_transport(url, *, http_client=None, **_kw):
        # Simula gateway caído o credencial rechazada (política apiKey mode strict).
        raise RuntimeError("gateway no disponible / credencial rechazada")

    monkeypatch.setattr(mod, "streamable_http_client", fake_transport)

    cliente = mod.GatewayMcpBridge("http://agentgateway:3000/mcp", app_token=None)
    salida = cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt-del-usuario"})
    cliente.cerrar()

    assert salida == {"resultado": "error_origen"}


def test_listar_tools_mapea_definiciones_del_cable(monkeypatch):
    """[012] Regresión: `_listar` lee el `Tool` real del SDK `mcp` (atributo `input_schema`).

    Esta ruta no la ejercitaban los otros tests (que solo invocan), y por eso pasó inadvertido un
    `t.inputSchema` que no existe en el modelo del SDK. Aquí se usa un `Tool` doble con los atributos
    reales (`name`, `description`, `input_schema`) y se verifica el mapeo a `DefinicionTool`.
    """

    class _Tool:
        name = "consultar_cuentas_tool"
        description = "desc del docstring"
        input_schema: ClassVar[dict] = {
            "type": "object",
            "properties": {"jwt_usuario": {"type": "string"}, "tipo": {"type": "string"}},
            "required": ["jwt_usuario"],
        }

    class _SesionListado(_SesionFake):
        async def list_tools(self):
            class _Listado:
                tools: ClassVar[list] = [_Tool()]

            return _Listado()

    monkeypatch.setattr(mod, "streamable_http_client", lambda *a, **k: _TransporteCM())
    monkeypatch.setattr(mod, "ClientSession", _SesionListado)

    cliente = mod.GatewayMcpBridge("http://agentgateway:3000/mcp", app_token="tok")
    defs = cliente.listar_tools()
    cliente.cerrar()

    assert len(defs) == 1
    assert defs[0].name == "consultar_cuentas_tool"
    assert defs[0].description == "desc del docstring"
    assert defs[0].input_schema["properties"].keys() == {"jwt_usuario", "tipo"}
