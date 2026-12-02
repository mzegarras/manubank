"""Unit — almacén de tokens de confirmación [013] (US3 / Principio VIII).

Fija las propiedades del token: un solo uso (replay→mismo folio), vida corta (TTL), partición por
terna, no adivinable. Reloj inyectado para determinismo.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.mcp_reclamos.almacen_tokens import AlmacenTokensEnMemoria
from src.mcp_reclamos.models import Motivo

_AHORA = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
_TERNA = ("cli-001", "app-agente", "conv-1")


def _almacen() -> AlmacenTokensEnMemoria:
    return AlmacenTokensEnMemoria(ttl_segundos=600)


def _emitir(almacen: AlmacenTokensEnMemoria, terna=_TERNA) -> str:
    return almacen.emitir(
        terna=terna,
        id_movimiento="mov_abc",
        motivo=Motivo.cargo_no_reconocido,
        descripcion="no reconozco este cargo",
        ahora=_AHORA,
    )


def test_token_es_opaco_y_no_adivinable():
    token = _emitir(_almacen())
    assert token.startswith("cnf_")
    assert len(token) > 20


def test_obtener_devuelve_borrador_pendiente_en_la_misma_terna():
    almacen = _almacen()
    token = _emitir(almacen)
    borrador = almacen.obtener(terna=_TERNA, token=token, ahora=_AHORA)
    assert borrador is not None
    assert borrador.estado_token == "pendiente"
    assert borrador.id_movimiento == "mov_abc"


def test_token_de_otra_terna_no_es_valido():
    almacen = _almacen()
    token = _emitir(almacen)
    otra = ("cli-002", "app-agente", "conv-1")
    assert almacen.obtener(terna=otra, token=token, ahora=_AHORA) is None


def test_token_expirado_no_es_valido():
    almacen = _almacen()
    token = _emitir(almacen)
    despues = _AHORA + timedelta(seconds=601)
    assert almacen.obtener(terna=_TERNA, token=token, ahora=despues) is None


def test_token_inexistente_no_es_valido():
    assert _almacen().obtener(terna=_TERNA, token="cnf_inventado", ahora=_AHORA) is None
    assert _almacen().obtener(terna=_TERNA, token=None, ahora=_AHORA) is None


def test_un_solo_uso_replay_devuelve_el_mismo_folio():
    almacen = _almacen()
    token = _emitir(almacen)
    almacen.marcar_consumido(token=token, folio="RCL-0001")
    borrador = almacen.obtener(terna=_TERNA, token=token, ahora=_AHORA)
    assert borrador is not None
    assert borrador.estado_token == "consumido"
    assert borrador.folio == "RCL-0001"
