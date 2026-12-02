"""Eval estructural — Principio III: resultados autodescriptivos [006] (INV-R1/R3/R4).

Toda tool del agente devuelve `{estado, mensaje, datos}` con `mensaje` natural, no vacío y sin
detalles técnicos del origen; `error_origen` usa un mensaje genérico.
"""

from __future__ import annotations

from src.agent.tools.consultar_cuentas import construir_tool as t_cuentas
from src.agent.tools.consultar_movimientos_cuenta import construir_tool as t_mov_cuenta
from src.agent.tools.consultar_tarjetas import construir_tool as t_tarjetas
from tests.conftest import (
    McpClientFake,
    McpTarjetasClientFake,
    emitir_jwt,
)

_INTERNALS = ("traceback", "exception", "stack", "http", "none", "timeout", "errno", "{")


def _assert_forma(salida: dict) -> None:
    assert set(salida.keys()) == {"estado", "mensaje", "datos"}
    assert isinstance(salida["mensaje"], str) and salida["mensaje"].strip()
    assert isinstance(salida["datos"], dict)


def test_forma_cuentas_ok(core_demo):
    tool = t_cuentas(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-001"))
    _assert_forma(tool.invoke({}))


def test_forma_tarjetas_ok(core_demo_tarjetas):
    tool = t_tarjetas(McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001"))
    _assert_forma(tool.invoke({}))


def test_forma_movimientos_ok(core_demo_movimientos_cuenta):
    tool = t_mov_cuenta(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )
    _assert_forma(tool.invoke({}))


def test_sin_sesion_es_estado_propio(core_demo):
    tool = t_cuentas(McpClientFake(core_demo), jwt_usuario=None)
    salida = tool.invoke({})
    _assert_forma(salida)
    assert salida["estado"] == "no_autenticado"


def test_error_origen_mensaje_generico_sin_internals():
    class _Caido(McpClientFake):
        # [012] Hereda listar_tools() (definiciones del MCP real) y solo falla al invocar.
        def invocar(self, nombre_base, argumentos):
            return {"resultado": "error_origen", "cuentas": []}

    tool = t_cuentas(_Caido(), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    _assert_forma(salida)
    assert salida["estado"] == "error_origen"
    mensaje = salida["mensaje"].lower()
    for internal in _INTERNALS:
        assert internal not in mensaje, f"el mensaje de error filtra {internal!r}"
