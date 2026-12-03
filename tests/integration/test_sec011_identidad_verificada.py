"""SEC-011 (objetivo) — identidad de usuario verificada en la frontera (`[017]`).

Antes: sin secreto, el JWT se aceptaba sin verificar firma ⇒ `sub` forjable y `exp` ignorado. Ahora,
con un `VerificadorOIDC` activo (firma RS256 del realm), un `sub` forjado o un JWT expirado se
rechazan con `no_autenticado` **sin** consultar el core. Prueba a través del handler real
(`consultar_cuentas`), sin red (par RSA de prueba + JWKS inyectado).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.handlers.consultar_cuentas import consultar_cuentas
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from src.shared.seguridad.verificacion import VerificadorOIDC
from src.tokenizacion.cliente_fake import TokenizacionFake

ISSUER = "https://keycloak.test/realms/manubank"
AUD = "manubank"
AHORA = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
_CLAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_CLAVE_ATACANTE = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@dataclass
class _ClaveFirma:
    key: object


class _JwksFake:
    def __init__(self, pub) -> None:
        self._pub = pub

    def get_signing_key_from_jwt(self, token):
        return _ClaveFirma(key=self._pub)


def _verificador() -> VerificadorOIDC:
    return VerificadorOIDC(
        jwks_url="x", issuer=ISSUER, audience=AUD, jwks_client=_JwksFake(_CLAVE.public_key())
    )


def _jwt(sub: str, *, clave=_CLAVE, exp_min=5) -> str:
    return jwt.encode(
        {
            "sub": sub,
            "azp": "app-agente",
            "conversacionId": "conv-1",
            "iss": ISSUER,
            "aud": AUD,
            "exp": datetime.now(UTC) + timedelta(minutes=exp_min),
        },
        clave,
        algorithm="RS256",
    )


class _CoreEspia(CoreCuentasFake):
    """Core que registra si fue consultado (para probar que no se toca ante JWT inválido)."""

    def __init__(self, data) -> None:
        super().__init__(data)
        self.consultado = False

    def cuentas_del_usuario(self, *, jwt_usuario, tipo=None):
        self.consultado = True
        return super().cuentas_del_usuario(jwt_usuario=jwt_usuario, tipo=tipo)


def _core() -> _CoreEspia:
    return _CoreEspia(
        {
            "cli-001": [
                Cuenta(
                    numero_cuenta="0011-2233-4455-1234",
                    tipo=TipoCuenta.ahorros,
                    moneda="PEN",
                    saldo_disponible=Decimal("100.00"),
                    estado=EstadoCuenta.activa,
                )
            ]
        }
    )


def _llamar(token: str, core):
    return consultar_cuentas(
        jwt_usuario=token,
        tipo=None,
        core=core,
        tokenizador=TokenizacionFake(ahora=AHORA),
        jwt_secret=None,
        jwt_algoritmo="RS256",
        verificador=_verificador(),
        timestamp=AHORA.isoformat(),
    )


def test_jwt_valido_resuelve_pertenencia():
    core = _core()
    resp = _llamar(_jwt("cli-001"), core)
    assert resp.resultado == "ok"
    assert core.consultado is True


def test_sub_forjado_rechazado_sin_tocar_core():
    core = _core()
    # JWT con el sub de la víctima pero firmado por el atacante (sin la clave del realm).
    resp = _llamar(_jwt("cli-001", clave=_CLAVE_ATACANTE), core)
    assert resp.resultado == "no_autenticado"
    assert core.consultado is False


def test_jwt_expirado_rechazado_sin_tocar_core():
    core = _core()
    resp = _llamar(_jwt("cli-001", exp_min=-1), core)
    assert resp.resultado == "no_autenticado"
    assert core.consultado is False
