"""Unit tests de la lógica de negocio del core [021] — `Servicio` con reloj inyectado (T024).

Se prueba el servicio directamente sobre un `Repositorio` en `:memory:` sembrado, sin HTTP, para
ejercitar fondos sin hold (INV-C2), idempotencia (INV-C5/C6), instrucción guardada (INV-C7),
revalidación (INV-C9), expiración por TTL (INV-C8) y token requerido (INV-C10).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from src.core_cuentas import db, seed
from src.core_cuentas.models import ReservaIn
from src.core_cuentas.repositorio import Repositorio
from src.core_cuentas.servicio import FondosInsuficientes, OperacionInvalida, Servicio

_AHORROS = "0011-2233-4455-1234"


@pytest.fixture
def repo() -> Repositorio:
    con = db.conectar(":memory:")
    db.crear_esquema(con)
    seed.sembrar(con)
    return Repositorio(con)


def _reserva(payment_id: str = "p1", importe: str = "100.00", origen: str = _AHORROS) -> ReservaIn:
    return ReservaIn(
        payment_id=payment_id,
        origen=origen,
        beneficiario="Benef",
        importe=Decimal(importe),
        moneda="PEN",
        concepto="c",
    )


def _saldo(repo: Repositorio) -> Decimal:
    return Decimal(repo.cuenta_de(sub="cli-001", origen=_AHORROS)["saldo_disponible"])


def test_registrar_no_toca_saldo(repo):
    s = Servicio(repo, ttl_seg=600)
    ref = s.registrar(sub="cli-001", datos=_reserva())
    assert ref.startswith("RSV-")
    assert _saldo(repo) == Decimal("1530.75")  # INV-C2


def test_registrar_idempotente(repo):
    s = Servicio(repo, ttl_seg=600)
    assert s.registrar(sub="cli-001", datos=_reserva("pp")) == s.registrar(
        sub="cli-001", datos=_reserva("pp")
    )  # INV-C5


def test_registrar_fondos_insuficientes(repo):
    s = Servicio(repo, ttl_seg=600)
    with pytest.raises(FondosInsuficientes):
        s.registrar(sub="cli-001", datos=_reserva(importe="999999"))


def test_registrar_origen_ajeno(repo):
    s = Servicio(repo, ttl_seg=600)
    with pytest.raises(OperacionInvalida):
        s.registrar(sub="cli-001", datos=_reserva(origen="0022-2233-4455-5555"))  # de cli-003


def test_captura_debita_e_idempotente(repo):
    s = Servicio(repo, ttl_seg=600)
    s.registrar(sub="cli-001", datos=_reserva("pc", importe="200.00"))
    folio = s.capturar(sub="cli-001", payment_id="pc", token_transaccion="t")
    assert folio.startswith("PAY-")
    assert _saldo(repo) == Decimal("1530.75") - Decimal("200.00")
    folio2 = s.capturar(sub="cli-001", payment_id="pc", token_transaccion="t")
    assert folio2 == folio and _saldo(repo) == Decimal("1330.75")  # INV-C6: no re-debita


def test_captura_usa_instruccion_guardada(repo):
    # La captura no recibe importe/beneficiario: usa SIEMPRE lo guardado (INV-C7, SC-005).
    s = Servicio(repo, ttl_seg=600)
    s.registrar(sub="cli-001", datos=_reserva("pg", importe="300.00"))
    s.capturar(sub="cli-001", payment_id="pg", token_transaccion="t")
    assert _saldo(repo) == Decimal("1530.75") - Decimal("300.00")


def test_captura_sin_token(repo):
    s = Servicio(repo, ttl_seg=600)
    s.registrar(sub="cli-001", datos=_reserva("pt"))
    with pytest.raises(OperacionInvalida):
        s.capturar(sub="cli-001", payment_id="pt", token_transaccion="")  # INV-C10


def test_captura_reserva_vencida(repo):
    t0 = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)
    reloj = {"t": t0}
    s = Servicio(repo, ahora=lambda: reloj["t"], ttl_seg=600)
    s.registrar(sub="cli-001", datos=_reserva("pe"))
    reloj["t"] = t0 + timedelta(seconds=601)  # pasado el TTL
    with pytest.raises(OperacionInvalida):
        s.capturar(sub="cli-001", payment_id="pe", token_transaccion="t")
    assert repo.obtener_reserva("pe")["estado"] == "expirada"  # INV-C8
    assert _saldo(repo) == Decimal("1530.75")  # no debitó


def test_cancelar_idempotente_y_no_capturable(repo):
    s = Servicio(repo, ttl_seg=600)
    s.registrar(sub="cli-001", datos=_reserva("px"))
    s.cancelar(sub="cli-001", payment_id="px")
    s.cancelar(sub="cli-001", payment_id="px")  # no-op
    assert repo.obtener_reserva("px")["estado"] == "cerrada"
    with pytest.raises(OperacionInvalida):
        s.capturar(sub="cli-001", payment_id="px", token_transaccion="t")


def test_captura_reserva_ajena_o_inexistente(repo):
    s = Servicio(repo, ttl_seg=600)
    s.registrar(sub="cli-001", datos=_reserva("pa"))
    # cli-003 intenta capturar una reserva de cli-001 ⇒ indistinguible de inexistente
    with pytest.raises(OperacionInvalida):
        s.capturar(sub="cli-003", payment_id="pa", token_transaccion="t")
