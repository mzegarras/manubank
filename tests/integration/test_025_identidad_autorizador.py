"""[025] US2 / INV-025-4: la autorización debe venir del DUEÑO del pago.

El token de step-up porta el `sub` de la identidad real que autorizó (en la federación, de Keycloak). El
MCP exige que coincida con el dueño del pago (`sub` del intent); si una identidad distinta autoriza ⇒
`pago_no_autorizado`, **sin** tocar el core. El binding de importe/beneficiario (`020`) es ortogonal: aquí
el detalle del pago coincide y lo único que falla es la identidad.
"""

from __future__ import annotations

import jwt as _jwt

from src.mcp_cuentas.handlers.confirmar_pago import identidad_autorizador_coincide
from tests.conftest import McpClientFake, emitir_jwt
from tests.integration.test_pago_stepup import _core_cli001, _preparar


def _aprobar_con_sub(client: McpClientFake, jwt: str, pid: str, sub_forzado: str | None) -> dict:
    """Inicia el step-up, fuerza el `sub` que emitirá el AS fake en el token y aprueba."""
    client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})
    dc = client.autorizacion_pagos.ultimo_device_code
    client.autorizacion_pagos.sub_forzado = sub_forzado  # identidad del autorizador
    client.autorizacion_pagos.aprobar(dc)
    return client.invocar("confirmar_pago_tool", {"jwt_usuario": jwt, "payment_id": pid})


def test_dueno_autoriza_captura():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    # sub_forzado None ⇒ el fake emite el sub del dueño (cli-001) ⇒ coincide ⇒ captura.
    r = _aprobar_con_sub(client, jwt, pid, None)
    assert r["resultado"] == "pago_realizado"


def test_identidad_distinta_no_ejecuta():
    client = McpClientFake(core=_core_cli001())
    jwt = emitir_jwt("cli-001")
    pid = _preparar(client, jwt)["payment_id"]
    r = _aprobar_con_sub(client, jwt, pid, "cli-999")  # autoriza OTRA identidad
    assert r["resultado"] == "pago_no_autorizado"
    assert "folio" not in r
    assert client._core._pagos_ejecutados == 0  # el core NO se tocó


# El caso "token sin `sub`" (fail-closed) se cubre en el helper puro (test_helper_fail_closed).


# --- helper puro (INV-025-4, T011) ---


def _tok(sub):
    payload = {"authorization_details": []}
    if sub is not None:
        payload["sub"] = sub
    return _jwt.encode(payload, "k", algorithm="HS256")


def test_helper_sub_igual():
    assert identidad_autorizador_coincide(_tok("cli-001"), "cli-001") is True


def test_helper_sub_distinto():
    assert identidad_autorizador_coincide(_tok("cli-999"), "cli-001") is False


def test_helper_fail_closed():
    assert identidad_autorizador_coincide(None, "cli-001") is False
    assert identidad_autorizador_coincide("", "cli-001") is False
    assert identidad_autorizador_coincide("no-jwt", "cli-001") is False
    assert identidad_autorizador_coincide(_tok(None), "cli-001") is False  # sin claim sub
