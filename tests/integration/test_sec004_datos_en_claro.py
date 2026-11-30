"""Reproducción de la brecha SEC-004 (T008) — escenario E2 del quickstart.

Documenta y PRUEBA que, en esta iteración, la referencia del producto (número de cuenta) y la
**glosa** viajan EN CLARO en la salida de la tool (incumple FR-009 / Principio II). Ver
WARNING.MD → SEC-004.

El test de no-exposición se marca `xfail(strict=True)`: HOY debe fallar (la PII aparece); cuando
se integre la tokenización + saneo de glosa y se remedie SEC-004, dejará de fallar y xfail(strict)
marcará XPASS, obligando a actualizar este test y cerrar la brecha en WARNING.MD.
"""

from __future__ import annotations

import json
import logging

import pytest

from src.agent.tools.consultar_movimientos_cuenta import construir_tool
from tests.conftest import McpClientFake, emitir_jwt

REF_CUENTA = "0011-2233-4455-1234"
GLOSA = "Supermercado Metro Lima"


def test_sec004_la_pii_llega_a_la_salida_de_la_tool(core_demo_movimientos_cuenta):
    """Estado actual (brecha): la referencia de la cuenta y la glosa están en lo que ve el LLM."""
    tool = construir_tool(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    texto = json.dumps(salida, ensure_ascii=False)
    # SEC-004: la referencia del producto y la glosa viajan en claro hacia el contexto del LLM.
    assert REF_CUENTA in texto
    assert GLOSA in texto


@pytest.mark.xfail(strict=True, reason="SEC-004 abierta: la PII (referencia y glosa) aún se expone")
def test_sec004_objetivo_tras_remediar_no_exponer_pii(core_demo_movimientos_cuenta):
    """Objetivo tras tokenización + saneo de glosa: ni la referencia ni la glosa en claro."""
    tool = construir_tool(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )
    texto = json.dumps(tool.invoke({}), ensure_ascii=False)
    assert REF_CUENTA not in texto
    assert GLOSA not in texto


def test_auditoria_de_negocio_si_queda_sin_pii(core_demo_movimientos_cuenta, caplog):
    """FR-014: el registro de auditoría NO contiene glosa, referencia ni sub (esto sí se cumple)."""
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        tool = construir_tool(
            McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
        )
        tool.invoke({})
    auditoria = [r.getMessage() for r in caplog.records if "auditoria" in r.getMessage()]
    assert auditoria
    ultima = auditoria[-1]
    assert GLOSA not in ultima
    assert REF_CUENTA not in ultima
    assert "cli-001" not in ultima
    assert "2026-11" in ultima  # el periodo (no sensible) sí se registra
