"""Integración del pago con autorización step-up ([019]) vía el doble del MCP de Cuentas.

Cubre los escenarios del quickstart E1–E8 sobre la cadena real handler→core/AS/vault (con dobles):
preparar→confirmar→(AS aprueba)→realizado; declinar/pendiente/rechazo/expiración; idempotencia;
no_pertenece indistinguible; URL no permitida.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from tests.conftest import McpClientFake, emitir_jwt


def _core_cli001() -> CoreCuentasFake:
    return CoreCuentasFake(
        {
            "cli-001": [
                Cuenta(
                    numero_cuenta="0011-2233-4455-1234",
                    tipo=TipoCuenta.ahorros,
                    moneda="PEN",
                    saldo_disponible=Decimal("1530.75"),
                    estado=EstadoCuenta.activa,
                )
            ],
            "cli-002": [],
        }
    )


def _id_ref_de_cli001(client: McpClientFake, jwt: str) -> str:
    res = client.invocar("consultar_cuentas_tool", {"jwt_usuario": jwt})
    assert res["resultado"] == "ok"
    return res["cuentas"][0]["id_ref"]


def _preparar(client: McpClientFake, jwt: str, **over) -> dict:
    id_ref = over.pop("id_ref", None) or _id_ref_de_cli001(client, jwt)
    args = {
        "jwt_usuario": jwt,
        "id_ref": id_ref,
        "beneficiario": "0099-8877-6655-4321",
        "importe": "200.00",
        "moneda": "PEN",
        "concepto": "arriendo",
        **over,
    }
    return client.invocar("preparar_pago_tool", args)


def test_e1_pago_feliz_con_autorizacion_y_folio():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    prep = _preparar(client, jwt)
    assert prep["resultado"] == "pago_preparado"
    # El resumen va enmascarado: nunca el número/beneficiario completos (SEC-004 [019]).
    assert prep["resumen"]["origen_masked"] == "*** 1234"
    assert prep["resumen"]["beneficiario_masked"] == "*** 4321"
    pid = prep["payment_id"]

    # Primera confirmación: requiere autorización (la URL la consume el cliente, no el LLM).
    r1 = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r1["resultado"] == "requiere_autorizacion"
    assert r1["url"].startswith("https://")
    assert r1["dominio"] == "auth.manubank.test"

    # El cliente aprueba en el navegador; el MCP lo detecta por polling.
    client.autorizacion_pagos.aprobar(client.autorizacion_pagos.ultimo_device_code)
    r2 = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r2["resultado"] == "pago_realizado"
    assert r2["folio"].startswith("PAY-")
    assert client._core._pagos_ejecutados == 1


def test_e3_abrio_pero_no_aprueba_queda_pendiente():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    assert (
        client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})["resultado"]
        == "requiere_autorizacion"
    )
    # Sin aprobar: el polling devuelve pago_pendiente, nunca realizado; el core no se toca.
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["resultado"] == "pago_pendiente"
    assert client._core._pagos_ejecutados == 0


def test_e4_rechazo_en_el_as():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    client.autorizacion_pagos.rechazar(client.autorizacion_pagos.ultimo_device_code)
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["resultado"] == "pago_rechazado"
    assert "folio" not in r
    assert client._core._pagos_ejecutados == 0


def test_e5_expiracion_en_el_as():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    client.autorizacion_pagos.expirar(client.autorizacion_pagos.ultimo_device_code)
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["resultado"] == "pago_expirado"
    assert client._core._pagos_ejecutados == 0


def test_e6_idempotencia_replay_mismo_folio_una_ejecucion():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    client.autorizacion_pagos.aprobar(client.autorizacion_pagos.ultimo_device_code)
    folios = {
        client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})["folio"]
        for _ in range(3)
    }
    assert len(folios) == 1  # mismo folio en todos los reintentos
    assert client._core._pagos_ejecutados == 1  # el core ejecutó una sola vez


def test_e7a_origen_ajeno_o_inexistente_es_no_pertenece():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    r = _preparar(client, jwt, id_ref="acct_inexistente")
    assert r["resultado"] == "no_pertenece"


def test_e7b_payment_id_ajeno_es_no_pertenece_indistinguible():
    client = McpClientFake(core=_core_cli001())
    jwt1 = emitir_jwt("cli-001")
    pid = _preparar(client, jwt1)["payment_id"]
    # Otro titular intenta confirmar ese payment_id ⇒ no_pertenece, igual que uno inexistente.
    jwt2 = emitir_jwt("cli-002")
    ajeno = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt2, "payment_id": pid})
    inexistente = client.invocar(
        "confirmar_pago_tool", {"jwt_usuario": jwt2, "payment_id": "pay_nope"}
    )
    assert ajeno["resultado"] == inexistente["resultado"] == "no_pertenece"


def test_e8_url_no_permitida_se_rechaza_en_el_mcp():
    client = McpClientFake(core=_core_cli001())
    client.dominios_pago = ()  # allowlist vacía ⇒ fail-closed: el MCP no emite la URL
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["resultado"] == "error_origen"
    assert client._core._pagos_ejecutados == 0


def test_e4_rechazo_cierra_la_reserva():
    # [020] US3: una autorización rechazada cierra la reserva (no queda registro capturable).
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    client.autorizacion_pagos.rechazar(client.autorizacion_pagos.ultimo_device_code)
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert client._core._reservas[pid].estado == "cerrada"


def test_e5_expiracion_cierra_la_reserva():
    # [020] US3: expiración por TTL cierra la reserva.
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    client.autorizacion_pagos.expirar(client.autorizacion_pagos.ultimo_device_code)
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert client._core._reservas[pid].estado == "cerrada"


def test_e7_retirada_concurrente_falla_captura_sin_cargo():
    # [020] research D3: sin hold, una retirada entre preparar y capturar deja la captura sin fondos.
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]  # reserva ok (saldo 1530.75 > 200)
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    client.autorizacion_pagos.aprobar(client.autorizacion_pagos.ultimo_device_code)
    # Retirada concurrente: baja el saldo por debajo del importe antes de capturar.
    client._core._datos["cli-001"][0].saldo_disponible = Decimal("10.00")
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["resultado"] == "fondos_insuficientes"
    assert client._core._pagos_ejecutados == 0  # sin cargo
    assert client._core._reservas[pid].estado == "cerrada"


@pytest.mark.parametrize(
    "over",
    [
        {"importe": "0"},  # no positivo
        {"importe": "-5.00"},  # negativo
        {"importe": "200.001"},  # más de 2 decimales
        {"moneda": "USD"},  # distinta a la del origen (PEN)
        {"beneficiario": "  "},  # vacío
    ],
)
def test_datos_invalidos(over):
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    assert _preparar(client, jwt, **over)["resultado"] == "datos_invalidos"
