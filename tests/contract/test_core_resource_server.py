"""Verificación resource-server del core [021] — Principio X (T032).

Con OBO exigido (`MANUBANK_APP_TOKEN_AUDIENCE=manubank-core`): token ausente/firma inválida ⇒ 401;
audiencia ajena ⇒ 401 (anti passthrough, INV-CR2); scope insuficiente ⇒ 403 (INV-CR3). Se usan tokens
delegados fabricados con `ProveedorTokenDelegadoFake` (offline, sin Keycloak).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.shared.seguridad.token_exchange import ProveedorTokenDelegadoFake
from tests.conftest import emitir_jwt


@pytest.fixture
def client(tmp_path, monkeypatch):
    from src.core_cuentas import server

    monkeypatch.setenv("MANUBANK_AUTH_FAKE", "true")
    monkeypatch.setenv("MANUBANK_APP_TOKEN_AUDIENCE", "manubank-core")  # exige OBO (aud+scope)
    monkeypatch.setenv("MANUBANK_CORE_DB_PATH", str(tmp_path / "core.db"))
    server.reiniciar()
    with TestClient(server.app) as c:
        yield c
    server.reiniciar()


def _tok(scope: str, audience: str = "manubank-core") -> str:
    return ProveedorTokenDelegadoFake().token(
        subject_token=emitir_jwt("cli-001"), audience=audience, scope=scope
    )


def test_token_correcto_200(client):
    r = client.get("/cuentas", headers={"Authorization": f"Bearer {_tok('core:cuentas:leer')}"})
    assert r.status_code == 200


def test_sin_token_401(client):
    assert client.get("/cuentas").status_code == 401


def test_audiencia_ajena_401(client):
    tok = _tok("core:cuentas:leer", audience="manubank-otro")
    r = client.get("/cuentas", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 401  # INV-CR2 (passthrough rechazado)


def test_scope_insuficiente_403(client):
    tok = _tok("core:pagos:registrar")  # scope equivocado para GET /cuentas
    r = client.get("/cuentas", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 403  # INV-CR3


def test_scope_correcto_por_capacidad(client):
    # El scope de registrar NO sirve para leer, pero sí para registrar.
    tok = _tok("core:pagos:registrar")
    r = client.post(
        "/cuentas/pagos/reservas",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "payment_id": "rs-1",
            "origen": "0011-2233-4455-1234",
            "beneficiario": "X",
            "importe": "10.00",
            "moneda": "PEN",
            "concepto": "c",
        },
    )
    assert r.status_code == 200
