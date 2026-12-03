"""SEC-002 CERRADA por [018] — antes: el tramo gateway→MCP no verificaba credencial (se apoyaba en
aislamiento de red). Con la delegación OBO, el MCP valida como resource-server el token delegado
(audience-bound + scope) ANTES de tocar el core; un token sin audiencia/scope válidos se rechaza.

Este test objetivo afirma el cierre: con la delegación activa, un call sin token delegado válido NO
alcanza la lógica de negocio (INV-SEC002). Ver WARNING.MD → SEC-002 (Cerrada por 018).
"""

from __future__ import annotations

import dataclasses
import logging

import jwt

import src.mcp_cuentas.server as servidor
from src.shared.seguridad.verificacion import VerificadorSinFirma


def _activar_obo(monkeypatch):
    cfg = dataclasses.replace(servidor._config, app_token_audience="manubank-mcp-cuentas")
    monkeypatch.setattr(servidor, "_config", cfg)
    monkeypatch.setattr(servidor, "_obtener_verificador", lambda: VerificadorSinFirma())


def _token(*, aud, scope):
    return jwt.encode(
        {"sub": "cli-001", "azp": "app-agente", "conversacionId": "c1", "aud": aud, "scope": scope},
        "k",
        algorithm="HS256",
    )


def test_sec002_sin_token_delegado_valido_se_rechaza_antes_del_core(monkeypatch, caplog):
    _activar_obo(monkeypatch)
    ajeno = _token(aud="manubank-mcp-tarjetas", scope="cuentas:leer")  # audiencia de otro MCP
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        rechazo = servidor._verificar_acceso(
            ajeno, operacion="consultar_cuentas", scope="cuentas:leer"
        )
    assert rechazo == "no_autenticado"
    # el intento rechazado se auditó sin PII (ni el sub en claro ni el token)
    registros = [r.getMessage() for r in caplog.records if "auditoria" in r.getMessage()]
    assert registros and all("cli-001" not in m and ajeno not in m for m in registros)


def test_sec002_token_correcto_procede(monkeypatch):
    _activar_obo(monkeypatch)
    ok = _token(aud="manubank-mcp-cuentas", scope="cuentas:leer")
    assert (
        servidor._verificar_acceso(ok, operacion="consultar_cuentas", scope="cuentas:leer") is None
    )
