"""Pertenencia en movimientos por `numero` de producto (US1/US2/US3, [005]).

Ejercita los handlers reales de cuentas y tarjetas con un core en memoria que tiene DOS titulares
(`cli-001` y `cli-003`). Verifica:
  - número propio ⇒ ok, solo ese producto (INV-MP7 happy);
  - número propio sin actividad ⇒ sin_movimientos (INV-MP3, ≠ no_pertenece);
  - número ajeno o inexistente ⇒ no_pertenece sin datos, e INDISTINGUIBLE entre sí (INV-MP2, TP2);
  - sin número ⇒ comportamiento 004 (todos los productos propios, INV-MP7);
  - número con espacios/guiones ⇒ normaliza y encuentra (INV-MP6);
  - el intento no_pertenece se audita SIN el número ni PII (INV-MP5, FR-009).
"""

from __future__ import annotations

import json
import logging

from src.mcp_cuentas.handlers.consultar_movimientos import consultar_movimientos_cuenta
from src.mcp_tarjetas.handlers.consultar_movimientos import consultar_movimientos_tarjeta
from tests.conftest import AHORA, emitir_jwt

CUENTA_PROPIA = "0011-2233-4455-1234"  # de cli-001
CUENTA_AJENA = "0022-2233-4455-5555"  # de cli-003
CUENTA_INEXISTENTE = "9999-9999-9999-9999"

TARJETA_PROPIA = "4111-1111-1111-1234"  # de cli-001
TARJETA_AJENA = "4222-2222-2222-5555"  # de cli-003
TARJETA_INEXISTENTE = "4000-0000-0000-0000"


def _mov_cuenta(core, *, numero=None, anio=None, mes=None, sub="cli-001"):
    return consultar_movimientos_cuenta(
        jwt_usuario=emitir_jwt(sub),
        anio=anio,
        mes=mes,
        tipo=None,
        core=core,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=AHORA,
        numero=numero,
    )


def _mov_tarjeta(core, *, numero=None, anio=None, mes=None, sub="cli-001"):
    return consultar_movimientos_tarjeta(
        jwt_usuario=emitir_jwt(sub),
        anio=anio,
        mes=mes,
        tipo=None,
        core=core,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=AHORA,
        numero=numero,
    )


# --- US1: cuenta propia -------------------------------------------------------------------


def test_cuenta_propia_por_numero_ok(core_demo_movimientos_cuenta):
    r = _mov_cuenta(core_demo_movimientos_cuenta, numero=CUENTA_PROPIA)
    assert r.resultado == "ok"
    assert r.movimientos
    assert all(m.numero_cuenta == CUENTA_PROPIA for m in r.movimientos)


def test_cuenta_propia_sin_actividad_es_sin_movimientos(core_demo_movimientos_cuenta):
    # 2026-09 no tiene movimientos para cli-001 ⇒ sin_movimientos (≠ no_pertenece).
    r = _mov_cuenta(core_demo_movimientos_cuenta, numero=CUENTA_PROPIA, anio=2026, mes=9)
    assert r.resultado == "sin_movimientos"
    assert r.movimientos == []


def test_cuenta_sin_numero_mantiene_comportamiento_004(core_demo_movimientos_cuenta):
    r = _mov_cuenta(core_demo_movimientos_cuenta)  # sin numero
    assert r.resultado == "ok"
    assert all(m.numero_cuenta == CUENTA_PROPIA for m in r.movimientos)


def test_cuenta_numero_normalizado_encuentra(core_demo_movimientos_cuenta):
    r = _mov_cuenta(core_demo_movimientos_cuenta, numero="0011 2233 4455 1234")
    assert r.resultado == "ok"
    assert r.movimientos


# --- US3: cuenta ajena / inexistente ⇒ no_pertenece, indistinguible --------------------------


def test_cuenta_ajena_es_no_pertenece_sin_datos(core_demo_movimientos_cuenta):
    r = _mov_cuenta(core_demo_movimientos_cuenta, numero=CUENTA_AJENA)
    assert r.resultado == "no_pertenece"
    assert r.movimientos == []


def test_cuenta_inexistente_indistinguible_de_ajena(core_demo_movimientos_cuenta):
    ajena = _mov_cuenta(core_demo_movimientos_cuenta, numero=CUENTA_AJENA)
    inexistente = _mov_cuenta(core_demo_movimientos_cuenta, numero=CUENTA_INEXISTENTE)
    assert ajena.resultado == inexistente.resultado == "no_pertenece"
    assert ajena.movimientos == inexistente.movimientos == []


# --- US2: tarjeta (espejo) -------------------------------------------------------------------


def test_tarjeta_propia_por_numero_ok(core_demo_movimientos_tarjeta):
    r = _mov_tarjeta(core_demo_movimientos_tarjeta, numero=TARJETA_PROPIA)
    assert r.resultado == "ok"
    assert r.movimientos
    assert all(m.numero_tarjeta == TARJETA_PROPIA for m in r.movimientos)


def test_tarjeta_propia_sin_actividad_es_sin_movimientos(core_demo_movimientos_tarjeta):
    r = _mov_tarjeta(core_demo_movimientos_tarjeta, numero=TARJETA_PROPIA, anio=2026, mes=9)
    assert r.resultado == "sin_movimientos"


def test_tarjeta_ajena_es_no_pertenece(core_demo_movimientos_tarjeta):
    r = _mov_tarjeta(core_demo_movimientos_tarjeta, numero=TARJETA_AJENA)
    assert r.resultado == "no_pertenece"
    assert r.movimientos == []


def test_tarjeta_inexistente_indistinguible_de_ajena(core_demo_movimientos_tarjeta):
    ajena = _mov_tarjeta(core_demo_movimientos_tarjeta, numero=TARJETA_AJENA)
    inexistente = _mov_tarjeta(core_demo_movimientos_tarjeta, numero=TARJETA_INEXISTENTE)
    assert ajena.resultado == inexistente.resultado == "no_pertenece"
    assert ajena.movimientos == inexistente.movimientos == []


# --- US3: auditoría del intento denegado sin número ni PII -----------------------------------


def test_no_pertenece_se_audita_sin_numero(core_demo_movimientos_cuenta, caplog):
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        _mov_cuenta(core_demo_movimientos_cuenta, numero=CUENTA_AJENA)

    registros = [r for r in caplog.records if r.name == "manubank.auditoria"]
    assert registros, "debe auditarse el intento no_pertenece"
    mensaje = registros[-1].getMessage()
    # El número NO debe aparecer en el log (ni crudo ni normalizado), ni datos del recurso.
    assert CUENTA_AJENA not in mensaje
    assert "0022223344555555" not in mensaje
    payload = json.loads(mensaje.split("auditoria ", 1)[1])
    assert payload["resultado"] == "no_pertenece"
    assert payload["num_items"] == 0
    assert payload["periodo"] == "2026-11"
