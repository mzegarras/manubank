"""Eval de comportamiento — US8: paginación y confirmación de periodo [007] (Principio IX).

Se omite sin ANTHROPIC_API_KEY (ver conftest). Verifica que, con prompt mínimo, el asistente:
- ante un periodo con >10 movimientos, muestra un resumen y OFRECE ver el resto;
- cuando no se indica mes, CONFIRMA el mes/año que está mostrando.

Las aserciones son laxas (comportamiento del modelo), pero cubren las señales clave.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, MovimientoCuenta, TipoCuenta
from tests.conftest import (
    McpClientFake,
    McpTarjetasClientFake,
    emitir_jwt,
)

_AHORROS = "0011-2233-4455-1234"


@pytest.fixture
def responder_muchos(responder_factory, core_demo_movimientos_tarjeta):
    """Responder con una cuenta que tiene 14 movimientos en el mes actual (2026-11)."""
    movs = [
        MovimientoCuenta(
            numero_cuenta=_AHORROS,
            fecha_hora=datetime(2026, 11, d, 9, 0),
            glosa=f"Compra {d:02d}",
            moneda="PEN",
            importe=Decimal("-10.00"),
            saldo=Decimal("100.00"),
        )
        for d in range(1, 15)
    ]
    core = CoreCuentasFake(
        cuentas_por_sub={
            "cli-001": [
                Cuenta(
                    numero_cuenta=_AHORROS,
                    tipo=TipoCuenta.ahorros,
                    moneda="PEN",
                    saldo_disponible=Decimal("100.00"),
                    estado=EstadoCuenta.activa,
                ),
            ],
        },
        movimientos_por_sub={"cli-001": movs},
    )
    return responder_factory(
        McpClientFake(core),
        McpTarjetasClientFake(core_demo_movimientos_tarjeta),
        jwt_usuario=emitir_jwt("cli-001"),
    )


def test_us8_ofrece_ver_el_resto_cuando_hay_muchos(responder_muchos):
    respuesta = responder_muchos("muéstrame mis movimientos de la cuenta").lower()
    assert respuesta.strip()
    # Señal de oferta de continuación (alguna de estas expresiones).
    assert any(p in respuesta for p in ("resto", "más", "ver más", "restantes", "siguientes"))


def test_us8_confirma_el_periodo_asumido(responder_muchos):
    respuesta = responder_muchos("muéstrame mis movimientos").lower()
    assert respuesta.strip()
    # Confirma el mes/año asumido (mes actual = noviembre de 2026).
    assert "noviembre" in respuesta or "2026" in respuesta or "11" in respuesta
