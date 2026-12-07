"""Unit del patrón registro/captura/cancelación del core fake ([020], contracts/core_reserva_captura.md).

Valida fondos (sin hold), idempotencia por `payment_id`, captura por instrucción guardada y cierre.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from src.mcp_cuentas.clients.core_cuentas import (
    CoreCuentasFake,
    CoreNoDisponible,
    FondosInsuficientes,
)
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from tests.conftest import emitir_jwt


def _core(saldo="1000.00") -> CoreCuentasFake:
    return CoreCuentasFake(
        {
            "cli-001": [
                Cuenta(
                    numero_cuenta="0011-2233-4455-1234",
                    tipo=TipoCuenta.ahorros,
                    moneda="PEN",
                    saldo_disponible=Decimal(saldo),
                    estado=EstadoCuenta.activa,
                )
            ]
        }
    )


def _registrar(core, pid="pay_1", importe="200.00"):
    return core.registrar(
        jwt_usuario=emitir_jwt("cli-001"),
        payment_id=pid,
        origen="0011-2233-4455-1234",
        beneficiario="0099-8877-6655-4321",
        importe=Decimal(importe),
        moneda="PEN",
        concepto="arriendo",
    )


def test_registrar_valida_fondos_sin_hold():
    core = _core("1000.00")
    _registrar(core)
    # Sin hold: el saldo disponible no cambia al registrar.
    assert core._datos["cli-001"][0].saldo_disponible == Decimal("1000.00")


def test_registrar_fondos_insuficientes():
    with pytest.raises(FondosInsuficientes):
        _registrar(_core("50.00"))


def test_registrar_es_idempotente():
    core = _core()
    ref1 = _registrar(core)
    ref2 = _registrar(core)  # mismo payment_id
    assert ref1 == ref2
    assert len(core._reservas) == 1


def test_capturar_devuelve_folio_y_es_idempotente():
    core = _core()
    _registrar(core)
    jwt = emitir_jwt("cli-001")
    folio1 = core.capturar(jwt_usuario=jwt, payment_id="pay_1", token_transaccion="tok")
    folio2 = core.capturar(jwt_usuario=jwt, payment_id="pay_1", token_transaccion="tok")
    assert folio1 == folio2
    assert core._pagos_ejecutados == 1


def test_capturar_requiere_token():
    core = _core()
    _registrar(core)
    with pytest.raises(CoreNoDisponible):
        core.capturar(jwt_usuario=emitir_jwt("cli-001"), payment_id="pay_1", token_transaccion="")


def test_capturar_sobre_reserva_cerrada_falla():
    core = _core()
    _registrar(core)
    jwt = emitir_jwt("cli-001")
    core.cancelar(jwt_usuario=jwt, payment_id="pay_1")
    with pytest.raises(CoreNoDisponible):
        core.capturar(jwt_usuario=jwt, payment_id="pay_1", token_transaccion="tok")


def test_cancelar_es_idempotente_y_cierra():
    core = _core()
    _registrar(core)
    jwt = emitir_jwt("cli-001")
    core.cancelar(jwt_usuario=jwt, payment_id="pay_1")
    core.cancelar(jwt_usuario=jwt, payment_id="pay_1")  # no falla
    assert core._reservas["pay_1"].estado == "cerrada"
