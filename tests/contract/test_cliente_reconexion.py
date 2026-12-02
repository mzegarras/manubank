"""US3 / INV-A13 [014]: reconexión transparente si la sesión cae.

Si una invocación falla por una caída transitoria de sesión/transporte (p. ej. reinicio del
Gateway), el bridge **reabre** la sesión y reintenta; el llamante no ve el corte si la reapertura
tiene éxito. Se comprueba que hubo una reapertura (dos aperturas de transporte) y que la segunda
tentativa responde ok.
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


def test_sesion_caida_se_reabre_y_reintenta(monkeypatch):
    estado = {"aperturas": 0, "intentos": 0}

    def fake_transport(url, *, http_client=None, **_kw):
        estado["aperturas"] += 1
        return _TransporteCM()

    class _Sesion:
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
            estado["intentos"] += 1
            if estado["intentos"] == 1:
                # La sesión "cayó" (reinicio del Gateway): corte transitorio de lectura.
                raise httpx.ReadTimeout("sesión caída")

            class _R:
                structured_content: ClassVar[dict] = {"resultado": "ok", "cuentas": []}

            return _R()

    monkeypatch.setattr(mod, "streamable_http_client", fake_transport)
    monkeypatch.setattr(mod, "ClientSession", _Sesion)

    cliente = mod.GatewayMcpBridge(
        "http://agentgateway:3000/mcp", app_token="tok", max_reintentos=3, backoff_base_seg=0.0
    )
    cliente._nombre_cache["consultar_cuentas_tool"] = "consultar_cuentas_tool"
    salida = cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"})
    cliente.cerrar()

    assert salida["resultado"] == "ok"
    assert estado["intentos"] == 2  # falla una vez, reintenta y responde
    assert estado["aperturas"] == 2  # INV-A13: hubo reapertura de la sesión
