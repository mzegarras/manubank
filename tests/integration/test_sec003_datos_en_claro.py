"""Reproducción de la brecha SEC-003 (T010) — escenario E2 del quickstart.

Documenta y PRUEBA que, en esta iteración, el número de tarjeta (PAN) viaja EN CLARO en la
salida de la tool (incumple FR-007 / Principio II). Ver WARNING.MD → SEC-003.

El test de no-exposición se marca `xfail(strict=True)`: HOY debe fallar (la PII aparece);
cuando se integre la tokenización y se remedie SEC-003, dejará de fallar y xfail(strict)
marcará XPASS, obligando a actualizar este test y cerrar la brecha en WARNING.MD.
"""

from __future__ import annotations

import json
import logging

import pytest

from src.agent.tools.consultar_tarjetas import construir_tool
from tests.conftest import McpTarjetasClientFake, emitir_jwt

PAN_COMPLETO = "4111-1111-1111-1234"


def test_sec003_la_pii_llega_a_la_salida_de_la_tool(core_demo_tarjetas):
    """Estado actual (brecha): el PAN completo está en lo que ve el LLM."""
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    pans = {t["numero_tarjeta"] for t in salida["datos"]["tarjetas"]}
    # SEC-003: el número de tarjeta completo viaja en claro hacia el contexto del LLM.
    assert PAN_COMPLETO in pans


@pytest.mark.xfail(strict=True, reason="SEC-003 abierta: la PII (PAN) aún se expone al LLM")
def test_sec003_objetivo_tras_remediar_no_exponer_pii(core_demo_tarjetas):
    """Objetivo tras integrar tokenización: ningún PAN completo en la salida."""
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    texto = json.dumps(salida)
    assert PAN_COMPLETO not in texto


def test_auditoria_de_negocio_si_queda_sin_pii(core_demo_tarjetas, caplog):
    """FR-013: el registro de auditoría NO contiene el PAN ni el sub (esto sí se cumple)."""
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        tool = construir_tool(
            McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
        )
        tool.invoke({})
    auditoria = [r.getMessage() for r in caplog.records if "auditoria" in r.getMessage()]
    assert auditoria
    assert PAN_COMPLETO not in auditoria[-1]
    assert "cli-001" not in auditoria[-1]
