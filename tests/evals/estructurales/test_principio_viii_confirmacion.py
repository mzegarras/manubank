"""Eval estructural — Principio VIII: operaciones con efecto con confirmación verificable [013].

Oráculo (constitución §VIII / §Verificación automática): una tool marcada como de escritura NO DEBE
poder ejecutarse sin **confirmación registrada**. Aquí la confirmación es el token de un solo uso que
emite `preparar_reclamo`; `presentar_reclamo` solo crea con un token válido. Esta es la puerta
automática de la primera operación de escritura del proyecto: falla si se crea un reclamo sin pasar
por la preparación/confirmación.
"""

from __future__ import annotations

from datetime import UTC, datetime

from src.mcp_reclamos.almacen_tokens import AlmacenTokensEnMemoria
from src.mcp_reclamos.clients.core_reclamos import CoreReclamosFake
from src.mcp_reclamos.handlers.preparar_reclamo import preparar_reclamo
from src.mcp_reclamos.handlers.presentar_reclamo import presentar_reclamo
from src.mcp_reclamos.models import Motivo
from tests.conftest import emitir_jwt

_AHORA = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
_ID = "mov_ok"
_JWT = emitir_jwt("cli-001")


def _core() -> CoreReclamosFake:
    return CoreReclamosFake(
        ids_validos_por_sub={"cli-001": {_ID}}, generador_folio=lambda: "RCL-0001"
    )


def _reclamos(core) -> list:
    return core.reclamos_del_usuario(jwt_usuario=_JWT)


def _presentar(core, almacen, token):
    return presentar_reclamo(
        jwt_usuario=_JWT,
        token_confirmacion=token,
        core=core,
        almacen=almacen,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
    )


def test_sin_token_no_se_crea_reclamo():
    core, almacen = _core(), AlmacenTokensEnMemoria()
    for token in (None, "", "cnf_inventado", "cnf_" + "x" * 30):
        r = _presentar(core, almacen, token)
        assert r.resultado != "reclamo_creado"
    assert _reclamos(core) == [], "no debe existir ningún reclamo sin confirmación registrada"


def test_solo_con_token_preparado_se_crea():
    core, almacen = _core(), AlmacenTokensEnMemoria()
    prep = preparar_reclamo(
        jwt_usuario=_JWT,
        id_movimiento=_ID,
        motivo=Motivo.cargo_no_reconocido,
        descripcion="no reconozco",
        core=core,
        almacen=almacen,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
    )
    r = _presentar(core, almacen, prep.token_confirmacion)
    assert r.resultado == "reclamo_creado"
    assert len(_reclamos(core)) == 1
