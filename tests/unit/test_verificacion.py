"""Unit tests del verificador de identidad transversal (`[017]`, contracts/verificacion-identidad.md).

Se firma con un par RSA generado en el test y se inyecta un JWKS falso (sin red, determinista),
cubriendo INV-K1..K8 y el fail-closed de la fábrica (INV-K1f/K2f).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import (
    ConfiguracionInsegura,
    VerificadorOIDC,
    VerificadorSinFirma,
    verificador_desde_config,
)

ISSUER = "https://keycloak.test/realms/manubank"
AUD = "manubank-mcp"
_CLAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_CLAVE_PUB = _CLAVE.public_key()
_OTRA_CLAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@dataclass
class _ClaveFirma:
    key: object


class _JwksFake:
    """Doble de PyJWKClient: devuelve siempre la clave pública de prueba."""

    def __init__(self, pub) -> None:
        self._pub = pub

    def get_signing_key_from_jwt(self, token):
        return _ClaveFirma(key=self._pub)


def _verificador(pub=_CLAVE_PUB, *, audience=AUD, issuer=ISSUER) -> VerificadorOIDC:
    return VerificadorOIDC(
        jwks_url="https://unused", issuer=issuer, audience=audience, jwks_client=_JwksFake(pub)
    )


def _firmar(claims: dict, *, clave=_CLAVE, alg="RS256") -> str:
    return jwt.encode(claims, clave, algorithm=alg)


def _terna(exp_delta=timedelta(minutes=5), nbf_delta=timedelta(minutes=-1), **extra) -> dict:
    ahora = datetime.now(UTC)
    base = {
        "sub": "cli-001",
        "azp": "app-agente",
        "conversacionId": "conv-1",
        "iss": ISSUER,
        "aud": AUD,
        "exp": ahora + exp_delta,
        "nbf": ahora + nbf_delta,
    }
    base.update(extra)
    return base


def test_inv_k1_jwt_valido_devuelve_terna():
    ctx = _verificador().validar(_firmar(_terna()))
    assert (ctx.sub, ctx.azp, ctx.conversacion_id) == ("cli-001", "app-agente", "conv-1")


def test_inv_k2_firma_invalida_rechazada():
    token = _firmar(_terna(), clave=_OTRA_CLAVE)  # firmado con otra clave
    with pytest.raises(ContextoInvalido):
        _verificador().validar(token)


def test_inv_k3_jwt_expirado_rechazado():
    with pytest.raises(ContextoInvalido):
        _verificador().validar(_firmar(_terna(exp_delta=timedelta(minutes=-1))))


def test_inv_k3_nbf_futuro_rechazado():
    with pytest.raises(ContextoInvalido):
        _verificador().validar(_firmar(_terna(nbf_delta=timedelta(minutes=10))))


def test_inv_k4_issuer_incorrecto_rechazado():
    with pytest.raises(ContextoInvalido):
        _verificador().validar(_firmar(_terna(iss="https://otro/realms/x")))


def test_inv_k5_audiencia_incorrecta_rechazada():
    # Un app-token con otra audiencia presentado como JWT de usuario falla (anti-confusión).
    with pytest.raises(ContextoInvalido):
        _verificador().validar(_firmar(_terna(aud="manubank-vault")))


def test_inv_k6_alg_none_rechazado():
    token = jwt.encode(_terna(), key=None, algorithm="none")
    with pytest.raises(ContextoInvalido):
        _verificador().validar(token)


def test_inv_k7_sin_terna_rechazado():
    claims = _terna()
    del claims["conversacionId"]
    with pytest.raises(ContextoInvalido):
        _verificador().validar(_firmar(claims))


def test_inv_k7_token_ausente_rechazado():
    with pytest.raises(ContextoInvalido):
        _verificador().validar(None)


def test_inv_k8_rotacion_de_clave():
    # Tras "rotar", el JWKS entrega la clave nueva y un JWT firmado con ella verifica.
    verif = _verificador(pub=_OTRA_CLAVE.public_key())
    ctx = verif.validar(_firmar(_terna(), clave=_OTRA_CLAVE))
    assert ctx.sub == "cli-001"


# ---- Fábrica fail-closed (INV-K1f/K2f) --------------------------------------


@dataclass
class _ConfigFake:
    auth_fake: bool = False
    oidc_issuer: str | None = None
    oidc_jwks_url: str | None = None
    jwt_audience: str | None = None
    jwt_secret: str | None = None
    jwt_algoritmo: str = "HS256"

    @property
    def oidc_configurado(self) -> bool:
        return bool(self.oidc_issuer)

    @property
    def jwks_url_efectiva(self) -> str | None:
        return self.oidc_jwks_url or (
            f"{self.oidc_issuer}/protocol/openid-connect/certs" if self.oidc_issuer else None
        )


def test_inv_k1f_auth_fake_devuelve_sin_firma():
    verif = verificador_desde_config(_ConfigFake(auth_fake=True))
    assert isinstance(verif, VerificadorSinFirma)


def test_inv_k2f_fail_closed_sin_oidc():
    with pytest.raises(ConfiguracionInsegura):
        verificador_desde_config(_ConfigFake(auth_fake=False))


def test_fabrica_con_oidc_devuelve_oidc():
    cfg = _ConfigFake(oidc_issuer=ISSUER, jwt_audience=AUD)
    verif = verificador_desde_config(cfg)
    assert isinstance(verif, VerificadorOIDC)
