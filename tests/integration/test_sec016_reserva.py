"""SEC-016 [020]: la instrucción de pago se **registra en el core** (reserva) antes de autorizar.

- Fondos insuficientes ⇒ `fondos_insuficientes` **en la preparación**, sin iniciar step-up ni crear un
  pago capturable (INV-020-4).
- Con fondos ⇒ se registra la reserva (fuente de verdad durable) y, tras aprobar y verificar el binding,
  se **captura** por `payment_id` (el core ejecuta con lo que guardó, INV-020-3).
"""

from __future__ import annotations

from decimal import Decimal

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from tests.conftest import McpClientFake, emitir_jwt
from tests.integration.test_pago_stepup import _core_cli001, _preparar


def _core_saldo(saldo: str) -> CoreCuentasFake:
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


def test_fondos_insuficientes_se_detiene_en_preparacion():
    client = McpClientFake(core=_core_saldo("50.00"))  # menos que el importe (200.00)
    jwt = emitir_jwt("cli-001")
    prep = _preparar(client, jwt)
    assert prep["resultado"] == "fondos_insuficientes"
    # No se preparó un pago: no hay payment_id confirmable ni reserva registrada.
    assert not prep.get("payment_id")
    assert client._core._reservas == {}


def test_con_fondos_se_registra_reserva_y_luego_se_captura():
    client = McpClientFake(core=_core_cli001())  # saldo 1530.75 > 200.00
    jwt = emitir_jwt("cli-001")
    prep = _preparar(client, jwt)
    assert prep["resultado"] == "pago_preparado"
    pid = prep["payment_id"]
    # La reserva ya existe en el core ANTES de autorizar (fuente de verdad durable).
    assert pid in client._core._reservas
    assert client._core._reservas[pid].estado == "registrada"

    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    client.autorizacion_pagos.aprobar(client.autorizacion_pagos.ultimo_device_code)
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["resultado"] == "pago_realizado"
    assert client._core._reservas[pid].estado == "capturada"
    assert client._core._pagos_ejecutados == 1


def test_captura_usa_la_instruccion_guardada_no_datos_del_token():
    # El folio proviene de la reserva del core; el handler no reenvía importe/beneficiario a la captura.
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    client.autorizacion_pagos.aprobar(client.autorizacion_pagos.ultimo_device_code)
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["folio"] == client._core._reservas[pid].folio
