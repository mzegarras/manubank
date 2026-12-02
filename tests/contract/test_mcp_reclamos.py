"""Contrato del MCP de Reclamos [013] — INV-MR* (specs/013-gestion-reclamos/contracts/mcp.reclamos.md).

Ejecuta los handlers reales con core y almacén en memoria (sin red). Fija el gate del Principio VIII,
la idempotencia, la pertenencia indistinguible y la ausencia del número de producto en la salida.
"""

from __future__ import annotations

from datetime import UTC, datetime

from src.mcp_reclamos.almacen_tokens import AlmacenTokensEnMemoria
from src.mcp_reclamos.clients.core_reclamos import CoreReclamosFake
from src.mcp_reclamos.handlers.consultar_reclamos import consultar_reclamos
from src.mcp_reclamos.handlers.preparar_reclamo import preparar_reclamo
from src.mcp_reclamos.handlers.presentar_reclamo import presentar_reclamo
from src.mcp_reclamos.models import Motivo
from tests.conftest import emitir_jwt

_AHORA = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
_ID_OK = "mov_cli001_1"


def _core() -> CoreReclamosFake:
    return CoreReclamosFake(
        ids_validos_por_sub={"cli-001": {_ID_OK}},
        generador_folio=lambda: "RCL-0001",
        fecha_actual="2026-12-01",
    )


def _preparar(core, almacen, *, sub="cli-001", id_movimiento=_ID_OK):
    return preparar_reclamo(
        jwt_usuario=emitir_jwt(sub),
        id_movimiento=id_movimiento,
        motivo=Motivo.cargo_no_reconocido,
        descripcion="no reconozco este cargo",
        core=core,
        almacen=almacen,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
    )


def _presentar(core, almacen, token, *, sub="cli-001"):
    return presentar_reclamo(
        jwt_usuario=emitir_jwt(sub),
        token_confirmacion=token,
        core=core,
        almacen=almacen,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
    )


# INV-MR1 — presentar sin token válido NO crea.
def test_presentar_sin_token_no_crea():
    core, almacen = _core(), AlmacenTokensEnMemoria()
    r = _presentar(core, almacen, None)
    assert r.resultado == "token_invalido"
    assert core.reclamos_del_usuario(jwt_usuario=emitir_jwt("cli-001")) == []


def test_presentar_token_inventado_no_crea():
    core, almacen = _core(), AlmacenTokensEnMemoria()
    r = _presentar(core, almacen, "cnf_inventado")
    assert r.resultado == "token_invalido"
    assert core.reclamos_del_usuario(jwt_usuario=emitir_jwt("cli-001")) == []


# INV-MR2 — token de otra conversación/cliente no es válido.
def test_token_de_otra_terna_no_crea():
    core, almacen = _core(), AlmacenTokensEnMemoria()
    prep = _preparar(core, almacen, sub="cli-001")
    r = _presentar(core, almacen, prep.token_confirmacion, sub="cli-002")
    assert r.resultado == "token_invalido"


# INV-MR1/feliz — con token válido crea y devuelve comprobante sin número de producto.
def test_preparar_y_presentar_crea_reclamo():
    core, almacen = _core(), AlmacenTokensEnMemoria()
    prep = _preparar(core, almacen)
    assert prep.resultado == "ok" and prep.token_confirmacion
    r = _presentar(core, almacen, prep.token_confirmacion)
    assert r.resultado == "reclamo_creado"
    assert r.comprobante["folio"] == "RCL-0001"
    assert r.comprobante["estado"] == "recibido"
    assert r.comprobante["id_movimiento"] == _ID_OK
    # INV-MR6: nunca el número de producto en la salida.
    assert "numero" not in str(r.comprobante).lower()


# INV-MR3 — idempotencia: mismo token no crea un segundo reclamo.
def test_replay_mismo_token_mismo_folio():
    core, almacen = _core(), AlmacenTokensEnMemoria()
    prep = _preparar(core, almacen)
    r1 = _presentar(core, almacen, prep.token_confirmacion)
    r2 = _presentar(core, almacen, prep.token_confirmacion)
    assert r1.comprobante["folio"] == r2.comprobante["folio"] == "RCL-0001"
    assert len(core.reclamos_del_usuario(jwt_usuario=emitir_jwt("cli-001"))) == 1


# INV-MR4 — movimiento ajeno/inexistente ⇒ no_pertenece indistinguible, sin emitir token.
def test_movimiento_ajeno_e_inexistente_indistinguibles():
    core, almacen = _core(), AlmacenTokensEnMemoria()
    ajeno = _preparar(core, almacen, id_movimiento="mov_de_otro")
    inexistente = _preparar(core, almacen, id_movimiento="mov_no_existe")
    assert ajeno.resultado == inexistente.resultado == "no_pertenece"
    assert ajeno.token_confirmacion is None and inexistente.token_confirmacion is None


# INV-MR5 — consultar: sin_reclamos y folio ajeno indistinguible.
def test_consultar_sin_reclamos():
    core = _core()
    r = consultar_reclamos(
        jwt_usuario=emitir_jwt("cli-001"),
        folio=None,
        core=core,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
    )
    assert r.resultado == "sin_reclamos"
    assert r.reclamos == []


def test_consultar_folio_ajeno_no_pertenece():
    core, almacen = _core(), AlmacenTokensEnMemoria()
    prep = _preparar(core, almacen)
    _presentar(core, almacen, prep.token_confirmacion)  # crea RCL-0001 para cli-001
    # Otro cliente consulta ese folio: indistinguible de inexistente.
    r_ajeno = consultar_reclamos(
        jwt_usuario=emitir_jwt("cli-002"),
        folio="RCL-0001",
        core=core,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
    )
    r_inexistente = consultar_reclamos(
        jwt_usuario=emitir_jwt("cli-002"),
        folio="RCL-9999",
        core=core,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
    )
    assert r_ajeno.resultado == r_inexistente.resultado == "no_pertenece"


# INV-MR* — sin sesión ⇒ no_autenticado en las tres operaciones (identidad desde el JWT).
def test_sin_sesion_no_autenticado():
    core, almacen = _core(), AlmacenTokensEnMemoria()
    prep = preparar_reclamo(
        jwt_usuario=None,
        id_movimiento=_ID_OK,
        motivo=Motivo.otro,
        descripcion="x",
        core=core,
        almacen=almacen,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
    )
    pres = presentar_reclamo(
        jwt_usuario=None,
        token_confirmacion="x",
        core=core,
        almacen=almacen,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
    )
    cons = consultar_reclamos(
        jwt_usuario=None,
        folio=None,
        core=core,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
    )
    assert prep.resultado == pres.resultado == cons.resultado == "no_autenticado"
