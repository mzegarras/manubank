"""Integración — reporte de flags de compras (T022) — escenario E3 del quickstart (US2).

Verifica que cada tarjeta reporta el estado de `compras_internet` y `compras_extranjero`
con tri-estado (True/False/None) y que no se mezclan entre tarjetas.
"""

from __future__ import annotations

from src.agent.tools.consultar_tarjetas import construir_tool
from src.mcp_tarjetas.clients.core_tarjetas import CoreTarjetasFake
from src.mcp_tarjetas.models import EstadoTarjeta, Tarjeta, TipoTarjeta
from tests.conftest import McpTarjetasClientFake, emitir_jwt


def _tool(core):
    return construir_tool(McpTarjetasClientFake(core), jwt_usuario=emitir_jwt("cli-700"))


def test_e3_reporta_flags_por_tarjeta_sin_mezclar():
    core = CoreTarjetasFake(
        {
            "cli-700": [
                Tarjeta(
                    numero_tarjeta="4111-0000-0000-0001",
                    tipo=TipoTarjeta.credito,
                    marca="visa",
                    moneda="PEN",
                    estado=EstadoTarjeta.activa,
                    compras_internet=True,
                    compras_extranjero=False,
                ),
                Tarjeta(
                    numero_tarjeta="4111-0000-0000-0002",
                    tipo=TipoTarjeta.debito,
                    marca="visa",
                    moneda="PEN",
                    estado=EstadoTarjeta.activa,
                    compras_internet=False,
                    compras_extranjero=False,
                ),
                Tarjeta(
                    numero_tarjeta="4111-0000-0000-0003",
                    tipo=TipoTarjeta.credito,
                    marca="amex",
                    moneda="USD",
                    estado=EstadoTarjeta.activa,
                    compras_internet=True,
                    compras_extranjero=None,  # no informado → "no disponible"
                ),
            ]
        }
    )
    salida = _tool(core).invoke({})
    assert salida["estado"] == "ok"
    # [008] El PAN ya no viaja en claro; se identifica cada tarjeta por su número enmascarado.
    por_masked = {t["masked"]: t for t in salida["datos"]["tarjetas"]}

    # [006] Principio VII: los flags llegan ya normalizados a texto desde la tool.
    t1 = por_masked["**** ***** ***** 0001"]
    assert (t1["compras_internet"], t1["compras_extranjero"]) == ("habilitada", "deshabilitada")

    t2 = por_masked["**** ***** ***** 0002"]
    assert (t2["compras_internet"], t2["compras_extranjero"]) == ("deshabilitada", "deshabilitada")

    t3 = por_masked["**** ***** ***** 0003"]
    assert (t3["compras_internet"], t3["compras_extranjero"]) == ("habilitada", "no disponible")
