"""Pertenencia en movimientos por selector `id_ref` ([009], supersede el `numero` de [005]).

Ejercita los handlers reales de cuentas y tarjetas con un core en memoria y un `TokenizacionFake`
(vault en memoria). El agente ya no pasa el número en claro: pasa un `id_ref` que el MCP resuelve.
Verifica:
  - `id_ref` propio (emitido en la misma conversación) ⇒ ok, solo ese producto;
  - producto propio sin actividad ⇒ sin_movimientos (≠ no_pertenece);
  - `id_ref` que no resuelve (inventado) ⇒ no_pertenece sin datos (indistinguible, anti-enumeración);
  - [015] sin selector (ausente/vacío) ⇒ no_pertenece indistinguible, SIN tocar el core (el camino
    "todos los productos" de `005`/`007`/`009` queda retirado);
  - el intento no_pertenece se audita SIN el `id_ref` ni PII (INV-M9).
"""

from __future__ import annotations

import json
import logging

from src.mcp_cuentas.handlers.consultar_movimientos import consultar_movimientos_cuenta
from src.mcp_tarjetas.handlers.consultar_movimientos import consultar_movimientos_tarjeta
from src.tokenizacion.cliente_fake import TokenizacionFake
from tests.conftest import AHORA, emitir_jwt

CUENTA_PROPIA = "0011-2233-4455-1234"  # de cli-001
TARJETA_PROPIA = "4111-1111-1111-1234"  # de cli-001
ID_REF_INVENTADO = "acct_inventado_aaaaaaaaaaaaaaaaaaa"


def _tok() -> TokenizacionFake:
    return TokenizacionFake(ahora=AHORA)


def _emitir(tok, numero, tipo, sub="cli-001"):
    [t] = tok.emitir(jwt_usuario=emitir_jwt(sub), tipo=tipo, valores=[numero])
    return t.id_ref


def _mov_cuenta(core, tok, *, id_ref=None, anio=None, mes=None, sub="cli-001"):
    return consultar_movimientos_cuenta(
        jwt_usuario=emitir_jwt(sub),
        anio=anio,
        mes=mes,
        tipo=None,
        core=core,
        tokenizador=tok,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=AHORA,
        id_ref=id_ref,
    )


def _mov_tarjeta(core, tok, *, id_ref=None, anio=None, mes=None, sub="cli-001"):
    return consultar_movimientos_tarjeta(
        jwt_usuario=emitir_jwt(sub),
        anio=anio,
        mes=mes,
        tipo=None,
        core=core,
        tokenizador=tok,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=AHORA,
        id_ref=id_ref,
    )


# --- cuenta por id_ref --------------------------------------------------------------------


def test_cuenta_propia_por_idref_ok(core_demo_movimientos_cuenta):
    tok = _tok()
    id_ref = _emitir(tok, CUENTA_PROPIA, "cuenta")
    r = _mov_cuenta(core_demo_movimientos_cuenta, tok, id_ref=id_ref)
    assert r.resultado == "ok"
    assert r.movimientos
    assert all(m.numero_cuenta == CUENTA_PROPIA for m in r.movimientos)


def test_cuenta_propia_sin_actividad_es_sin_movimientos(core_demo_movimientos_cuenta):
    tok = _tok()
    id_ref = _emitir(tok, CUENTA_PROPIA, "cuenta")
    r = _mov_cuenta(core_demo_movimientos_cuenta, tok, id_ref=id_ref, anio=2026, mes=9)
    assert r.resultado == "sin_movimientos"
    assert r.movimientos == []


def test_cuenta_sin_selector_es_no_pertenece(core_demo_movimientos_cuenta):
    # [015] Sin id_ref ya NO significa "todos": ausente ⇒ no_pertenece sin tocar el core.
    r = _mov_cuenta(core_demo_movimientos_cuenta, _tok())  # sin id_ref
    assert r.resultado == "no_pertenece"
    assert r.movimientos == []


def test_cuenta_ausente_vacio_e_inexistente_son_indistinguibles(core_demo_movimientos_cuenta):
    # [015] ausente, vacío e inexistente ⇒ mismo no_pertenece, sin datos (anti-enumeración, SC-003).
    ausente = _mov_cuenta(core_demo_movimientos_cuenta, _tok())
    vacio = _mov_cuenta(core_demo_movimientos_cuenta, _tok(), id_ref="")
    inexistente = _mov_cuenta(core_demo_movimientos_cuenta, _tok(), id_ref=ID_REF_INVENTADO)
    assert ausente.resultado == vacio.resultado == inexistente.resultado == "no_pertenece"
    assert ausente.movimientos == vacio.movimientos == inexistente.movimientos == []


def test_cuenta_idref_no_resoluble_es_no_pertenece(core_demo_movimientos_cuenta):
    r = _mov_cuenta(core_demo_movimientos_cuenta, _tok(), id_ref=ID_REF_INVENTADO)
    assert r.resultado == "no_pertenece"
    assert r.movimientos == []


# --- tarjeta (espejo) ---------------------------------------------------------------------


def test_tarjeta_propia_por_idref_ok(core_demo_movimientos_tarjeta):
    tok = _tok()
    id_ref = _emitir(tok, TARJETA_PROPIA, "tarjeta")
    r = _mov_tarjeta(core_demo_movimientos_tarjeta, tok, id_ref=id_ref)
    assert r.resultado == "ok"
    assert r.movimientos
    assert all(m.numero_tarjeta == TARJETA_PROPIA for m in r.movimientos)


def test_tarjeta_idref_no_resoluble_es_no_pertenece(core_demo_movimientos_tarjeta):
    r = _mov_tarjeta(
        core_demo_movimientos_tarjeta, _tok(), id_ref="card_inventado_bbbbbbbbbbbbbbbbb"
    )
    assert r.resultado == "no_pertenece"
    assert r.movimientos == []


# --- auditoría del intento denegado sin id_ref ni PII -------------------------------------


def test_no_pertenece_se_audita_sin_idref(core_demo_movimientos_cuenta, caplog):
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        _mov_cuenta(core_demo_movimientos_cuenta, _tok(), id_ref=ID_REF_INVENTADO)

    registros = [r for r in caplog.records if r.name == "manubank.auditoria"]
    assert registros, "debe auditarse el intento no_pertenece"
    mensaje = registros[-1].getMessage()
    assert ID_REF_INVENTADO not in mensaje  # el id_ref NO aparece en el log
    payload = json.loads(mensaje.split("auditoria ", 1)[1])
    assert payload["resultado"] == "no_pertenece"
    assert payload["num_items"] == 0
    assert payload["periodo"] == "2026-11"
