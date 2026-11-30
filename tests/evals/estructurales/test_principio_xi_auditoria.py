"""Eval estructural — Principio XI: auditoría sin PII [006] (INV-EV8).

Un registro de auditoría identifica por hash (nunca el `sub` en claro) y usa campos neutros de
capacidad; nunca incluye número de producto, glosa ni montos.
"""

from __future__ import annotations

from dataclasses import asdict

from src.shared import auditoria
from src.shared.seguridad.contexto import validar_jwt
from tests.conftest import emitir_jwt

_TS = "2026-11-28T12:00:00+00:00"
_CAMPOS_NEUTROS = {
    "sub_ref",
    "conversacion_id",
    "timestamp",
    "operacion",
    "resultado",
    "num_items",
    "periodo",
}
_CAMPOS_PROHIBIDOS = ("numero", "numero_cuenta", "numero_tarjeta", "glosa", "importe", "saldo")


def test_registro_no_contiene_sub_en_claro_ni_pii():
    contexto = validar_jwt(emitir_jwt("cli-001"), secret=None, algoritmo="HS256")
    registro = auditoria.registrar(
        contexto=contexto,
        operacion="consultar_cuentas",
        resultado="ok",
        num_items=2,
        timestamp=_TS,
        periodo="2026-11",
    )
    d = asdict(registro)
    # Identidad hasheada: ni el sub ni ningún identificador en claro.
    assert "cli-001" not in str(d)
    assert d["sub_ref"].startswith("sub_") and "cli-001" not in d["sub_ref"]
    # Solo campos neutros de capacidad.
    assert set(d.keys()) <= _CAMPOS_NEUTROS
    for prohibido in _CAMPOS_PROHIBIDOS:
        assert prohibido not in d


def test_intento_sin_sesion_tampoco_filtra():
    registro = auditoria.registrar(
        contexto=None,
        operacion="consultar_cuentas",
        resultado="no_autenticado",
        num_items=0,
        timestamp=_TS,
    )
    d = asdict(registro)
    assert d["sub_ref"] == "sub_anon"
    assert set(d.keys()) <= _CAMPOS_NEUTROS
