"""Fail-fast legible al construir el agente si el handshake con el Gateway falla (INV-A16).

`listar_tools()` se usa al construir el agente y debe **propagar** si el Gateway no responde o
rechaza en el borde. El transporte de `mcp` (task groups de anyio) suele enmascarar ese fallo como
un `CancelledError` crudo y opaco; el bridge lo traduce a `ConexionGatewayError` con la URL y la
causa, para que el operador sepa qué pasó (p. ej. [018]: falta el JWT de usuario en el borde).

Transporte MCP doblado: sin red ni gateway real.
"""

from __future__ import annotations

import asyncio

import pytest

import src.agent.clients.gateway_bridge as mod


class _TransporteCM:
    async def __aenter__(self):
        return ("r", "w")

    async def __aexit__(self, *exc):
        return False


def _bridge_con_sesion_que_falla(monkeypatch, excepcion: BaseException):
    """Monta un bridge cuyo `negotiate_auto` (apertura de sesión) lanza `excepcion`."""

    class _Sesion:
        def __init__(self, read, write):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def send_discover(self, version):  # pragma: no cover - no se llega
            return None

    async def _negotiate_que_falla(session):
        raise excepcion

    monkeypatch.setattr(mod, "streamable_http_client", lambda url, **_kw: _TransporteCM())
    monkeypatch.setattr(mod, "ClientSession", _Sesion)
    monkeypatch.setattr(mod, "negotiate_auto", _negotiate_que_falla)
    return mod.GatewayMcpBridge("http://agentgateway:3000/mcp", app_token="tok")


def test_handshake_fallido_se_traduce_a_conexion_gateway_error(monkeypatch):
    cliente = _bridge_con_sesion_que_falla(monkeypatch, RuntimeError("borde rechazó"))
    try:
        with pytest.raises(mod.ConexionGatewayError) as info:
            cliente.listar_tools()
    finally:
        cliente.cerrar()
    # El mensaje es accionable: nombra la URL del Gateway y la causa.
    assert "agentgateway:3000/mcp" in str(info.value)
    assert "borde rechazó" in str(info.value)


def test_cancellederror_opaco_del_teardown_tambien_se_traduce(monkeypatch):
    """El `CancelledError` del *teardown* de anyio (el síntoma real en Docker) NO debe escaparse
    crudo: también se envuelve en `ConexionGatewayError` legible."""
    cliente = _bridge_con_sesion_que_falla(monkeypatch, asyncio.CancelledError())
    try:
        with pytest.raises(mod.ConexionGatewayError):
            cliente.listar_tools()
    finally:
        cliente.cerrar()
