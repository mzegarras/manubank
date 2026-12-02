"""Eval estructural — [009]: el selector de movimientos usa `id_ref` y la no-resolución es
`no_pertenece` sin filtrar la referencia (Principio IX / INV-M3/M7).

Fija como regresión automática: (a) las tools de movimientos exponen `id_ref` (no `numero`); (b) un
`id_ref` que no resuelve ⇒ `no_pertenece` y la auditoría del intento no contiene el `id_ref`.
"""

from __future__ import annotations

import logging

from src.agent.tools.consultar_movimientos_cuenta import (
    construir_tool as t_mov_cuenta,
)
from src.agent.tools.consultar_movimientos_tarjeta import (
    construir_tool as t_mov_tarjeta,
)
from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt

_ID_REF_INVENTADO = "acct_no_resoluble_aaaaaaaaaaaaaaaaa"


def test_selector_es_id_ref_no_numero():
    # [012] El schema de entrada proviene de `tools/list` del MCP; se afirma sobre `tool.args`.
    tools = (
        t_mov_cuenta(McpClientFake(), jwt_usuario=None),
        t_mov_tarjeta(McpTarjetasClientFake(), jwt_usuario=None),
    )
    for tool in tools:
        campos = set(tool.args)
        assert "id_ref" in campos
        assert "numero" not in campos  # supersede 005
        assert "jwt_usuario" not in campos  # identidad nunca visible (Principio IV)


def test_idref_es_obligatorio_en_el_schema_visible():
    # [015] El selector `id_ref` pasa a REQUERIDO en el schema que ve el LLM (supersede la
    # opcionalidad de 009); `jwt_usuario` nunca es requerido ni visible (Principio IV).
    for tool in (
        t_mov_cuenta(McpClientFake(), jwt_usuario=None),
        t_mov_tarjeta(McpTarjetasClientFake(), jwt_usuario=None),
    ):
        assert "id_ref" in tool.args_schema["required"]
        assert "jwt_usuario" not in tool.args_schema.get("required", [])


def test_idref_ausente_es_no_pertenece_auditado_sin_idref(core_demo_movimientos_cuenta, caplog):
    # [015] Sin selector ya no hay "todos": ausente ⇒ no_pertenece, auditado como tal (INV-M2/M9).
    tool = t_mov_cuenta(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        salida = tool.invoke({})  # sin id_ref
    assert salida["estado"] == "no_pertenece"
    assert salida["datos"]["movimientos"] == []
    registros = [r.getMessage() for r in caplog.records if r.name == "manubank.auditoria"]
    assert registros and "no_pertenece" in registros[-1]


def test_idref_no_resoluble_es_no_pertenece_sin_filtrar_referencia(
    core_demo_movimientos_cuenta, caplog
):
    tool = t_mov_cuenta(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        salida = tool.invoke({"id_ref": _ID_REF_INVENTADO})
    assert salida["estado"] == "no_pertenece"
    assert salida["datos"]["movimientos"] == []
    # La referencia nunca aparece en la auditoría (INV-M7).
    for registro in (r.getMessage() for r in caplog.records if r.name == "manubank.auditoria"):
        assert _ID_REF_INVENTADO not in registro
