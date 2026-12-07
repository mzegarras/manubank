"""SEC-015 [020]: el binding de la autorización se **verifica a la vuelta** antes de ejecutar.

Un token aprobado cuyo `authorization_details` no coincide con el intento (otro `paymentId`, otro
importe u otro hash de beneficiario) ⇒ `pago_no_autorizado`, **sin** tocar el core. El dato de ejecución
sale de la fuente de verdad del banco, nunca del authorization server (INV-020-1/2/3).
"""

from __future__ import annotations

import pytest

from tests.conftest import McpClientFake, emitir_jwt
from tests.integration.test_pago_stepup import _core_cli001, _preparar


def _aprobar_con_binding_manipulado(client: McpClientFake, jwt: str, pid: str, **tamper) -> dict:
    """Inicia el step-up, manipula el authorization_details atestiguado por el AS fake y aprueba."""
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    dc = client.autorizacion_pagos.ultimo_device_code
    client.autorizacion_pagos._bindings[dc].update(tamper)
    client.autorizacion_pagos.aprobar(dc)
    return client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})


def test_binding_payment_id_ajeno_no_ejecuta():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    r = _aprobar_con_binding_manipulado(client, jwt, pid, paymentId="pay_de_otro_pago")
    assert r["resultado"] == "pago_no_autorizado"
    assert "folio" not in r
    assert client._core._pagos_ejecutados == 0  # el core NO se tocó


def test_binding_importe_alterado_no_ejecuta():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    r = _aprobar_con_binding_manipulado(
        client, jwt, pid, instructedAmount={"amount": "999.00", "currency": "PEN"}
    )
    assert r["resultado"] == "pago_no_autorizado"
    assert client._core._pagos_ejecutados == 0


def test_binding_beneficiario_alterado_no_ejecuta():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    r = _aprobar_con_binding_manipulado(client, jwt, pid, creditorAccountHash="deadbeef")
    assert r["resultado"] == "pago_no_autorizado"
    assert client._core._pagos_ejecutados == 0


def test_no_autorizado_es_terminal_en_el_replay():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    _aprobar_con_binding_manipulado(client, jwt, pid, paymentId="pay_de_otro_pago")
    # Un segundo intento sigue siendo terminal; nunca ejecuta.
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["resultado"] == "pago_no_autorizado"
    assert client._core._pagos_ejecutados == 0


@pytest.mark.parametrize("campo", ["url", "token", "importe", "beneficiario"])
def test_no_autorizado_no_filtra_datos_sensibles(campo):
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    r = _aprobar_con_binding_manipulado(client, jwt, pid, paymentId="pay_de_otro_pago")
    assert campo not in r  # ni URL, ni token, ni importe/beneficiario en el resultado al LLM
