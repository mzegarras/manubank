"""Verificación resource-server del core de tarjetas [031] — Principio X (T009b, INV-CT2).

Con OBO exigido (`MANUBANK_APP_TOKEN_AUDIENCE=manubank-core-tarjetas`): token ausente/firma inválida ⇒
401; audiencia ajena ⇒ 401 (anti passthrough); scope insuficiente ⇒ 403. Tokens delegados fabricados
con `ProveedorTokenDelegadoFake` (offline, sin Keycloak).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.shared.seguridad.token_exchange import ProveedorTokenDelegadoFake
from tests.conftest import emitir_jwt


@pytest.fixture
def client(tmp_path, monkeypatch):
    from src.core_tarjetas import server

    monkeypatch.setenv("MANUBANK_AUTH_FAKE", "true")
    monkeypatch.setenv("MANUBANK_APP_TOKEN_AUDIENCE", "manubank-core-tarjetas")  # exige OBO
    monkeypatch.setenv("MANUBANK_CORE_DB_PATH", str(tmp_path / "core_tarjetas.db"))
    server.reiniciar()
    with TestClient(server.app) as c:
        yield c
    server.reiniciar()


def _tok(scope: str, audience: str = "manubank-core-tarjetas") -> str:
    return ProveedorTokenDelegadoFake().token(
        subject_token=emitir_jwt("cli-001"), audience=audience, scope=scope
    )


def test_token_correcto_200(client):
    r = client.get("/tarjetas", headers={"Authorization": f"Bearer {_tok('core:tarjetas:leer')}"})
    assert r.status_code == 200


def test_sin_token_401(client):
    assert client.get("/tarjetas").status_code == 401


def test_audiencia_ajena_401(client):
    tok = _tok("core:tarjetas:leer", audience="manubank-core")  # aud de OTRO core
    r = client.get("/tarjetas", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 401  # anti passthrough / audiencia ajena


def test_scope_insuficiente_403(client):
    tok = _tok("core:tarjetas:movimientos:leer")  # scope equivocado para GET /tarjetas
    r = client.get("/tarjetas", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 403


def test_scope_correcto_por_capacidad(client):
    tok = _tok("core:tarjetas:movimientos:leer")
    r = client.get(
        "/tarjetas/movimientos",
        params={"anio": 2026, "mes": 11},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert r.status_code == 200
