"""Contrato D-ERR: un resultado de tool con `isError` se mapea a `error_origen` ([011]).

Verifica INV-A9 / INV-DATA-5: cuando el MCP señala un fallo de origen a nivel de protocolo MCP
(`isError=True`), el cliente del agente lo traduce a la forma `{resultado: error_origen, ...}`
propia de cada capacidad, sin propagar la excepción ni filtrar detalle técnico.

Transporte MCP doblado: sin red ni gateway real.
"""

from __future__ import annotations

from typing import ClassVar

import src.agent.clients.mcp_cuentas_http as mod_cuentas
import src.agent.clients.mcp_tarjetas_http as mod_tarjetas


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


async def _resolver_fake(session, nombre_base):
    return nombre_base


def test_cuentas_iserror_se_mapea_a_error_origen(monkeypatch):
    monkeypatch.setattr(mod_cuentas, "streamable_http_client", lambda *a, **k: _TransporteCM())
    monkeypatch.setattr(mod_cuentas, "ClientSession", _sesion_iserror())
    monkeypatch.setattr(mod_cuentas, "resolver_nombre_tool", _resolver_fake)

    cliente = mod_cuentas.McpCuentasHttp("http://agentgateway:3000/mcp", app_token="tok")
    salida = cliente.consultar_cuentas(jwt_usuario="jwt", tipo=None)

    assert salida == {"resultado": "error_origen", "cuentas": []}


def test_movimientos_cuenta_iserror_se_mapea_a_error_origen(monkeypatch):
    monkeypatch.setattr(mod_cuentas, "streamable_http_client", lambda *a, **k: _TransporteCM())
    monkeypatch.setattr(mod_cuentas, "ClientSession", _sesion_iserror())
    monkeypatch.setattr(mod_cuentas, "resolver_nombre_tool", _resolver_fake)

    cliente = mod_cuentas.McpCuentasHttp("http://agentgateway:3000/mcp", app_token="tok")
    salida = cliente.consultar_movimientos_cuenta(jwt_usuario="jwt", anio=None, mes=None, tipo=None)

    assert salida == {"resultado": "error_origen", "periodo": None, "movimientos": []}


def test_tarjetas_iserror_se_mapea_a_error_origen(monkeypatch):
    monkeypatch.setattr(mod_tarjetas, "streamable_http_client", lambda *a, **k: _TransporteCM())
    monkeypatch.setattr(mod_tarjetas, "ClientSession", _sesion_iserror())
    monkeypatch.setattr(mod_tarjetas, "resolver_nombre_tool", _resolver_fake)

    cliente = mod_tarjetas.McpTarjetasHttp("http://agentgateway:3000/mcp", app_token="tok")
    salida = cliente.consultar_tarjetas(jwt_usuario="jwt", tipo=None)

    assert salida == {"resultado": "error_origen", "tarjetas": []}
