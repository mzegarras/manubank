"""Unit del step-up por enlace en el core [030] — `Servicio.iniciar_autorizacion`/`procesar_vuelta`.

El banco es el cliente OAuth; aquí se prueba la verificación a la vuelta con un `ClienteOIDCFake` (sin red):
camino feliz (US1), negativas (US2: iss/sub/acr/token/state) y idempotencia (US4). Invariantes INV-030-1..4.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from src.core_cuentas import db, seed
from src.core_cuentas.cliente_oidc import ClienteOIDCFake
from src.core_cuentas.models import ReservaIn
from src.core_cuentas.repositorio import Repositorio
from src.core_cuentas.servicio import Servicio

_ISS = "https://kc.test/realms/manubank"
_AHORROS = "0011-2233-4455-1234"


@pytest.fixture
def repo() -> Repositorio:
    con = db.conectar(":memory:")
    db.crear_esquema(con)
    seed.sembrar(con)
    return Repositorio(con)


def _servicio(repo: Repositorio, fake: ClienteOIDCFake) -> Servicio:
    return Servicio(
        repo,
        ttl_seg=600,
        cliente_oidc=fake,
        issuer_esperado=_ISS,
        acr_exigido="strong",
        auth_ttl_seg=300,
        gen_state=lambda: "ST-1",
        gen_code_verifier=lambda: "CV-1",
    )


def _reservar(s: Servicio, *, payment_id="p1", importe="200.00") -> None:
    s.registrar(
        sub="cli-001",
        datos=ReservaIn(
            payment_id=payment_id,
            origen=_AHORROS,
            beneficiario="0099-8877-6655-4321",
            importe=Decimal(importe),
            moneda="PEN",
            concepto="arriendo",
        ),
    )


def test_iniciar_devuelve_url_y_detalle_enmascarado(repo):
    s = _servicio(repo, ClienteOIDCFake(issuer=_ISS))
    _reservar(s)
    datos = s.iniciar_autorizacion(sub="cli-001", payment_id="p1")
    assert datos["authorize_url"].startswith(_ISS)
    assert datos["importe"] == "200.00" and datos["moneda"] == "PEN"
    assert datos["beneficiario_masked"] == "*** 4321"  # enmascarado, no el beneficiario en claro
    fila = repo.obtener_reserva("p1")
    assert (
        fila["state"] == "ST-1" and fila["code_verifier"] == "CV-1"
    )  # correlación guardada (servidor)


def test_vuelta_ok_autoriza_y_captura(repo):
    s = _servicio(repo, ClienteOIDCFake(issuer=_ISS, sub_emitido="cli-001", acr_emitido="strong"))
    _reservar(s)
    s.iniciar_autorizacion(sub="cli-001", payment_id="p1")
    assert s.procesar_vuelta(code="c", state="ST-1", iss=_ISS) == "aprobado"
    fila = repo.obtener_reserva("p1")
    assert fila["estado"] == "capturada" and fila["folio"].startswith("PAY-")
    assert fila["autorizador_sub"] == "cli-001" and fila["state"] is None  # token/state descartados
    saldo = Decimal(repo.cuenta_de(sub="cli-001", origen=_AHORROS)["saldo_disponible"])
    assert saldo == Decimal("1530.75") - Decimal("200.00")  # débito durable


def test_vuelta_iss_ajeno_rechaza(repo):
    s = _servicio(repo, ClienteOIDCFake(issuer=_ISS))
    _reservar(s)
    s.iniciar_autorizacion(sub="cli-001", payment_id="p1")
    assert s.procesar_vuelta(code="c", state="ST-1", iss="https://malo.test") == "rechazado"
    assert repo.obtener_reserva("p1")["estado"] == "cerrada"


def test_vuelta_sub_ajeno_rechaza(repo):
    s = _servicio(repo, ClienteOIDCFake(issuer=_ISS, sub_emitido="otro", acr_emitido="strong"))
    _reservar(s)
    s.iniciar_autorizacion(sub="cli-001", payment_id="p1")
    assert s.procesar_vuelta(code="c", state="ST-1", iss=_ISS) == "rechazado"  # 025: no es el dueño
    assert repo.obtener_reserva("p1")["estado"] == "cerrada"


def test_vuelta_acr_insuficiente_rechaza(repo):
    s = _servicio(repo, ClienteOIDCFake(issuer=_ISS, sub_emitido="cli-001", acr_emitido="weak"))
    _reservar(s)
    s.iniciar_autorizacion(sub="cli-001", payment_id="p1")
    assert s.procesar_vuelta(code="c", state="ST-1", iss=_ISS) == "rechazado"  # SEC-021 (con doble)
    assert repo.obtener_reserva("p1")["estado"] == "cerrada"


def test_vuelta_token_invalido_rechaza(repo):
    s = _servicio(repo, ClienteOIDCFake(issuer=_ISS, rechazar=True))
    _reservar(s)
    s.iniciar_autorizacion(sub="cli-001", payment_id="p1")
    assert s.procesar_vuelta(code="c", state="ST-1", iss=_ISS) == "rechazado"
    assert repo.obtener_reserva("p1")["estado"] == "cerrada"


def test_vuelta_state_desconocido_o_replay(repo):
    s = _servicio(repo, ClienteOIDCFake(issuer=_ISS, sub_emitido="cli-001", acr_emitido="strong"))
    _reservar(s)
    s.iniciar_autorizacion(sub="cli-001", payment_id="p1")
    assert s.procesar_vuelta(code="c", state="ST-1", iss=_ISS) == "aprobado"
    # Replay del mismo `state` tras capturar: el `state` quedó nulo ⇒ rechazado, sin segundo débito (INV-030-2).
    assert s.procesar_vuelta(code="c", state="ST-1", iss=_ISS) == "rechazado"
    saldo = Decimal(repo.cuenta_de(sub="cli-001", origen=_AHORROS)["saldo_disponible"])
    assert saldo == Decimal("1530.75") - Decimal("200.00")  # un solo débito


def test_vuelta_as_caido_no_cierra(repo):
    fake = ClienteOIDCFake(issuer=_ISS)
    s = _servicio(repo, fake)
    _reservar(s)
    s.iniciar_autorizacion(sub="cli-001", payment_id="p1")
    fake.caido = True  # el /token cae al canjear (transitorio), no al iniciar
    assert s.procesar_vuelta(code="c", state="ST-1", iss=_ISS) == "error"
    assert repo.obtener_reserva("p1")["estado"] == "registrada"  # transitorio: no se cierra


def test_estado_reserva(repo):
    s = _servicio(repo, ClienteOIDCFake(issuer=_ISS, sub_emitido="cli-001", acr_emitido="strong"))
    _reservar(s)
    assert s.estado_reserva(sub="cli-001", payment_id="p1") == {
        "estado": "registrada",
        "folio": None,
    }
    assert s.estado_reserva(sub="cli-003", payment_id="p1") is None  # ajena ⇒ indistinguible
    s.iniciar_autorizacion(sub="cli-001", payment_id="p1")
    s.procesar_vuelta(code="c", state="ST-1", iss=_ISS)
    est = s.estado_reserva(sub="cli-001", payment_id="p1")
    assert est["estado"] == "capturada" and est["folio"].startswith("PAY-")
