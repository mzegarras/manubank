"""Eval estructural del pago ([019], Principio VIII + I). Sin red.

[029] Retirado el step-up: el gate del Principio VIII es el patrón de dos pasos `preparar_pago` →
`confirmar_pago` con el `payment_id` como clave; sin un pago preparado válido, el core NO ejecuta.
`confirmar_pago` captura directo y su resultado NUNCA contiene una URL (ya no se genera ninguna).

- Principio I: el system prompt NO nombra las tools de pago ni sus estados.
- Principio VIII (gate): sin un `payment_id` de un preparar válido, el core NO ejecuta el pago.
"""

from __future__ import annotations

from decimal import Decimal

from src.agent.prompts.system_prompt import SYSTEM_PROMPT
from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from tests.conftest import McpClientFake, emitir_jwt


def test_principio_i_prompt_no_nombra_tools_ni_estados_de_pago():
    prompt = SYSTEM_PROMPT.lower()
    for prohibido in (
        "preparar_pago",
        "confirmar_pago",
        "pago_preparado",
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


def _preparar(client: McpClientFake, jwt: str) -> str:
    id_ref = client.invocar("consultar_cuentas_tool", {"jwt_usuario": jwt})["cuentas"][0]["id_ref"]
    return client.invocar(
        "preparar_pago_tool",
        {
            "jwt_usuario": jwt,
            "id_ref": id_ref,
            "beneficiario": "0099-8877-6655-4321",
            "importe": "200.00",
            "moneda": "PEN",
        },
    )["payment_id"]


def test_principio_viii_gate_sin_preparar_no_ejecuta():
    # [029] El gate es el payment_id del two-step: confirmar sin un preparar válido ⇒ no_pertenece,
    # el core NO se invoca.
    client = _client()
    jwt = emitir_jwt("cli-001")
    r = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": "pay_nope"})
    assert r["resultado"] == "no_pertenece"
    assert client._core._pagos_ejecutados == 0


def test_confirmar_por_enlace_pollable_gate_viii():
    # [030] Con un pago preparado, la 1.ª confirmar emite el enlace (requiere_autorizacion); el core NO
    # captura hasta que el banco lo hace (vuelta verificada, aquí simulada). Gate VIII: pago_realizado solo
    # con la reserva capturada.
    client = _client()
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)
    r1 = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r1["resultado"] == "requiere_autorizacion"
    assert client._core._pagos_ejecutados == 0  # aún no se ejecuta
    client._core.capturar(jwt_usuario=jwt, payment_id=pid)  # el banco captura a la vuelta
    r2 = client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    assert r2["resultado"] == "pago_realizado"
