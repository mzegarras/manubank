"""Estado de SEC-004 en la salida de la tool de movimientos — escenario E2 del quickstart.

Avance: el **número de producto ya NO se expone** en el detalle (se eliminó del `ResumenMovimiento*`,
porque una consulta = un producto ya identificado por el `id_ref` de entrada). Residuo ABIERTO: la
**glosa de comercio** sigue en claro (nombre/lugar inherente al campo; el saneo de [016] solo quita
inyección estructural y PII embebida, no el comercio). Ver WARNING.MD → SEC-004.

El test "objetivo" (sin NINGUNA PII) sigue `xfail(strict=True)` por la glosa: marcará XPASS cuando
también se tokenice/elimine la glosa de comercio, obligando a actualizar el test y cerrar SEC-004.
"""

from __future__ import annotations

import json
import logging

import pytest

from src.agent.tools.consultar_cuentas import construir_tool as construir_cuentas
from src.agent.tools.consultar_movimientos_cuenta import construir_tool
from tests.conftest import McpClientFake, emitir_jwt

REF_CUENTA = "0011-2233-4455-1234"
GLOSA = "Supermercado Metro Lima"


def _id_ref_cuenta(cliente, jwt):
    # [015] id_ref obligatorio: se obtiene de una consulta previa de cuentas.
    return construir_cuentas(cliente, jwt_usuario=jwt).invoke({})["datos"]["cuentas"][0]["id_ref"]


def test_sec004_numero_de_producto_ya_no_se_expone(core_demo_movimientos_cuenta):
    """Avance SEC-004: el número de cuenta ya NO viaja en la salida de la tool de movimientos."""
    cliente = McpClientFake(core_demo_movimientos_cuenta)
    jwt = emitir_jwt("cli-001")
    salida = construir_tool(cliente, jwt_usuario=jwt).invoke(
        {"id_ref": _id_ref_cuenta(cliente, jwt)}
    )
    texto = json.dumps(salida, ensure_ascii=False)
    assert REF_CUENTA not in texto


def test_sec004_glosa_de_comercio_sigue_en_claro(core_demo_movimientos_cuenta):
    """Residuo SEC-004 abierto: el nombre de comercio de la glosa sigue en el contexto del LLM."""
    cliente = McpClientFake(core_demo_movimientos_cuenta)
    jwt = emitir_jwt("cli-001")
    salida = construir_tool(cliente, jwt_usuario=jwt).invoke(
        {"id_ref": _id_ref_cuenta(cliente, jwt)}
    )
    assert GLOSA in json.dumps(salida, ensure_ascii=False)


@pytest.mark.xfail(
    strict=True, reason="SEC-004 abierta: la glosa de comercio aún se expone en claro"
)
def test_sec004_objetivo_tras_remediar_no_exponer_pii(core_demo_movimientos_cuenta):
    """Objetivo tras tokenización + saneo de glosa: ni la referencia ni la glosa en claro."""
    cliente = McpClientFake(core_demo_movimientos_cuenta)
    jwt = emitir_jwt("cli-001")
    texto = json.dumps(
        construir_tool(cliente, jwt_usuario=jwt).invoke({"id_ref": _id_ref_cuenta(cliente, jwt)}),
        ensure_ascii=False,
    )
    assert REF_CUENTA not in texto
    assert GLOSA not in texto


def test_auditoria_de_negocio_si_queda_sin_pii(core_demo_movimientos_cuenta, caplog):
    """FR-014: el registro de auditoría NO contiene glosa, referencia ni sub (esto sí se cumple)."""
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        cliente = McpClientFake(core_demo_movimientos_cuenta)
        jwt = emitir_jwt("cli-001")
        construir_tool(cliente, jwt_usuario=jwt).invoke({"id_ref": _id_ref_cuenta(cliente, jwt)})
    auditoria = [r.getMessage() for r in caplog.records if "auditoria" in r.getMessage()]
    assert auditoria
    ultima = auditoria[-1]
    assert GLOSA not in ultima
    assert REF_CUENTA not in ultima
    assert "cli-001" not in ultima
    assert "2026-11" in ultima  # el periodo (no sensible) sí se registra
