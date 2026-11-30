"""Integración — flujo feliz y pertenencia (T010): E1, E3, E5 del quickstart."""

from __future__ import annotations

from src.agent.tools.consultar_cuentas import construir_tool
from tests.conftest import McpClientFake, emitir_jwt


def test_e1_cliente_con_cuentas(core_demo):
    tool = construir_tool(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    assert salida["estado"] == "ok"
    assert len(salida["datos"]["cuentas"]) == 1
    cuenta = salida["datos"]["cuentas"][0]
    assert cuenta["tipo"] == "ahorros"
    assert cuenta["moneda"] == "PEN"
    assert cuenta["estado"] == "activa"
    assert cuenta["saldo_disponible"] == "1530.75"


def test_e3_no_devuelve_cuentas_de_terceros(core_demo):
    # El cliente cli-002 no tiene cuentas; aunque "pida" las de otro, solo ve lo suyo.
    tool = construir_tool(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-002"))
    salida = tool.invoke({})
    assert salida["estado"] == "sin_cuentas"
    assert salida["datos"]["cuentas"] == []


def test_e5_cliente_sin_cuentas(core_demo):
    tool = construir_tool(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-002"))
    salida = tool.invoke({})
    assert salida["estado"] == "sin_cuentas"
