"""Unit — contexto de seguridad y auditoría sin PII."""

from __future__ import annotations

import pytest

from src.shared.auditoria import _ref_sub, registrar
from src.shared.seguridad.contexto import ContextoInvalido, validar_jwt
from tests.conftest import TS, emitir_jwt


def test_validar_jwt_extrae_terna():
    ctx = validar_jwt(emitir_jwt("cli-001"), secret=None, algoritmo="HS256")
    assert ctx.sub == "cli-001"
    assert ctx.azp == "app-agente"
    assert ctx.conversacion_id == "conv-1"
    assert ctx.particion == ("cli-001", "app-agente", "conv-1")


@pytest.mark.parametrize("token", [None, "", "no-jwt"])
def test_validar_jwt_rechaza_invalidos(token):
    with pytest.raises(ContextoInvalido):
        validar_jwt(token, secret=None, algoritmo="HS256")


def test_validar_jwt_sin_terna_completa():
    import jwt

    token = jwt.encode({"sub": "cli-001"}, "k", algorithm="HS256")  # falta azp / conversacionId
    with pytest.raises(ContextoInvalido):
        validar_jwt(token, secret=None, algoritmo="HS256")


def test_ref_sub_no_reversible_y_estable():
    ref = _ref_sub("cli-001")
    assert ref.startswith("sub_")
    assert "cli-001" not in ref
    assert ref == _ref_sub("cli-001")  # estable


def test_registrar_sin_contexto_usa_anon():
    reg = registrar(
        contexto=None,
        operacion="consultar_cuentas",
        resultado="no_autenticado",
        num_cuentas=0,
        timestamp=TS,
    )
    assert reg.sub_ref == "sub_anon"
    assert reg.resultado == "no_autenticado"
