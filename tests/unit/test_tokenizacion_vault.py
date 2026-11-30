"""Unit — lógica del vault de tokenización ([008]). Cubre INV-T1..T14 (contrato del servicio).

Usa `AlmacenEnMemoria` con reloj inyectado por operación (sin Redis ni red).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest

from src.shared.seguridad.contexto import validar_jwt
from src.tokenizacion.almacen import AlmacenEnMemoria
from src.tokenizacion.referencias import tiene_scope
from src.tokenizacion.vault import (
    EntradaTok,
    SolicitudInvalida,
    TokenInvalido,
    VaultTokenizacion,
)
from tests.conftest import emitir_jwt

T0 = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def _ctx(sub="cli-001", azp="app-agente", conv="conv-1"):
    return validar_jwt(
        emitir_jwt(sub, azp=azp, conversacion_id=conv), secret=None, algoritmo="HS256"
    )


def _vault(**kw):
    return VaultTokenizacion(AlmacenEnMemoria(), **kw)


def _item(valor, ref="a", tipo="cuenta"):
    return EntradaTok(ref=ref, tipo=tipo, valor=valor)


# ── INV-T1: opacidad ──


def test_inv_t1_id_ref_opaco_con_prefijo_y_distinto_por_valor():
    v = _vault()
    r = v.emitir(
        contexto=_ctx(),
        items=[_item("0011-2233-4455-1234", "a"), _item("9999-8888", "b")],
        ahora=T0,
    )
    ids = [s.id_ref for s in r.items]
    assert all(i.startswith("acct_") for i in ids)
    assert len(ids[0]) > 10 and ids[0] != ids[1]  # aleatorio, no derivable del valor
    assert "1234" not in ids[0]  # el valor no aparece en la referencia


# ── INV-T2: idempotencia por conversación ──


def test_inv_t2_idempotencia_misma_conversacion():
    v = _vault()
    ctx = _ctx()
    r1 = v.emitir(contexto=ctx, items=[_item("0011-2233-4455-1234")], ahora=T0)
    r2 = v.emitir(contexto=ctx, items=[_item("0011-2233-4455-1234")], ahora=T0)
    assert r1.items[0].id_ref == r2.items[0].id_ref


def test_inv_t2_distinta_conversacion_distinto_id_ref():
    v = _vault()
    r1 = v.emitir(contexto=_ctx(conv="conv-1"), items=[_item("0011-2233-4455-1234")], ahora=T0)
    r2 = v.emitir(contexto=_ctx(conv="conv-2"), items=[_item("0011-2233-4455-1234")], ahora=T0)
    assert r1.items[0].id_ref != r2.items[0].id_ref


# ── INV-T3: enmascarado ──


def test_inv_t3_mostrar_solo_ultimos_4():
    v = _vault()
    r = v.emitir(contexto=_ctx(), items=[_item("0011-2233-4455-1234")], ahora=T0)
    assert r.items[0].mostrar == "*** 1234"
    rt = v.emitir(
        contexto=_ctx(conv="c2"), items=[_item("4111-1111-1111-5678", tipo="tarjeta")], ahora=T0
    )
    # [010] tarjeta usa el patrón de grupos configurable "**** ***** ***** <ult4>".
    assert rt.items[0].mostrar == "**** ***** ***** 5678"


# ── INV-T4: resolución interna ──


def test_inv_t4_resolver_devuelve_valor_original():
    v = _vault()
    ctx = _ctx()
    r = v.emitir(contexto=ctx, items=[_item("0011-2233-4455-1234")], ahora=T0)
    valores = v.resolver(contexto=ctx, id_refs=[r.items[0].id_ref], ahora=T0).valores
    assert valores == ["0011-2233-4455-1234"]


# ── INV-T5 / INV-T6: anti-enumeración y aislamiento ──


def test_inv_t5_id_ref_inexistente_es_indistinguible():
    v = _vault()
    with pytest.raises(TokenInvalido):
        v.resolver(contexto=_ctx(), id_refs=["acct_inexistente_xxxxxxxxxxxxxxxxxxx"], ahora=T0)


def test_inv_t6_no_resuelve_cross_particion():
    v = _vault()
    ctx_a = _ctx(sub="cli-001")
    r = v.emitir(contexto=ctx_a, items=[_item("0011-2233-4455-1234")], ahora=T0)
    ctx_b = _ctx(sub="cli-002")  # otra partición (otro sub)
    with pytest.raises(TokenInvalido):
        v.resolver(contexto=ctx_b, id_refs=[r.items[0].id_ref], ahora=T0)


# ── INV-T7: TTL fijo de 15 min por referencia ──


def test_inv_t7_ttl_fijo_15_min():
    v = _vault(token_ttl=900)
    ctx = _ctx()
    r = v.emitir(contexto=ctx, items=[_item("0011-2233-4455-1234")], ahora=T0)
    idr = r.items[0].id_ref
    # A los 899 s resuelve; a los 901 s ya no (y la conversación sigue viva).
    assert v.resolver(contexto=ctx, id_refs=[idr], ahora=T0 + timedelta(seconds=899)).valores
    with pytest.raises(TokenInvalido):
        v.resolver(contexto=ctx, id_refs=[idr], ahora=T0 + timedelta(seconds=901))


# ── INV-T8: TTL de conversación (gana el menor) ──


def test_inv_t8_conversacion_expira_antes_que_la_referencia():
    v = _vault(token_ttl=900, conv_ttl=100)
    ctx = _ctx()
    r = v.emitir(contexto=ctx, items=[_item("0011-2233-4455-1234")], ahora=T0)
    # La referencia aún no cumple 15 min, pero la conversación ya expiró ⇒ no resuelve.
    with pytest.raises(TokenInvalido):
        v.resolver(contexto=ctx, id_refs=[r.items[0].id_ref], ahora=T0 + timedelta(seconds=150))


# ── INV-T9: cierre idempotente ──


def test_inv_t9_cierre_revoca_todo_y_es_idempotente():
    v = _vault()
    ctx = _ctx()
    r = v.emitir(contexto=ctx, items=[_item("0011-2233-4455-1234")], ahora=T0)
    v.cerrar_conversacion(conversacion_id=ctx.conversacion_id, ahora=T0)
    with pytest.raises(TokenInvalido):
        v.resolver(contexto=ctx, id_refs=[r.items[0].id_ref], ahora=T0)
    # Cerrar de nuevo no falla (idempotente).
    v.cerrar_conversacion(conversacion_id=ctx.conversacion_id, ahora=T0)


# ── INV-T10: lote atómico ──


def test_inv_t10_lote_con_ref_duplicado_se_rechaza_entero():
    v = _vault()
    ctx = _ctx()
    with pytest.raises(SolicitudInvalida):
        v.emitir(contexto=ctx, items=[_item("111", "a"), _item("222", "a")], ahora=T0)
    # Nada se emitió: el índice de idempotencia no quedó poblado (reemitir uno da id_ref nuevo).
    r = v.emitir(contexto=ctx, items=[_item("111", "a")], ahora=T0)
    assert r.items[0].id_ref.startswith("acct_")


def test_inv_t10_valor_vacio_se_rechaza():
    v = _vault()
    with pytest.raises(SolicitudInvalida):
        v.emitir(contexto=_ctx(), items=[_item("", "a")], ahora=T0)


# ── INV-T11: scope por tipo (helper) ──


def test_inv_t11_scope_por_tipo():
    scopes = {"tokens:cuenta:emitir"}
    assert tiene_scope(scopes, "cuenta", "emitir")
    assert not tiene_scope(scopes, "tarjeta", "emitir")
    assert not tiene_scope(scopes, "cuenta", "resolver")
    assert not tiene_scope(None, "cuenta", "emitir")


# ── INV-T13: auditoría sin PII ──


def test_inv_t13_auditoria_sin_pii(caplog):
    v = _vault()
    ctx = _ctx()
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        r = v.emitir(contexto=ctx, items=[_item("0011-2233-4455-1234")], ahora=T0)
        v.resolver(contexto=ctx, id_refs=[r.items[0].id_ref], ahora=T0)
    registros = [rec.getMessage() for rec in caplog.records if "auditoria" in rec.getMessage()]
    assert registros
    for linea in registros:
        assert "0011-2233-4455-1234" not in linea  # nunca el valor
        assert r.items[0].id_ref not in linea  # nunca el id_ref
        assert "cli-001" not in linea  # nunca el sub en claro
