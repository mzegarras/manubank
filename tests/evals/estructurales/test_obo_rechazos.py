"""[018] Eval estructural — rechazo OBO en el borde del MCP (INV-M1..M3).

Con la delegación configurada (`app_token_audience` seteada), el wrapper del MCP rechaza
`no_autenticado` ante token con audiencia ajena o sin el scope de la capacidad, ANTES de la lógica.
Sin `app_token_audience` (modo prueba sin OBO) el gating es no-op (no rompe la suite actual).
"""

from __future__ import annotations

import dataclasses

import jwt
import pytest

import src.mcp_cuentas.server as servidor
from src.shared.seguridad.verificacion import VerificadorSinFirma


def _token(*, aud, scope):
    return jwt.encode(
        {"sub": "cli-001", "azp": "app-agente", "conversacionId": "c1", "aud": aud, "scope": scope},
        "k",
        algorithm="HS256",
    )


@pytest.fixture
def obo_activo(monkeypatch):
    """Activa el gating: audiencia esperada = manubank-mcp-cuentas + verificador sin firma."""
    cfg = dataclasses.replace(servidor._config, app_token_audience="manubank-mcp-cuentas")
    monkeypatch.setattr(servidor, "_config", cfg)
    monkeypatch.setattr(servidor, "_obtener_verificador", lambda: VerificadorSinFirma())


def test_rechaza_audiencia_ajena(obo_activo):
    tok = _token(aud="manubank-mcp-tarjetas", scope="cuentas:leer")
    assert (
        servidor._verificar_acceso(tok, operacion="consultar_cuentas", scope="cuentas:leer")
        == "no_autenticado"
    )


def test_rechaza_scope_insuficiente(obo_activo):
    tok = _token(aud="manubank-mcp-cuentas", scope="tarjetas:leer")
    assert (
        servidor._verificar_acceso(tok, operacion="consultar_cuentas", scope="cuentas:leer")
        == "no_autenticado"
    )


def test_acepta_token_delegado_correcto(obo_activo):
    tok = _token(aud="manubank-mcp-cuentas", scope="cuentas:leer")
    assert (
        servidor._verificar_acceso(tok, operacion="consultar_cuentas", scope="cuentas:leer") is None
    )


def test_gating_desactivado_sin_audiencia_configurada():
    # Sin app_token_audience (estado por defecto en pruebas) ⇒ no-op (no rompe la suite actual).
    assert servidor._config.app_token_audience is None
    assert (
        servidor._verificar_acceso(
            "lo-que-sea", operacion="consultar_cuentas", scope="cuentas:leer"
        )
        is None
    )
