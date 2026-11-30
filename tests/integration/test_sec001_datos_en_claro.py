"""SEC-001 CERRADA por [008] — antes: número de cuenta en claro hacia el LLM.

Historial: en 001 la salida de la tool exponía `numero_cuenta` EN CLARO (brecha SEC-001) y el test
"objetivo" estaba en `xfail(strict=True)` esperando la tokenización. Con [008] el MCP tokeniza
contra el vault y la tool devuelve `id_ref` + `mostrar`: la brecha queda cerrada y el test ahora
afirma la **no exposición**. Ver WARNING.MD → SEC-001 (Cerrada).
"""

from __future__ import annotations

import json
import logging

from src.agent.tools.consultar_cuentas import construir_tool
from tests.conftest import McpClientFake, emitir_jwt

NUMERO_COMPLETO = "0011-2233-4455-1234"


def test_sec001_la_pii_ya_no_llega_a_la_salida_de_la_tool(core_demo):
    """SEC-001 cerrada: el número completo NO aparece en lo que ve el LLM; hay id_ref + mostrar."""
    tool = construir_tool(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    texto = json.dumps(salida)
    assert NUMERO_COMPLETO not in texto
    cuenta = salida["datos"]["cuentas"][0]
    assert "numero_cuenta" not in cuenta
    assert cuenta["id_ref"].startswith("acct_")
    assert cuenta["mostrar"] == "*** 1234"  # solo los últimos 4


def test_auditoria_de_negocio_si_queda_sin_pii(core_demo, caplog):
    """FR-010: el registro de auditoría NO contiene el número de cuenta ni el sub (se mantiene)."""
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        tool = construir_tool(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-001"))
        tool.invoke({})
    auditoria = [r.getMessage() for r in caplog.records if "auditoria" in r.getMessage()]
    assert auditoria
    for registro in auditoria:  # incluye 'tokenizar' y 'consultar_cuentas': ninguno con PII
        assert NUMERO_COMPLETO not in registro
        assert "cli-001" not in registro
