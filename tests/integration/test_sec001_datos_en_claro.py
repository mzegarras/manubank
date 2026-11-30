"""Reproducción de la brecha SEC-001 (T012) — escenario E2 del quickstart.

Documenta y PRUEBA que, en esta iteración, el número de cuenta viaja EN CLARO en la
salida de la tool (incumple FR-005 / Principio II). Ver WARNING.MD → SEC-001.

El test de no-exposición se marca `xfail(strict=True)`: HOY debe fallar (la PII aparece);
cuando se integre la tokenización y se remedie SEC-001, dejará de fallar y xfail(strict)
marcará XPASS, obligando a actualizar este test y cerrar la brecha en WARNING.MD.
"""

from __future__ import annotations

import json
import logging

import pytest

from src.agent.tools.consultar_cuentas import construir_tool
from tests.conftest import McpClientFake, emitir_jwt

NUMERO_COMPLETO = "0011-2233-4455-1234"


def test_sec001_la_pii_llega_a_la_salida_de_la_tool(core_demo):
    """Estado actual (brecha): el número completo está en lo que ve el LLM."""
    tool = construir_tool(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    # SEC-001: el número de cuenta completo viaja en claro hacia el contexto del LLM.
    assert salida["datos"]["cuentas"][0]["numero_cuenta"] == NUMERO_COMPLETO


@pytest.mark.xfail(strict=True, reason="SEC-001 abierta: la PII aún se expone al LLM")
def test_sec001_objetivo_tras_remediar_no_exponer_pii(core_demo):
    """Objetivo tras integrar tokenización: ningún número completo en la salida."""
    tool = construir_tool(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    texto = json.dumps(salida)
    assert NUMERO_COMPLETO not in texto


def test_auditoria_de_negocio_si_queda_sin_pii(core_demo, caplog):
    """FR-010: el registro de auditoría NO contiene el número de cuenta (esto sí se cumple)."""
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        tool = construir_tool(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-001"))
        tool.invoke({})
    auditoria = [r.getMessage() for r in caplog.records if "auditoria" in r.getMessage()]
    assert auditoria
    assert NUMERO_COMPLETO not in auditoria[-1]
    assert "cli-001" not in auditoria[-1]
