"""Eval estructural — [008]: la salida de las tools no expone PII y lleva id_ref + mostrar.

Fija la remediación de SEC-001/SEC-003 como regresión automática (Principio IX): `consultar_cuentas`
y `consultar_tarjetas` devuelven `datos.<prod>[i]` con `id_ref` opaco + `mostrar` enmascarado, y
NUNCA el número completo del origen. Complementa el Principio I (prompt intacto) y X (vault no es
target del Gateway), cubiertos en sus propios evals.
"""

from __future__ import annotations

import json

from src.agent.tools.consultar_cuentas import construir_tool as t_cuentas
from src.agent.tools.consultar_tarjetas import construir_tool as t_tarjetas
from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt

_NUM_CUENTA = "0011-2233-4455-1234"
_PAN = "4111-1111-1111-1234"


def test_cuentas_sin_pii_con_id_ref_y_mostrar(core_demo):
    salida = t_cuentas(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-001")).invoke({})
    assert _NUM_CUENTA not in json.dumps(salida)
    for c in salida["datos"]["cuentas"]:
        assert "numero_cuenta" not in c
        assert c["id_ref"].startswith("acct_")
        assert c["mostrar"].startswith("*** ")


def test_tarjetas_sin_pii_con_id_ref_y_mostrar(core_demo_tarjetas):
    salida = t_tarjetas(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    ).invoke({})
    assert _PAN not in json.dumps(salida)
    for t in salida["datos"]["tarjetas"]:
        assert "numero_tarjeta" not in t
        assert t["id_ref"].startswith("card_")
        assert t["mostrar"].startswith("**** ")
