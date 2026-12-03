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
    "referencia",  # [013] folio del reclamo (identificador de negocio, NO PII)
    "capacidad",  # [018] scope/capacidad del intento (p. ej. "cuentas:leer"), NO PII
}
_CAMPOS_PROHIBIDOS = (
    "numero",
    "numero_cuenta",
    "numero_tarjeta",
    "glosa",
    "importe",
    "saldo",
    "descripcion",  # [013] la descripción del reclamo nunca se audita
    "id_movimiento",  # [013] tampoco el selector de movimiento
)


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


def test_reclamo_creado_audita_folio_sin_pii():
    # [013] La escritura registra el folio como `referencia` (no PII) y nada sensible más.
    contexto = validar_jwt(emitir_jwt("cli-001"), secret=None, algoritmo="HS256")
    registro = auditoria.registrar(
        contexto=contexto,
        operacion="presentar_reclamo",
        resultado="reclamo_creado",
        num_items=1,
        timestamp=_TS,
        referencia="RCL-0001",
    )
    d = asdict(registro)
    assert d["referencia"] == "RCL-0001"
    assert "cli-001" not in str(d)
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
