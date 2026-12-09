"""Contrato del MCP de pagos ([019]): INV-MP3 (gate VIII), MP4 (idempotencia), MP7 (no PII en la
salida) y MP13 (auditoría sin PII). Ejercita la cadena real handler→core/AS/vault con dobles."""

from __future__ import annotations

import json
import logging
from decimal import Decimal

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from tests.conftest import McpClientFake, emitir_jwt

ORIGEN = "0011-2233-4455-1234"
BENEFICIARIO = "0099-8877-6655-4321"


def _client() -> McpClientFake:
    return McpClientFake(
        core=CoreCuentasFake(
            {
                "cli-001": [
                    Cuenta(
                        numero_cuenta=ORIGEN,
                        tipo=TipoCuenta.ahorros,
                        moneda="PEN",
                        saldo_disponible=Decimal("1530.75"),
                        estado=EstadoCuenta.activa,
                    )
                ]
            }
        )
    )


def _preparar(client: McpClientFake, jwt: str) -> str:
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
    )["payment_id"]


def test_inv_mp7_salida_sin_numero_ni_beneficiario_en_claro():
    client = _client()
    jwt = emitir_jwt("cli-001")
    id_ref = client.invocar("consultar_cuentas_tool", {"jwt_usuario": jwt})["cuentas"][0]["id_ref"]
    prep = client.invocar(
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
    texto = json.dumps(prep, ensure_ascii=False)
    assert ORIGEN not in texto and BENEFICIARIO not in texto
    assert prep["resumen"]["origen_masked"] == "*** 1234"
    # El resumen solo expone campos enmascarados/mostrables (nunca el número ni el beneficiario completo).
    assert set(prep["resumen"]) == {
        "payment_id",
        "origen_masked",
        "beneficiario_masked",
        "importe",
        "moneda",
        "concepto",
    }


def test_inv_029_6_gate_core_no_se_ejecuta_sin_preparar():
    # [029] El gate del Principio VIII es el `payment_id` del two-step: confirmar con una referencia que
    # NO viene de un preparar válido ⇒ no_pertenece y el core NO se invoca.
    client = _client()
    jwt = emitir_jwt("cli-001")
    res = client.invocar(
        "confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": "pay_inexistente"}
    )
    assert res["resultado"] == "no_pertenece"
    assert client._core._pagos_ejecutados == 0


def test_inv_030_pollable_requiere_autorizacion_pendiente_realizado():
    # [030] confirmar es pollable: 1.ª llamada ⇒ requiere_autorizacion con el enlace del borde; mientras la
    # reserva sigue `registrada` ⇒ pago_pendiente; cuando el banco captura (vuelta verificada, aquí simulada
    # con core.capturar) ⇒ pago_realizado con folio; repetir ⇒ mismo folio (INV-030-13/15).
    client = _client()
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)
    r1 = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r1["resultado"] == "requiere_autorizacion"
    assert r1["url"].endswith(f"/pagar/{pid}") and r1["dominio"] == "pagos.manubank.test"
    r2 = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r2["resultado"] == "pago_pendiente" and "url" not in r2
    folio = client._core.capturar(jwt_usuario=jwt, payment_id=pid)  # simula la captura del banco
    r3 = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r3["resultado"] == "pago_realizado" and r3["folio"] == folio and "url" not in r3
    r4 = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r4["resultado"] == "pago_realizado" and r4["folio"] == folio


def test_inv_mp13_auditoria_sin_pii_y_folio_como_referencia(caplog):
    client = _client()
    jwt = emitir_jwt("cli-001")
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        pid = _preparar(client, jwt)
        client.invocar(
            "confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid}
        )  # requiere_autorizacion
        client._core.capturar(jwt_usuario=jwt, payment_id=pid)  # banco captura (simulado)
        res = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})

    lineas = [m for m in caplog.messages if m.startswith("auditoria ")]
    registros = [json.loads(m[len("auditoria ") :]) for m in lineas]
    assert registros, "debe auditar preparar y confirmar"

    blob = json.dumps(registros, ensure_ascii=False)
    # Sin PII: ni número/beneficiario, ni importe, ni URL, ni el sub en claro.
    for prohibido in (ORIGEN, BENEFICIARIO, "200.00", "cli-001", "https://", "arriendo"):
        assert prohibido not in blob
    # La capacidad (scope) se registra; el folio va como `referencia` del pago realizado (no PII).
    assert any(r["capacidad"] == "cuentas:pagos:preparar" for r in registros)
    realizado = [r for r in registros if r["resultado"] == "pago_realizado"]
    assert realizado and realizado[0]["referencia"] == res["folio"]
    assert all(r["sub_ref"].startswith("sub_") for r in registros)
