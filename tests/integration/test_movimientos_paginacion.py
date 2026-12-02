"""Integration tests de paginación y confirmación de periodo (T006/T015/T017, [007]).

Verifica, a nivel de tool del agente (handler real + core en memoria), los invariantes de 007:
- >10 ⇒ 10 más recientes + `hay_mas`; =10 y <10 ⇒ todos sin oferta (US1).
- continuación con `desde` sin solape; `desde ≥ total` ⇒ página vacía + `ok`; clamp de `desde<0` (US2).
- `periodo_asumido` verdadero sin mes indicado, falso con mes indicado (US3).
- no regresión de pertenencia ([005]): número ajeno ⇒ `no_pertenece` sin paginar.

Reloj inyectado (AHORA = 2026-11-28) → el "mes actual" es 2026-11.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from src.agent.tools.consultar_cuentas import construir_tool as construir_cuentas
from src.agent.tools.consultar_movimientos_cuenta import (
    construir_tool as construir_tool_cuenta,
)
from src.agent.tools.consultar_movimientos_tarjeta import (
    construir_tool as construir_tool_tarjeta,
)
from src.agent.tools.consultar_tarjetas import construir_tool as construir_tarjetas
from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, MovimientoCuenta, TipoCuenta
from src.mcp_tarjetas.clients.core_tarjetas import CoreTarjetasFake
from src.mcp_tarjetas.models import EstadoTarjeta, MovimientoTarjeta, Tarjeta, TipoTarjeta
from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt

AHORROS = "0011-2233-4455-1234"
AJENA_CUENTA = "0022-2233-4455-5555"
CREDITO = "4111-1111-1111-1234"


class _ToolConRef:
    """[015] Envuelve una tool de movimientos inyectando el `id_ref` (obligatorio) de un producto ya
    listado; un test puede sobreescribirlo pasando su propio `id_ref` en los argumentos."""

    def __init__(self, tool, id_ref):
        self._tool, self._id_ref = tool, id_ref

    def invoke(self, args):
        return self._tool.invoke({"id_ref": self._id_ref, **args})


def _movs_cuenta(numero: str, anio: int, mes: int, n: int) -> list[MovimientoCuenta]:
    # n movimientos con días 1..n (y horas distintas) → recencia determinista por fecha/hora.
    return [
        MovimientoCuenta(
            numero_cuenta=numero,
            fecha_hora=datetime(anio, mes, d, 9, d % 60),
            glosa=f"Movimiento {d:02d}/{mes:02d}",
            moneda="PEN",
            importe=Decimal("-10.00"),
            saldo=Decimal("100.00"),
        )
        for d in range(1, n + 1)
    ]


def _movs_tarjeta(numero: str, anio: int, mes: int, n: int) -> list[MovimientoTarjeta]:
    return [
        MovimientoTarjeta(
            numero_tarjeta=numero,
            fecha_hora=datetime(anio, mes, d, 10, d % 60),
            glosa=f"Consumo {d:02d}/{mes:02d}",
            moneda="PEN",
            importe=Decimal("-10.00"),
            saldo=Decimal("-10.00"),
        )
        for d in range(1, n + 1)
    ]


@pytest.fixture
def tool_cuenta() -> object:
    core = CoreCuentasFake(
        cuentas_por_sub={
            "cli-001": [
                Cuenta(
                    numero_cuenta=AHORROS,
                    tipo=TipoCuenta.ahorros,
                    moneda="PEN",
                    saldo_disponible=Decimal("100.00"),
                    estado=EstadoCuenta.activa,
                ),
            ],
            "cli-003": [
                Cuenta(
                    numero_cuenta=AJENA_CUENTA,
                    tipo=TipoCuenta.ahorros,
                    moneda="PEN",
                    saldo_disponible=Decimal("50.00"),
                    estado=EstadoCuenta.activa,
                ),
            ],
        },
        movimientos_por_sub={
            # 12 en el mes actual (2026-11) y 3 en el mes previo (2026-10).
            "cli-001": _movs_cuenta(AHORROS, 2026, 11, 12) + _movs_cuenta(AHORROS, 2026, 10, 3),
            "cli-003": _movs_cuenta(AJENA_CUENTA, 2026, 11, 2),
        },
    )
    cliente = McpClientFake(core)
    jwt = emitir_jwt("cli-001")
    id_ref = construir_cuentas(cliente, jwt_usuario=jwt).invoke({})["datos"]["cuentas"][0]["id_ref"]
    return _ToolConRef(construir_tool_cuenta(cliente, jwt_usuario=jwt), id_ref)


@pytest.fixture
def tool_tarjeta() -> object:
    core = CoreTarjetasFake(
        tarjetas_por_sub={
            "cli-001": [
                Tarjeta(
                    numero_tarjeta=CREDITO,
                    tipo=TipoTarjeta.credito,
                    marca="visa",
                    moneda="PEN",
                    estado=EstadoTarjeta.activa,
                    compras_internet=True,
                    compras_extranjero=False,
                ),
            ],
        },
        movimientos_por_sub={"cli-001": _movs_tarjeta(CREDITO, 2026, 11, 12)},
    )
    cliente = McpTarjetasClientFake(core)
    jwt = emitir_jwt("cli-001")
    id_ref = construir_tarjetas(cliente, jwt_usuario=jwt).invoke({})["datos"]["tarjetas"][0][
        "id_ref"
    ]
    return _ToolConRef(construir_tool_tarjeta(cliente, jwt_usuario=jwt), id_ref)


# ---------- US1: 10 más recientes + hay_mas ----------


def test_us1_mas_de_diez_devuelve_diez_y_hay_mas(tool_cuenta):
    salida = tool_cuenta.invoke({})
    datos = salida["datos"]
    assert salida["estado"] == "ok"
    assert len(datos["movimientos"]) == 10
    assert datos["total"] == 12
    assert datos["hay_mas"] is True


def test_us1_orden_por_recencia_desc(tool_cuenta):
    movs = tool_cuenta.invoke({})["datos"]["movimientos"]
    fechas = [(m["fecha"], m["hora"]) for m in movs]
    assert fechas == sorted(fechas, reverse=True)
    # El más reciente es el día 12 de noviembre; el décimo mostrado, el día 3.
    assert movs[0]["fecha"] == "2026-11-12"
    assert movs[-1]["fecha"] == "2026-11-03"


def test_us1_menos_de_diez_devuelve_todos_sin_hay_mas(tool_cuenta):
    salida = tool_cuenta.invoke({"anio": 2026, "mes": 10})  # 3 movimientos
    datos = salida["datos"]
    assert salida["estado"] == "ok"
    assert len(datos["movimientos"]) == 3
    assert datos["total"] == 3
    assert datos["hay_mas"] is False


def test_us1_tarjeta_mas_de_diez(tool_tarjeta):
    datos = tool_tarjeta.invoke({})["datos"]
    assert len(datos["movimientos"]) == 10
    assert datos["total"] == 12
    assert datos["hay_mas"] is True


# ---------- US2: continuación ----------


def test_us2_continuacion_sin_solape(tool_cuenta):
    p1 = tool_cuenta.invoke({})["datos"]["movimientos"]
    salida2 = tool_cuenta.invoke({"desde": 10})
    p2 = salida2["datos"]["movimientos"]
    assert len(p2) == 2
    assert salida2["datos"]["hay_mas"] is False
    # Sin repetición: las fechas de la página 2 no están en la página 1.
    fechas1 = {(m["fecha"], m["hora"]) for m in p1}
    fechas2 = {(m["fecha"], m["hora"]) for m in p2}
    assert fechas1.isdisjoint(fechas2)
    # La página 2 son los más antiguos (días 2 y 1 de noviembre).
    assert sorted(m["fecha"] for m in p2) == ["2026-11-01", "2026-11-02"]


def test_us2_desde_mayor_que_total_pagina_vacia_ok(tool_cuenta):
    salida = tool_cuenta.invoke({"desde": 99})
    assert salida["estado"] == "ok"
    assert salida["datos"]["movimientos"] == []
    assert salida["datos"]["hay_mas"] is False
    assert salida["datos"]["total"] == 12


def test_us2_desde_negativo_se_trata_como_cero(tool_cuenta):
    base = tool_cuenta.invoke({})["datos"]
    neg = tool_cuenta.invoke({"desde": -5})["datos"]
    assert [m["fecha"] for m in neg["movimientos"]] == [m["fecha"] for m in base["movimientos"]]


def test_us2_pertenencia_ajena_no_pagina(tool_cuenta):
    # [009] un id_ref que no resuelve (inventado/ajeno/expirado) ⇒ no_pertenece, sin paginar nada.
    salida = tool_cuenta.invoke({"id_ref": "acct_inventado_aaaaaaaaaaaaaaaaaaa"})
    assert salida["estado"] == "no_pertenece"
    assert salida["datos"]["movimientos"] == []


# ---------- US3: confirmación de periodo ----------


def test_us3_periodo_asumido_sin_mes(tool_cuenta):
    datos = tool_cuenta.invoke({})["datos"]
    assert datos["periodo_asumido"] is True
    assert datos["periodo"] == {"anio": 2026, "mes": 11}


def test_us3_periodo_no_asumido_con_mes(tool_cuenta):
    datos = tool_cuenta.invoke({"anio": 2026, "mes": 10})["datos"]
    assert datos["periodo_asumido"] is False
    assert datos["periodo"] == {"anio": 2026, "mes": 10}


def test_us3_tarjeta_periodo_asumido(tool_tarjeta):
    assert tool_tarjeta.invoke({})["datos"]["periodo_asumido"] is True
