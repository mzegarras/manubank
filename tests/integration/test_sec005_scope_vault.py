"""SEC-005 CERRADA por [018] — antes: el vault no verificaba el app-token y operaba en "modo
relajado" (si el token no traía scopes, no se exigía ninguno). Con la delegación OBO, el vault
verifica el app-token delegado (`aud=manubank-vault`) y EXIGE el scope de tipo
(`tokens:{tipo}:{accion}`). Ver WARNING.MD → SEC-005 (Cerrada por 018).
"""

from __future__ import annotations

import dataclasses

import jwt
import pytest
from fastapi import HTTPException

import src.tokenizacion.server as vault
from src.shared.seguridad.verificacion import VerificadorSinFirma


@pytest.fixture
def obo_vault(monkeypatch):
    cfg = dataclasses.replace(vault._config, app_token_audience="manubank-vault")
    monkeypatch.setattr(vault, "_config", cfg)
    monkeypatch.setattr(vault, "_verificador_app", lambda: VerificadorSinFirma())


def _app_token(*, aud, scope):
    claims = {"sub": "s", "azp": "a", "conversacionId": "c", "aud": aud}
    if scope is not None:
        claims["scope"] = scope
    return "Bearer " + jwt.encode(claims, "k", algorithm="HS256")


def test_estricto_sin_app_token_rechaza(obo_vault):
    with pytest.raises(HTTPException) as e:
        vault._verificar_app_token(None)
    assert e.value.status_code == 401


def test_estricto_audiencia_ajena_rechaza(obo_vault):
    with pytest.raises(HTTPException) as e:
        vault._verificar_app_token(
            _app_token(aud="manubank-mcp-cuentas", scope="tokens:cuenta:resolver")
        )
    assert e.value.status_code == 401


def test_estricto_sin_scope_del_tipo_rechaza(obo_vault):
    scopes = vault._verificar_app_token(_app_token(aud="manubank-vault", scope=None))
    with pytest.raises(HTTPException) as e:
        vault._exigir_scope(scopes, "cuenta", "resolver")
    assert e.value.status_code == 403  # fin del modo relajado


def test_estricto_scope_correcto_procede(obo_vault):
    scopes = vault._verificar_app_token(
        _app_token(aud="manubank-vault", scope="tokens:cuenta:resolver")
    )
    vault._exigir_scope(scopes, "cuenta", "resolver")  # no levanta


def test_relajado_sin_obo_preserva_comportamiento_previo():
    # Sin app_token_audience (estado por defecto en pruebas): modo relajado, sin exigir scope.
    assert vault._config.app_token_audience is None
    vault._exigir_scope(None, "cuenta", "resolver")  # no levanta (aislamiento de red)
