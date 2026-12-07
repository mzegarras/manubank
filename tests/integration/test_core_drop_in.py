"""Drop-in del MCP contra el core real [021] (T033, FR-025).

`CoreCuentasHttp` (el cliente del MCP) habla con el core real a través del transporte `TestClient`
(inyectado como `http`). Se valida que las 5 operaciones y la idempotencia funcionan end-to-end sin
cambios en el MCP salvo el transporte. Modo relajado (delegado=None, JWT crudo); la verificación OBO
se prueba aparte (T032).
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasHttp, FondosInsuficientes
from tests.conftest import emitir_jwt

_AHORROS = "0011-2233-4455-1234"
_JWT = emitir_jwt("cli-001")


@pytest.fixture
def core_http(tmp_path, monkeypatch):
    from src.core_cuentas import server

    monkeypatch.setenv("MANUBANK_AUTH_FAKE", "true")
    monkeypatch.delenv("MANUBANK_APP_TOKEN_AUDIENCE", raising=False)
    monkeypatch.setenv("MANUBANK_CORE_DB_PATH", str(tmp_path / "core.db"))
    server.reiniciar()
    tc = TestClient(server.app)
    tc.__enter__()
    try:
        yield CoreCuentasHttp("http://core-test", http=tc)  # delegado=None ⇒ JWT crudo (relajado)
    finally:
        tc.__exit__(None, None, None)
        server.reiniciar()


def test_drop_in_cuentas(core_http):
    cuentas = core_http.cuentas_del_usuario(jwt_usuario=_JWT)
    assert len(cuentas) == 2
    assert all(c.numero_cuenta for c in cuentas)


def test_drop_in_movimientos(core_http):
    movs = core_http.movimientos_de_cuenta(jwt_usuario=_JWT, anio=2026, mes=11)
    assert len(movs) == 12
    assert any(m.glosa == "Supermercado Metro Lima" for m in movs)


def test_drop_in_registrar_capturar_idempotente(core_http):
    ref = core_http.registrar(
        jwt_usuario=_JWT,
        payment_id="d1",
        origen=_AHORROS,
        beneficiario="B",
        importe=Decimal("100.00"),
        moneda="PEN",
        concepto="c",
    )
    assert ref.startswith("RSV-")
    folio = core_http.capturar(jwt_usuario=_JWT, payment_id="d1", token_transaccion="t")
    assert folio.startswith("PAY-")
    assert core_http.capturar(jwt_usuario=_JWT, payment_id="d1", token_transaccion="t") == folio


def test_drop_in_cancelar(core_http):
    core_http.registrar(
        jwt_usuario=_JWT,
        payment_id="d3",
        origen=_AHORROS,
        beneficiario="B",
        importe=Decimal("10.00"),
        moneda="PEN",
        concepto="c",
    )
    core_http.cancelar(jwt_usuario=_JWT, payment_id="d3")  # no levanta


def test_drop_in_fondos_insuficientes(core_http):
    with pytest.raises(FondosInsuficientes):
        core_http.registrar(
            jwt_usuario=_JWT,
            payment_id="d2",
            origen=_AHORROS,
            beneficiario="B",
            importe=Decimal(999999),
            moneda="PEN",
            concepto="c",
        )
