"""Integration tests de selección de periodo (T028, [004]) — escenario E4.

Verifica, para cuenta y tarjeta, que: sin periodo se consulta el mes actual; un mes previo
concreto devuelve ese periodo (y no el actual); y un periodo futuro o inválido se comunica como
`periodo_invalido`. Reloj inyectado (AHORA = 2026-11-28) → el "mes actual" es 2026-11.
"""

from __future__ import annotations

import pytest

from src.agent.tools.consultar_movimientos_cuenta import (
    construir_tool as construir_tool_cuenta,
)
from src.agent.tools.consultar_movimientos_tarjeta import (
    construir_tool as construir_tool_tarjeta,
)
from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt


@pytest.fixture
def tool_cuenta(core_demo_movimientos_cuenta):
    return construir_tool_cuenta(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )


@pytest.fixture
def tool_tarjeta(core_demo_movimientos_tarjeta):
    return construir_tool_tarjeta(
        McpTarjetasClientFake(core_demo_movimientos_tarjeta), jwt_usuario=emitir_jwt("cli-001")
    )


def test_e4_cuenta_por_defecto_mes_actual(tool_cuenta):
    salida = tool_cuenta.invoke({})
    assert salida["estado"] == "ok"
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 11}
    assert all(m["fecha"].startswith("2026-11") for m in salida["datos"]["movimientos"])


def test_e4_cuenta_mes_previo(tool_cuenta):
    salida = tool_cuenta.invoke({"anio": 2026, "mes": 10})
    assert salida["estado"] == "ok"
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 10}
    assert salida["datos"]["movimientos"]
    assert all(m["fecha"].startswith("2026-10") for m in salida["datos"]["movimientos"])


def test_e4_cuenta_periodo_futuro_invalido(tool_cuenta):
    assert tool_cuenta.invoke({"anio": 2027, "mes": 1})["estado"] == "periodo_invalido"
    assert tool_cuenta.invoke({"anio": 2026, "mes": 13})["estado"] == "periodo_invalido"


def test_e4_tarjeta_por_defecto_mes_actual(tool_tarjeta):
    salida = tool_tarjeta.invoke({})
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 11}
    assert all(m["fecha"].startswith("2026-11") for m in salida["datos"]["movimientos"])


def test_e4_tarjeta_mes_previo(tool_tarjeta):
    salida = tool_tarjeta.invoke({"anio": 2026, "mes": 10})
    assert salida["estado"] == "ok"
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 10}
    assert all(m["fecha"].startswith("2026-10") for m in salida["datos"]["movimientos"])


def test_e4_tarjeta_periodo_futuro_invalido(tool_tarjeta):
    assert tool_tarjeta.invoke({"anio": 2027, "mes": 1})["estado"] == "periodo_invalido"
