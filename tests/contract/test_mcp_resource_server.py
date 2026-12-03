"""[018] Contrato resource-server del MCP (INV-M1..M3): verificación de `aud`+`scope` del token
delegado antes de la lógica de negocio. Prueba `validar_credencial` (el núcleo del middleware).
"""

from __future__ import annotations

import jwt
import pytest

from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import (
    AudienciaInvalida,
    ScopeInsuficiente,
    VerificadorSinFirma,
    validar_credencial,
)

_VERIF = VerificadorSinFirma()  # ruta de prueba: sin firma; aud/scope se exigen explícitamente


def _token(*, aud, scope):
    return jwt.encode(
        {"sub": "cli-001", "azp": "app-agente", "conversacionId": "c1", "aud": aud, "scope": scope},
        "k",
        algorithm="HS256",
    )


def test_inv_m1_token_correcto_pasa_y_devuelve_contexto():
    tok = _token(aud="manubank-mcp-cuentas", scope="cuentas:leer movimientos")
    ctx = validar_credencial(
        tok, verificador=_VERIF, audiencia="manubank-mcp-cuentas", scope="cuentas:leer"
    )
    assert ctx.sub == "cli-001" and ctx.conversacion_id == "c1"


def test_inv_m3_audiencia_ajena_se_rechaza():
    # un token emitido para cuentas NO sirve en tarjetas (anti passthrough)
    tok = _token(aud="manubank-mcp-cuentas", scope="tarjetas:leer")
    with pytest.raises(AudienciaInvalida):
        validar_credencial(
            tok, verificador=_VERIF, audiencia="manubank-mcp-tarjetas", scope="tarjetas:leer"
        )


def test_inv_m2_scope_insuficiente_se_rechaza():
    tok = _token(aud="manubank-mcp-reclamos", scope="reclamos:leer")
    with pytest.raises(ScopeInsuficiente):
        validar_credencial(
            tok, verificador=_VERIF, audiencia="manubank-mcp-reclamos", scope="reclamos:presentar"
        )


def test_inv_m1_token_ausente_se_rechaza_via_verificador():
    with pytest.raises(ContextoInvalido):
        validar_credencial(
            None, verificador=_VERIF, audiencia="manubank-mcp-cuentas", scope="cuentas:leer"
        )
