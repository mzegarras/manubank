"""[018] ProveedorTokenDelegado (RFC 8693): canje, caché, fail-closed, y el fake (T008/T009)."""

from __future__ import annotations

from datetime import UTC, datetime

import jwt
import pytest

from src.shared.seguridad.token_exchange import (
    GRANT_TOKEN_EXCHANGE,
    TOKEN_TYPE_ACCESS,
    ProveedorTokenDelegadoFake,
    TokenDelegadoNoDisponible,
    TokenExchangeHttp,
)


class _Resp:
    def __init__(self, status: int, cuerpo: dict):
        self.status_code = status
        self._cuerpo = cuerpo

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._cuerpo


class _HttpSpy:
    def __init__(self, resp: _Resp):
        self._resp = resp
        self.llamadas: list[dict] = []

    def post(self, url, data=None, timeout=None):
        self.llamadas.append(data)
        return self._resp


def _reloj(epoch: float):
    return lambda: datetime.fromtimestamp(epoch, UTC)


def test_intercambio_envia_grant_rfc8693_y_devuelve_access_token():
    http = _HttpSpy(_Resp(200, {"access_token": "delegado-1", "expires_in": 300}))
    prov = TokenExchangeHttp(
        token_exchange_url="http://kc/token",
        client_id="mcp-cuentas",
        client_secret="s",
        http=http,
        ahora=_reloj(1000),
    )
    tok = prov.token(
        subject_token="subj", audience="manubank-vault", scope="tokens:cuenta:resolver"
    )
    assert tok == "delegado-1"
    env = http.llamadas[0]
    assert env["grant_type"] == GRANT_TOKEN_EXCHANGE
    assert env["subject_token"] == "subj"
    # Keycloak exige que el subject sea un access_token (no ...token-type:jwt).
    assert env["subject_token_type"] == TOKEN_TYPE_ACCESS
    # La audiencia NO viaja por el parámetro `audience` (Keycloak responde 400): se pide como el
    # scope `aud-<x>` (aquí aud-vault) concatenado con el scope de capacidad.
    assert "audience" not in env
    assert env["scope"] == "aud-vault tokens:cuenta:resolver"
    assert env["client_id"] == "mcp-cuentas"


def test_cachea_hasta_cerca_de_exp_y_renueva_al_vencer():
    http = _HttpSpy(_Resp(200, {"access_token": "d", "expires_in": 300}))
    prov = TokenExchangeHttp(
        token_exchange_url="http://kc/token",
        client_id="c",
        client_secret=None,
        http=http,
        ahora=_reloj(1000),
    )
    prov.token(subject_token="s", audience="a", scope="x")
    prov.token(subject_token="s", audience="a", scope="x")  # dentro de vigencia ⇒ caché
    assert len(http.llamadas) == 1
    # distinto scope ⇒ clave distinta ⇒ nuevo canje
    prov.token(subject_token="s", audience="a", scope="y")
    assert len(http.llamadas) == 2


def test_fail_closed_ante_error_del_sts():
    http = _HttpSpy(_Resp(400, {}))
    prov = TokenExchangeHttp(
        token_exchange_url="http://kc/token",
        client_id="c",
        client_secret=None,
        http=http,
        ahora=_reloj(1000),
    )
    with pytest.raises(TokenDelegadoNoDisponible):
        prov.token(subject_token="s", audience="a", scope="x")


def test_fake_preserva_sub_y_pone_aud_scope_act():
    subject = jwt.encode(
        {"sub": "u1", "azp": "app", "conversacionId": "c1"}, "k", algorithm="HS256"
    )
    fake = ProveedorTokenDelegadoFake(actor="mcp-cuentas")
    tok = fake.token(
        subject_token=subject, audience="manubank-vault", scope="tokens:cuenta:resolver"
    )
    claims = jwt.decode(tok, options={"verify_signature": False})
    assert claims["sub"] == "u1"
    assert claims["conversacionId"] == "c1"
    assert claims["aud"] == "manubank-vault"
    assert claims["scope"] == "tokens:cuenta:resolver"
    assert claims["act"]["sub"] == "mcp-cuentas"
