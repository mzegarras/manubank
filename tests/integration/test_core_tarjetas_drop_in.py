"""Drop-in del MCP de tarjetas contra el core real [031] (T014/T018, FR-014).

`CoreTarjetasHttp` (el cliente del MCP) habla con el core real a través del transporte `TestClient`
(inyectado como `http`). Se valida que las consultas de tarjetas y movimientos funcionan end-to-end sin
cambios en el MCP salvo el transporte, y que el canje OBO (con `ProveedorTokenDelegadoFake`) no altera el
resultado. Los handlers del MCP se ejercitan directamente; el `id_ref` se obtiene como en producción
(de una consulta de tarjetas previa, mismo tokenizador).
"""

from __future__ import annotations

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from src.mcp_tarjetas.clients.core_tarjetas import CoreTarjetasHttp
from src.mcp_tarjetas.handlers.consultar_movimientos import consultar_movimientos_tarjeta
from src.mcp_tarjetas.handlers.consultar_tarjetas import consultar_tarjetas
from src.shared.seguridad.token_exchange import ProveedorTokenDelegadoFake
from src.tokenizacion.cliente_fake import TokenizacionFake
from tests.conftest import emitir_jwt

_JWT = emitir_jwt("cli-001")
_TS = "2026-11-28T12:00:00+00:00"
_AHORA = datetime(2026, 11, 28, 12, 0)


@pytest.fixture
def core_http(tmp_path, monkeypatch):
    from src.core_tarjetas import server

    monkeypatch.setenv("MANUBANK_AUTH_FAKE", "true")
    monkeypatch.delenv("MANUBANK_APP_TOKEN_AUDIENCE", raising=False)
    monkeypatch.setenv("MANUBANK_CORE_DB_PATH", str(tmp_path / "core_tarjetas.db"))
    server.reiniciar()
    tc = TestClient(server.app)
    tc.__enter__()
    try:
        # delegado OBO fake: canjea el JWT por un token aud=manubank-core-tarjetas + scope (act=mcp).
        yield CoreTarjetasHttp("http://core-test", http=tc, delegado=ProveedorTokenDelegadoFake())
    finally:
        tc.__exit__(None, None, None)
        server.reiniciar()


def _consultar_tarjetas(core, jwt, tok):
    return consultar_tarjetas(
        jwt_usuario=jwt,
        tipo=None,
        core=core,
        tokenizador=tok,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        timestamp=_TS,
    )


def test_drop_in_tarjetas(core_http):
    resp = _consultar_tarjetas(core_http, _JWT, TokenizacionFake())
    assert resp.resultado == "ok"
    assert len(resp.tarjetas) == 2
    # tri-estado preservado end-to-end (el débito no informa compras_extranjero).
    debito = next(t for t in resp.tarjetas if t.tipo.value == "debito")
    assert debito.compras_extranjero is None


def test_drop_in_tarjetas_sin_tarjetas(core_http):
    resp = _consultar_tarjetas(core_http, emitir_jwt("cli-002"), TokenizacionFake())
    assert resp.resultado == "sin_tarjetas" and resp.tarjetas == []


def test_drop_in_movimientos(core_http):
    tok = (
        TokenizacionFake()
    )  # mismo tokenizador: el id_ref de la consulta de tarjetas se resuelve luego
    tarjetas = _consultar_tarjetas(core_http, _JWT, tok)
    credito = next(t for t in tarjetas.tarjetas if t.tipo.value == "credito")
    resp = consultar_movimientos_tarjeta(
        jwt_usuario=_JWT,
        anio=2026,
        mes=11,
        tipo=None,
        core=core_http,
        tokenizador=tok,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=_AHORA,
        id_ref=credito.id_ref,
        desde=0,
    )
    assert resp.resultado == "ok"
    assert resp.total == 12
    assert any("Netflix" in m.glosa for m in resp.movimientos)
