"""Contrato D-ERR: un resultado de tool con `isError` se mapea a `error_origen` ([011]).

Verifica INV-A9 / INV-DATA-5: cuando el MCP señala un fallo de origen a nivel de protocolo MCP
(`isError=True`), el cliente del agente lo traduce a la forma `{resultado: error_origen, ...}`
propia de cada capacidad, sin propagar la excepción ni filtrar detalle técnico.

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


def _sesion_iserror():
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

        async def call_tool(self, name, args):
            # El MCP señaló un fallo de origen a nivel de protocolo.
            class _Resultado:
                isError = True
                structured_content = None
                content: ClassVar[list] = []

            return _Resultado()

    return _SesionFake


def _cliente_con_nombre(mod, base: str):
    """Cliente con la resolución de nombre ya sembrada (sin `tools/list`), para aislar el mapeo D-ERR."""
    cliente = mod.GatewayMcpBridge("http://agentgateway:3000/mcp", app_token="tok")
    cliente._nombre_cache[base] = base  # [013] evita que `invocar` pida `tools/list`
    return cliente


def test_cuentas_iserror_se_mapea_a_error_origen(monkeypatch):
    monkeypatch.setattr(mod_cuentas, "streamable_http_client", lambda *a, **k: _TransporteCM())
    monkeypatch.setattr(mod_cuentas, "ClientSession", _sesion_iserror())

    cliente = _cliente_con_nombre(mod_cuentas, "consultar_cuentas_tool")
    salida = cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"})

    assert salida == {"resultado": "error_origen"}


def test_movimientos_cuenta_iserror_se_mapea_a_error_origen(monkeypatch):
    monkeypatch.setattr(mod_cuentas, "streamable_http_client", lambda *a, **k: _TransporteCM())
    monkeypatch.setattr(mod_cuentas, "ClientSession", _sesion_iserror())

    cliente = _cliente_con_nombre(mod_cuentas, "consultar_movimientos_cuenta_tool")
    salida = cliente.invocar("consultar_movimientos_cuenta_tool", {"jwt_usuario": "jwt"})

    assert salida == {"resultado": "error_origen"}


def test_tarjetas_iserror_se_mapea_a_error_origen(monkeypatch):
    monkeypatch.setattr(mod_tarjetas, "streamable_http_client", lambda *a, **k: _TransporteCM())
    monkeypatch.setattr(mod_tarjetas, "ClientSession", _sesion_iserror())

    cliente = _cliente_con_nombre(mod_tarjetas, "consultar_tarjetas_tool")
    salida = cliente.invocar("consultar_tarjetas_tool", {"jwt_usuario": "jwt"})

    assert salida == {"resultado": "error_origen"}
