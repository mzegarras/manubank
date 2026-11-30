"""SEC-003 CERRADA por [008] — antes: PAN de tarjeta en claro hacia el LLM.

Historial: en 003 la salida exponía `numero_tarjeta` (PAN) EN CLARO (brecha SEC-003) y el test
"objetivo" estaba en `xfail(strict=True)`. Con [008] el MCP tokeniza el PAN y la tool devuelve
`id_ref` + `mostrar`: la brecha queda cerrada y el test afirma la **no exposición**.
Ver WARNING.MD → SEC-003 (Cerrada).
"""

from __future__ import annotations

import json
import logging

from src.agent.tools.consultar_tarjetas import construir_tool
from tests.conftest import McpTarjetasClientFake, emitir_jwt

PAN_COMPLETO = "4111-1111-1111-1234"


def test_sec003_la_pii_ya_no_llega_a_la_salida_de_la_tool(core_demo_tarjetas):
    """SEC-003 cerrada: ningún PAN completo en la salida; cada tarjeta lleva id_ref + mostrar."""
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    texto = json.dumps(salida)
    assert PAN_COMPLETO not in texto
    for tarjeta in salida["datos"]["tarjetas"]:
        assert "numero_tarjeta" not in tarjeta
        assert tarjeta["id_ref"].startswith("card_")
        assert tarjeta["mostrar"].startswith("**** ")


def test_auditoria_de_negocio_si_queda_sin_pii(core_demo_tarjetas, caplog):
    """FR-013: el registro de auditoría NO contiene el PAN ni el sub (se mantiene)."""
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        tool = construir_tool(
            McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
        )
        tool.invoke({})
    auditoria = [r.getMessage() for r in caplog.records if "auditoria" in r.getMessage()]
    assert auditoria
    for registro in auditoria:
        assert PAN_COMPLETO not in registro
        assert "cli-001" not in registro
