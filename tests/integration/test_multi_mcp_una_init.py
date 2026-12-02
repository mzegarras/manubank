"""US4 / INV-A15 / SC-004 [014]: las tools de los 3 MCP se descubren en UNA sola init.

El Gateway multiplexa los 3 targets (cuentas/tarjetas/reclamos) tras una única URL, con nombres
prefijados por target. Verifica que tras **una** inicialización (un handshake) el bridge resuelve
los nombres base de las 3 capacidades (tolerando el prefijo) y los invoca sin aperturas adicionales.
"""

from __future__ import annotations

from typing import ClassVar

import mcp_types as _mcp_types
from mcp.shared.exceptions import MCPError

import src.agent.clients.gateway_bridge as mod

# Nombres publicados por el gateway, prefijados por target (como en el multi-target real).
_PUBLICADOS = [
    "mcp-cuentas_consultar_cuentas_tool",
    "mcp-tarjetas_consultar_tarjetas_tool",
    "mcp-reclamos_presentar_reclamo_tool",
]


class _TransporteCM:
    async def __aenter__(self):
        return ("r", "w")

    async def __aexit__(self, *exc):
        return False


class _SesionTresTargets:
    llamadas: ClassVar[list] = []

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
        def _tool(nombre):
            class _T:
                name = nombre
                description = "desc"
                input_schema: ClassVar[dict] = {"type": "object", "properties": {}}

            return _T()

        class _Listado:
            tools: ClassVar[list] = [_tool(n) for n in _PUBLICADOS]

        return _Listado()

    async def call_tool(self, name, args):
        _SesionTresTargets.llamadas.append(name)

        class _R:
            structured_content: ClassVar[dict] = {"resultado": "ok"}

        return _R()


def test_tres_mcp_descubiertos_y_resueltos_en_una_init(monkeypatch):
    _SesionTresTargets.llamadas = []
    aperturas = {"n": 0}

    def fake_transport(url, *, http_client=None, **_kw):
        aperturas["n"] += 1
        return _TransporteCM()

    monkeypatch.setattr(mod, "streamable_http_client", fake_transport)
    monkeypatch.setattr(mod, "ClientSession", _SesionTresTargets)

    cliente = mod.GatewayMcpBridge("http://agentgateway:3000/mcp", app_token="tok")
    defs = cliente.listar_tools()  # una sola init
    assert {d.name for d in defs} == set(_PUBLICADOS)

    # Los nombres base de las 3 capacidades se resuelven al nombre prefijado del target.
    for base in ("consultar_cuentas_tool", "consultar_tarjetas_tool", "presentar_reclamo_tool"):
        cliente.invocar(base, {"jwt_usuario": "jwt"})
    cliente.cerrar()

    assert _SesionTresTargets.llamadas == _PUBLICADOS  # cada base → su tool prefijada
    assert aperturas["n"] == 1  # SC-004: una sola init para las 3 capacidades
