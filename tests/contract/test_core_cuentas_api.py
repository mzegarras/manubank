"""Contract tests del core [021] — endpoints y estados vía TestClient (T011/T015/T019/T025).

Modo prueba relajado (`MANUBANK_AUTH_FAKE=true`, sin `MANUBANK_APP_TOKEN_AUDIENCE`): se verifica la
firma/terna del token pero no se exige aud/scope (el rechazo resource-server se prueba aparte, T032).
BD temporal por módulo (aislamiento). Contrato: contracts/core-cuentas.http.md.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from tests.conftest import emitir_jwt


@pytest.fixture
def client(tmp_path, monkeypatch):
    from src.core_cuentas import server

    monkeypatch.setenv("MANUBANK_AUTH_FAKE", "true")
    monkeypatch.delenv("MANUBANK_APP_TOKEN_AUDIENCE", raising=False)
    monkeypatch.setenv("MANUBANK_CORE_DB_PATH", str(tmp_path / "core.db"))
    monkeypatch.setenv("MANUBANK_CORE_SEED", "true")
    server.reiniciar()
    with TestClient(server.app) as c:
        yield c
    server.reiniciar()


def _auth(sub: str) -> dict:
    return {"Authorization": f"Bearer {emitir_jwt(sub)}"}


def _saldo_ahorros(client) -> Decimal:
    cuentas = client.get("/cuentas", headers=_auth("cli-001")).json()
    return Decimal(next(c for c in cuentas if c["tipo"] == "ahorros")["saldo_disponible"])


# ---- US1: saldo -------------------------------------------------------------


def test_cuentas_cli001(client):
    r = client.get("/cuentas", headers=_auth("cli-001"))
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 2
    assert {c["tipo"] for c in data} == {"ahorros", "corriente"}
    assert any(c["saldo_disponible"] == "1530.75" for c in data)  # decimal como string


def test_cuentas_sin_cuentas(client):
    r = client.get("/cuentas", headers=_auth("cli-002"))
    assert r.status_code == 200 and r.json() == []  # INV-CR4


def test_cuentas_filtro_tipo(client):
    r = client.get("/cuentas", params={"tipo": "ahorros"}, headers=_auth("cli-001"))
    assert [c["tipo"] for c in r.json()] == ["ahorros"]


def test_cuentas_sin_token_401(client):
    assert client.get("/cuentas").status_code == 401


# ---- US2: movimientos -------------------------------------------------------


def test_movimientos_noviembre(client):
    r = client.get(
        "/cuentas/movimientos", params={"anio": 2026, "mes": 11}, headers=_auth("cli-001")
    )
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 12
    assert any(m["glosa"] == "Supermercado Metro Lima" and m["importe"] == "-120.50" for m in data)


def test_movimientos_mes_vacio(client):
    r = client.get(
        "/cuentas/movimientos", params={"anio": 2026, "mes": 9}, headers=_auth("cli-001")
    )
    assert r.status_code == 200 and r.json() == []  # INV-CR6


def test_movimientos_numero_ajeno_vacio(client):
    # 0022-...-5555 es de cli-003; cli-001 no debe ver nada (INV-CR7, anti-enumeración)
    r = client.get(
        "/cuentas/movimientos",
        params={"anio": 2026, "mes": 11, "numero": "0022-2233-4455-5555"},
        headers=_auth("cli-001"),
    )
    assert r.json() == []


def test_movimientos_duplicados_por_idtx(client):
    r = client.get(
        "/cuentas/movimientos", params={"anio": 2026, "mes": 12}, headers=_auth("cli-001")
    )
    streaming = [m for m in r.json() if m["glosa"] == "Pago suscripcion streaming"]
    assert len(streaming) == 2
    assert streaming[0]["id_tx"] != streaming[1]["id_tx"]


# ---- US3: crear intención / reserva ----------------------------------------


def test_reserva_saldo_intacto(client):
    before = _saldo_ahorros(client)
    r = client.post(
        "/cuentas/pagos/reservas",
        headers=_auth("cli-001"),
        json={
            "payment_id": "pay-1",
            "origen": "0011-2233-4455-1234",
            "beneficiario": "Juan Perez",
            "importe": "100.00",
            "moneda": "PEN",
            "concepto": "prueba",
        },
    )
    assert r.status_code == 200 and r.json()["reserva_ref"].startswith("RSV-")
    assert _saldo_ahorros(client) == before  # INV-C2


def test_reserva_idempotente(client):
    body = {
        "payment_id": "pay-2",
        "origen": "0011-2233-4455-1234",
        "beneficiario": "X",
        "importe": "50.00",
        "moneda": "PEN",
        "concepto": "c",
    }
    r1 = client.post("/cuentas/pagos/reservas", headers=_auth("cli-001"), json=body)
    r2 = client.post("/cuentas/pagos/reservas", headers=_auth("cli-001"), json=body)
    assert r1.json()["reserva_ref"] == r2.json()["reserva_ref"]  # INV-C5


def test_reserva_fondos_insuficientes_409(client):
    r = client.post(
        "/cuentas/pagos/reservas",
        headers=_auth("cli-001"),
        json={
            "payment_id": "pay-3",
            "origen": "0011-2233-4455-1234",
            "beneficiario": "X",
            "importe": "999999.00",
            "moneda": "PEN",
            "concepto": "c",
        },
    )
    assert r.status_code == 409  # INV-C3 / INV-CR8


# ---- US4: captura / cancelación --------------------------------------------


def test_captura_debita_e_idempotente(client):
    body = {
        "payment_id": "pay-4",
        "origen": "0011-2233-4455-1234",
        "beneficiario": "X",
        "importe": "100.00",
        "moneda": "PEN",
        "concepto": "c",
    }
    client.post("/cuentas/pagos/reservas", headers=_auth("cli-001"), json=body)
    before = _saldo_ahorros(client)
    cab = _auth("cli-001")
    r1 = client.post("/cuentas/pagos/reservas/pay-4/captura", headers=cab)
    assert r1.status_code == 200 and r1.json()["folio"].startswith("PAY-")
    assert _saldo_ahorros(client) == before - Decimal("100.00")  # debita (D4)
    r2 = client.post("/cuentas/pagos/reservas/pay-4/captura", headers=cab)
    assert r2.json()["folio"] == r1.json()["folio"]  # INV-C6
    assert _saldo_ahorros(client) == before - Decimal("100.00")  # no re-debita


def test_cancelacion_idempotente_y_no_capturable(client):
    body = {
        "payment_id": "pay-6",
        "origen": "0011-2233-4455-1234",
        "beneficiario": "X",
        "importe": "10.00",
        "moneda": "PEN",
        "concepto": "c",
    }
    client.post("/cuentas/pagos/reservas", headers=_auth("cli-001"), json=body)
    assert (
        client.post(
            "/cuentas/pagos/reservas/pay-6/cancelacion", headers=_auth("cli-001")
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/cuentas/pagos/reservas/pay-6/cancelacion", headers=_auth("cli-001")
        ).status_code
        == 200
    )
    r = client.post("/cuentas/pagos/reservas/pay-6/captura", headers=_auth("cli-001"))
    assert r.status_code == 404  # reserva cerrada ⇒ no capturable


# ---- [030] Step-up por enlace: el borde inicia/retorna SIN identidad de usuario ----


def test_autorizacion_borde_sin_token_de_usuario(client):
    # [030] El borde (navegador anónimo) inicia la autorización por `payment_id` (capacidad opaca):
    # NO exige JWT de usuario; la identidad del dueño se verifica en la vuelta. Regresión del bug
    # "Enlace no válido" (antes se filtraba la reserva por el sub del llamante, que el borde no tiene).
    body = {
        "payment_id": "pay_a1",
        "origen": "0011-2233-4455-1234",
        "beneficiario": "0099-8877-6655-4321",
        "importe": "100.00",
        "moneda": "PEN",
        "concepto": "c",
    }
    client.post("/cuentas/pagos/reservas", headers=_auth("cli-001"), json=body)
    r = client.post("/cuentas/pagos/reservas/pay_a1/autorizacion")  # SIN Authorization
    assert r.status_code == 200
    d = r.json()
    assert d["importe"] == "100.00" and d["moneda"] == "PEN"
    assert d["beneficiario_masked"] == "*** 4321" and "0099-8877-6655-4321" not in str(d)
    assert "authorize_url" in d


def test_vuelta_state_desconocido_rechaza(client):
    # [030] La vuelta se resuelve por `state` (no por identidad del llamante); state desconocido ⇒ rechazado.
    r = client.post(
        "/cuentas/pagos/autorizacion/vuelta", json={"code": "c", "state": "no-existe", "iss": "x"}
    )
    assert r.status_code == 200 and r.json()["resultado"] == "rechazado"
