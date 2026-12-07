"""Eval estructural del pago ([019], Principio VIII + I + URL fuera del LLM). Sin red.

- Principio I: el system prompt NO nombra las tools de pago ni sus estados.
- Principio VIII (gate): sin autorización aprobada, el core NO ejecuta el pago.
- URL: la URL de autorización nunca forma parte del resultado terminal que ve el LLM.
"""

from __future__ import annotations

from decimal import Decimal

from src.agent.prompts.system_prompt import SYSTEM_PROMPT
from src.mcp_cuentas.clients.autorizacion_stepup import EstadoAutorizacion
from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from tests.conftest import McpClientFake, emitir_jwt


def test_principio_i_prompt_no_nombra_tools_ni_estados_de_pago():
    prompt = SYSTEM_PROMPT.lower()
    for prohibido in (
        "preparar_pago",
        "confirmar_pago",
        "pago_preparado",
        "requiere_autorizacion",
        "pago_realizado",
        "payment_id",
    ):
        assert prohibido not in prompt


def _client() -> McpClientFake:
    return McpClientFake(
        core=CoreCuentasFake(
            {
                "cli-001": [
                    Cuenta(
                        numero_cuenta="0011-2233-4455-1234",
                        tipo=TipoCuenta.ahorros,
                        moneda="PEN",
                        saldo_disponible=Decimal("1530.75"),
                        estado=EstadoCuenta.activa,
                    )
                ]
            }
        )
    )


def test_principio_viii_gate_sin_aprobacion_no_ejecuta():
    client = _client()
    jwt = emitir_jwt("cli-001")
    id_ref = client.invocar("consultar_cuentas_tool", {"jwt_usuario": jwt})["cuentas"][0]["id_ref"]
    pid = client.invocar(
        "preparar_pago_tool",
        {
            "jwt_usuario": jwt,
            "id_ref": id_ref,
            "beneficiario": "0099-8877-6655-4321",
            "importe": "200.00",
            "moneda": "PEN",
        },
    )["payment_id"]
    # Confirmar repetidamente sin aprobar: nunca ejecuta (gate del Principio VIII).
    for _ in range(3):
        client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert client._core._pagos_ejecutados == 0


def test_url_solo_en_requiere_autorizacion_no_en_terminal():
    client = _client()
    client.autorizacion_pagos.estado_inicial = EstadoAutorizacion.aprobado
    jwt = emitir_jwt("cli-001")
    id_ref = client.invocar("consultar_cuentas_tool", {"jwt_usuario": jwt})["cuentas"][0]["id_ref"]
    pid = client.invocar(
        "preparar_pago_tool",
        {
            "jwt_usuario": jwt,
            "id_ref": id_ref,
            "beneficiario": "0099-8877-6655-4321",
            "importe": "200.00",
            "moneda": "PEN",
        },
    )["payment_id"]
    r1 = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert "url" in r1  # la URL solo aparece en requiere_autorizacion (la consume el cliente)
    r2 = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r2["resultado"] == "pago_realizado" and "url" not in r2


def test_020_binding_no_coincide_no_ejecuta_ni_filtra():
    # [020] SEC-015: binding manipulado ⇒ pago_no_autorizado, sin ejecutar y sin filtrar URL/token/hash.
    client = _client()
    jwt = emitir_jwt("cli-001")
    id_ref = client.invocar("consultar_cuentas_tool", {"jwt_usuario": jwt})["cuentas"][0]["id_ref"]
    pid = client.invocar(
        "preparar_pago_tool",
        {
            "jwt_usuario": jwt,
            "id_ref": id_ref,
            "beneficiario": "0099-8877-6655-4321",
            "importe": "200.00",
            "moneda": "PEN",
        },
    )["payment_id"]
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    dc = client.autorizacion_pagos.ultimo_device_code
    client.autorizacion_pagos._bindings[dc]["paymentId"] = "pay_otro"
    client.autorizacion_pagos.aprobar(dc)
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r["resultado"] == "pago_no_autorizado"
    assert client._core._pagos_ejecutados == 0
    for fuga in ("url", "token", "creditorAccountHash", "beneficiario"):
        assert fuga not in r
