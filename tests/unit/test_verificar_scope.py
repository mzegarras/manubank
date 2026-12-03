"""[018] Helpers de verificación de audiencia y scope (Foundational T006/T007)."""

from __future__ import annotations

import jwt
import pytest

from src.shared.seguridad.verificacion import (
    AudienciaInvalida,
    ScopeInsuficiente,
    claims_de_token,
    scopes_de_claims,
    verificar_audiencia,
    verificar_scope,
)


def _tok(**claims) -> str:
    return jwt.encode(claims, "x", algorithm="HS256")


def test_claims_de_token_decodifica_sin_verificar_firma():
    token = _tok(sub="u1", aud="manubank-mcp-cuentas", scope="cuentas:leer")
    claims = claims_de_token(token)
    assert claims["sub"] == "u1"
    assert claims["aud"] == "manubank-mcp-cuentas"


def test_scopes_de_claims_separa_por_espacios():
    assert scopes_de_claims({"scope": "a b c"}) == {"a", "b", "c"}
    assert scopes_de_claims({}) == set()
    assert scopes_de_claims({"scope": ""}) == set()


def test_verificar_audiencia_acepta_string_y_lista():
    verificar_audiencia({"aud": "manubank-vault"}, "manubank-vault")
    verificar_audiencia({"aud": ["otra", "manubank-mcp-cuentas"]}, "manubank-mcp-cuentas")


def test_verificar_audiencia_rechaza_audiencia_ajena():
    # anti passthrough (INV-M3): un token de cuentas no sirve en tarjetas
    with pytest.raises(AudienciaInvalida):
        verificar_audiencia({"aud": "manubank-mcp-cuentas"}, "manubank-mcp-tarjetas")
    with pytest.raises(AudienciaInvalida):
        verificar_audiencia({}, "manubank-mcp-cuentas")


def test_verificar_scope_exige_la_capacidad():
    verificar_scope({"scope": "cuentas:leer movimientos"}, "cuentas:leer")
    with pytest.raises(ScopeInsuficiente):
        verificar_scope({"scope": "tarjetas:leer"}, "cuentas:leer")
    with pytest.raises(ScopeInsuficiente):
        verificar_scope({}, "reclamos:presentar")
