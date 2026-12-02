"""Integración — reclamos [013] (US1–US4) a través de la capa de tool del agente.

Usa el doble del MCP (handlers reales + core/almacén en memoria) y los wrappers del agente, que
transforman la salida a `{estado, mensaje, datos}`. Cubre el quickstart E1–E6.
"""

from __future__ import annotations

import pytest

from src.agent.tools.consultar_reclamos import construir_tool as t_consultar
from src.agent.tools.preparar_reclamo import construir_tool as t_preparar
from src.agent.tools.presentar_reclamo import construir_tool as t_presentar
from tests.conftest import McpReclamosClientFake, emitir_jwt


@pytest.fixture
def cliente(core_reclamos_demo) -> McpReclamosClientFake:
    return McpReclamosClientFake(core_reclamos_demo)


def _id_valido(core_demo_movimientos_cuenta, sub="cli-001") -> str:
    return core_demo_movimientos_cuenta._movimientos[sub][0].id_movimiento


def _preparar(cliente, jwt, **kw):
    return t_preparar(cliente, jwt_usuario=jwt).func(**kw)


def _presentar(cliente, jwt, **kw):
    return t_presentar(cliente, jwt_usuario=jwt).func(**kw)


def _consultar(cliente, jwt, **kw):
    return t_consultar(cliente, jwt_usuario=jwt).func(**kw)


# E1 — preparar → presentar → folio.
def test_e1_presentar_con_confirmacion(cliente, core_demo_movimientos_cuenta):
    jwt = emitir_jwt("cli-001")
    id_mov = _id_valido(core_demo_movimientos_cuenta)
    prep = _preparar(
        cliente,
        jwt,
        id_movimiento=id_mov,
        motivo="cargo_no_reconocido",
        descripcion="no lo reconozco",
    )
    assert prep["estado"] == "ok"
    token = prep["datos"]["token_confirmacion"]
    assert token and prep["datos"]["detalle"]["id_movimiento"] == id_mov

    pres = _presentar(cliente, jwt, token_confirmacion=token)
    assert pres["estado"] == "reclamo_creado"
    assert pres["datos"]["comprobante"]["folio"]
    assert pres["datos"]["comprobante"]["id_movimiento"] == id_mov


# E2 — presentar sin token / token inválido ⇒ no crea.
def test_e2_sin_token_no_crea(cliente):
    jwt = emitir_jwt("cli-001")
    assert _presentar(cliente, jwt)["estado"] == "token_invalido"
    assert (
        _presentar(cliente, jwt, token_confirmacion="cnf_inventado")["estado"] == "token_invalido"
    )
    assert _consultar(cliente, jwt)["estado"] == "sin_reclamos"  # nada se creó


# E3 — replay idempotente: mismo token ⇒ mismo folio, un solo reclamo.
def test_e3_replay_idempotente(cliente, core_demo_movimientos_cuenta):
    jwt = emitir_jwt("cli-001")
    id_mov = _id_valido(core_demo_movimientos_cuenta)
    token = _preparar(cliente, jwt, id_movimiento=id_mov, motivo="otro", descripcion="x")["datos"][
        "token_confirmacion"
    ]
    f1 = _presentar(cliente, jwt, token_confirmacion=token)["datos"]["comprobante"]["folio"]
    f2 = _presentar(cliente, jwt, token_confirmacion=token)["datos"]["comprobante"]["folio"]
    assert f1 == f2
    consulta = _consultar(cliente, jwt)
    assert consulta["estado"] == "ok"
    assert len(consulta["datos"]["reclamos"]) == 1


# E4 — movimiento inexistente vs ajeno ⇒ indistinguible (no_pertenece), sin token.
def test_e4_no_pertenece_indistinguible(cliente, core_demo_movimientos_cuenta):
    jwt = emitir_jwt("cli-001")
    ajeno = _id_valido(core_demo_movimientos_cuenta, sub="cli-003")
    r_aj = _preparar(cliente, jwt, id_movimiento=ajeno, motivo="otro", descripcion="x")
    r_in = _preparar(cliente, jwt, id_movimiento="mov_no_existe", motivo="otro", descripcion="x")
    assert r_aj["estado"] == r_in["estado"] == "no_pertenece"
    assert r_aj["mensaje"] == r_in["mensaje"]
    assert r_aj["datos"]["token_confirmacion"] is None


# E5 — consultar: lista y sin_reclamos.
def test_e5_consultar(cliente, core_demo_movimientos_cuenta):
    jwt1 = emitir_jwt("cli-001")
    id_mov = _id_valido(core_demo_movimientos_cuenta)
    token = _preparar(cliente, jwt1, id_movimiento=id_mov, motivo="otro", descripcion="x")["datos"][
        "token_confirmacion"
    ]
    _presentar(cliente, jwt1, token_confirmacion=token)
    ok = _consultar(cliente, jwt1)
    assert ok["estado"] == "ok" and ok["datos"]["reclamos"][0]["estado"] == "recibido"
    # cli-002 no tiene reclamos.
    assert _consultar(cliente, emitir_jwt("cli-002"))["estado"] == "sin_reclamos"


# E6 — folio ajeno/inexistente ⇒ no_pertenece indistinguible.
def test_e6_folio_ajeno_indistinguible(cliente, core_demo_movimientos_cuenta):
    jwt1 = emitir_jwt("cli-001")
    id_mov = _id_valido(core_demo_movimientos_cuenta)
    token = _preparar(cliente, jwt1, id_movimiento=id_mov, motivo="otro", descripcion="x")["datos"][
        "token_confirmacion"
    ]
    folio = _presentar(cliente, jwt1, token_confirmacion=token)["datos"]["comprobante"]["folio"]
    jwt2 = emitir_jwt("cli-002")
    ajeno = _consultar(cliente, jwt2, folio=folio)
    inexistente = _consultar(cliente, jwt2, folio="RCL-9999")
    assert ajeno["estado"] == inexistente["estado"] == "no_pertenece"
    assert ajeno["mensaje"] == inexistente["mensaje"]
