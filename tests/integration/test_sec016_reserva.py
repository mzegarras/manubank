"""Reserva/captura en el core ([020], conservado por [029]).

[029] Retirado el step-up: ya no hay autorización out-of-band ni binding; `confirmar_pago` captura
directo la reserva. La reserva/captura del core se **conserva** (valida fondos, idempotencia, débito
durable):

- Fondos insuficientes ⇒ `fondos_insuficientes` **en la preparación**, sin crear un pago capturable
  (INV-020-4).
- Con fondos ⇒ se registra la reserva (fuente de verdad durable) y se **captura** por `payment_id` en
  la primera confirmación (el core ejecuta con lo que guardó, INV-020-3).
"""

from __future__ import annotations

from decimal import Decimal

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from tests.conftest import McpClientFake, emitir_jwt

ORIGEN = "0011-2233-4455-1234"
BENEFICIARIO = "0099-8877-6655-4321"


def _core_saldo(saldo: str) -> CoreCuentasFake:
    return CoreCuentasFake(
        {
            "cli-001": [
                Cuenta(
                    numero_cuenta=ORIGEN,
                    tipo=TipoCuenta.ahorros,
                    moneda="PEN",
                    saldo_disponible=Decimal(saldo),
                    estado=EstadoCuenta.activa,
                )
            ]
        }
    )


def _preparar(client: McpClientFake, jwt: str) -> dict:
    id_ref = client.invocar("consultar_cuentas_tool", {"jwt_usuario": jwt})["cuentas"][0]["id_ref"]
    return client.invocar(
        "preparar_pago_tool",
        {
            "jwt_usuario": jwt,
            "id_ref": id_ref,
            "beneficiario": BENEFICIARIO,
            "importe": "200.00",
            "moneda": "PEN",
            "concepto": "arriendo",
        },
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
    client = McpClientFake(core=_core_saldo("1530.75"))  # saldo > 200.00
    jwt = emitir_jwt("cli-001")
    prep = _preparar(client, jwt)
    assert prep["resultado"] == "pago_preparado"
    pid = prep["payment_id"]
    # La reserva ya existe en el core tras preparar (fuente de verdad durable).
    assert pid in client._core._reservas
    assert client._core._reservas[pid].estado == "registrada"

    # [030] confirmar emite el enlace; el banco captura a la vuelta (simulado con core.capturar).
    assert (
        client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})["resultado"]
        == "requiere_autorizacion"
    )
    client._core.capturar(jwt_usuario=jwt, payment_id=pid)
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["resultado"] == "pago_realizado"
    assert client._core._reservas[pid].estado == "capturada"
    assert client._core._pagos_ejecutados == 1


def test_captura_usa_la_instruccion_guardada():
    # El folio proviene de la reserva del core; el handler no reenvía importe/beneficiario a la captura.
    client = McpClientFake(core=_core_saldo("1530.75"))
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    folio = client._core.capturar(jwt_usuario=jwt, payment_id=pid)
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["folio"] == folio == client._core._reservas[pid].folio
