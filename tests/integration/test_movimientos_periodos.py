"""Integration tests de selección de periodo (T028, [004]) — escenario E4.

Verifica, para cuenta y tarjeta, que: sin periodo se consulta el mes actual; un mes previo
concreto devuelve ese periodo (y no el actual); y un periodo futuro o inválido se comunica como
`periodo_invalido`. Reloj inyectado (AHORA = 2026-11-28) → el "mes actual" es 2026-11.
"""

from __future__ import annotations

import pytest

from src.agent.tools.consultar_cuentas import construir_tool as construir_cuentas
from src.agent.tools.consultar_movimientos_cuenta import (
    construir_tool as construir_tool_cuenta,
)
from src.agent.tools.consultar_movimientos_tarjeta import (
    construir_tool as construir_tool_tarjeta,
)
from src.agent.tools.consultar_tarjetas import construir_tool as construir_tarjetas
from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt


class _ToolConRef:
    """[015] Envuelve una tool de movimientos inyectando el `id_ref` (obligatorio) de un producto ya
    listado; un test puede sobreescribirlo pasando su propio `id_ref` en los argumentos."""

    def __init__(self, tool, id_ref):
        self._tool, self._id_ref = tool, id_ref

    def invoke(self, args):
        return self._tool.invoke({"id_ref": self._id_ref, **args})


@pytest.fixture
def tool_cuenta(core_demo_movimientos_cuenta):
    cliente = McpClientFake(core_demo_movimientos_cuenta)
    jwt = emitir_jwt("cli-001")
    id_ref = construir_cuentas(cliente, jwt_usuario=jwt).invoke({})["datos"]["cuentas"][0]["id_ref"]
    return _ToolConRef(construir_tool_cuenta(cliente, jwt_usuario=jwt), id_ref)


@pytest.fixture
def tool_tarjeta(core_demo_movimientos_tarjeta):
    cliente = McpTarjetasClientFake(core_demo_movimientos_tarjeta)
    jwt = emitir_jwt("cli-001")
    id_ref = construir_tarjetas(cliente, jwt_usuario=jwt).invoke({})["datos"]["tarjetas"][0][
        "id_ref"
    ]
    return _ToolConRef(construir_tool_tarjeta(cliente, jwt_usuario=jwt), id_ref)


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
