"""Contract test de la SUPERFICIE de `VerificadorJwt` (`[017]`, contracts/verificacion-identidad.md).

Afirma el contrato público: `verificador_desde_config` elige la implementación correcta y es
fail-closed; `VerificadorJwt.validar` devuelve `ContextoDeSeguridad` ante un token válido y lanza
`ContextoInvalido` ante uno inválido. Los casos exhaustivos por invariante (INV-K1..K8) viven en
`tests/unit/test_verificacion.py`; aquí se fija la forma del contrato de cara a sus consumidores
(los handlers y el vault).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from src.shared.seguridad.contexto import ContextoDeSeguridad, ContextoInvalido
from src.shared.seguridad.verificacion import (
    ConfiguracionInsegura,
    VerificadorOIDC,
    VerificadorSinFirma,
    verificador_desde_config,
)

ISSUER = "https://kc.test/realms/manubank"
AUD = "manubank"
_CLAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@dataclass
class _Clave:
    key: object


class _Jwks:
    def get_signing_key_from_jwt(self, token):
        return _Clave(key=_CLAVE.public_key())


def _oidc() -> VerificadorOIDC:
    return VerificadorOIDC(jwks_url="x", issuer=ISSUER, audience=AUD, jwks_client=_Jwks())


def _token(**extra) -> str:
    claims = {
        "sub": "cli-001",
        "azp": "app-agente",
        "conversacionId": "conv-1",
        "iss": ISSUER,
        "aud": AUD,
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    claims.update(extra)
    return jwt.encode(claims, _CLAVE, algorithm="RS256")


@dataclass
class _Cfg:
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
        return f"{self.oidc_issuer}/certs" if self.oidc_issuer else None


def test_validar_devuelve_contexto_de_seguridad():
    ctx = _oidc().validar(_token())
    assert isinstance(ctx, ContextoDeSeguridad)
    assert ctx.particion == ("cli-001", "app-agente", "conv-1")


def test_validar_lanza_contexto_invalido_en_token_malo():
    with pytest.raises(ContextoInvalido):
        _oidc().validar("no-es-un-jwt")


def test_fabrica_auth_fake():
    assert isinstance(verificador_desde_config(_Cfg(auth_fake=True)), VerificadorSinFirma)


def test_fabrica_fail_closed():
    with pytest.raises(ConfiguracionInsegura):
        verificador_desde_config(_Cfg())


def test_fabrica_oidc():
    assert isinstance(
        verificador_desde_config(_Cfg(oidc_issuer=ISSUER, jwt_audience=AUD)), VerificadorOIDC
    )
