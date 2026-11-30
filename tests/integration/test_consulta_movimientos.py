"""Integration tests de movimientos con dobles (T007, [004]).

Flujo tool del agente → handler real → core en memoria (sin Claude ni red). Cubre los escenarios
E1, E5, E6, E7, E9 de quickstart.md para movimientos de cuenta. E3 (tarjeta) se añade en US2.
E8 (fuera de alcance conversacional) y E10/E11 requieren Claude en vivo.
"""

from __future__ import annotations

from src.agent.tools.consultar_movimientos_cuenta import construir_tool
from src.agent.tools.consultar_movimientos_tarjeta import (
    construir_tool as construir_tool_tarjeta,
)
from src.mcp_cuentas.clients.core_cuentas import CoreNoDisponible
from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt


def test_e1_movimientos_cuenta_mes_actual(core_demo_movimientos_cuenta):
    """E1: cliente con movimientos en el mes actual → ok con campos correctos."""
    tool = construir_tool(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    assert salida["estado"] == "ok"
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 11}
    campos = {"numero_cuenta", "fecha", "hora", "glosa", "moneda", "importe", "saldo"}
    assert all(campos <= set(m) for m in salida["datos"]["movimientos"])


def test_e5_periodo_sin_movimientos(core_demo_movimientos_cuenta):
    """E5: un mes válido sin actividad → sin_movimientos."""
    tool = construir_tool(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({"anio": 2026, "mes": 9})  # septiembre sin movimientos
    assert salida["estado"] == "sin_movimientos"
    assert salida["datos"]["movimientos"] == []


def test_e6_pertenencia_no_devuelve_terceros(core_demo_movimientos_cuenta):
    """E6: cada cliente solo ve sus movimientos; no hay forma de pedir los de otro."""
    salida_a = construir_tool(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    ).invoke({})
    salida_b = construir_tool(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-002")
    ).invoke({})
    assert salida_a["estado"] == "ok"
    assert salida_b["estado"] == "sin_movimientos"
    assert salida_b["datos"]["movimientos"] == []


def test_e7_sin_autenticacion(core_demo_movimientos_cuenta):
    """E7: sin JWT válido → no_autenticado y no se consulta."""
    tool = construir_tool(McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=None)
    salida = tool.invoke({})
    assert salida["estado"] == "no_autenticado"


def test_e3_movimientos_tarjeta_mes_actual(core_demo_movimientos_tarjeta):
    """E3: consumos de tarjeta del mes actual → ok, movimientos de tarjeta (no de cuenta)."""
    tool = construir_tool_tarjeta(
        McpTarjetasClientFake(core_demo_movimientos_tarjeta), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    assert salida["estado"] == "ok"
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 11}
    assert all("numero_tarjeta" in m for m in salida["datos"]["movimientos"])
    assert all("numero_cuenta" not in m for m in salida["datos"]["movimientos"])


def test_e9_fallo_de_origen():
    """E9: el origen no responde → error_origen sin detalles técnicos."""

    class CoreFalla:
        def cuentas_del_usuario(self, **_):
            return []

        def movimientos_de_cuenta(self, **_):
            raise CoreNoDisponible("sin conexión")

    tool = construir_tool(McpClientFake(CoreFalla()), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    assert salida["estado"] == "error_origen"
