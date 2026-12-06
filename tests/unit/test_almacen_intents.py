"""Unit del almacén de intents de pago ([019], T027): TTL, terna, estados e idempotencia."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from src.mcp_cuentas.almacen_intents import AlmacenIntentsEnMemoria
from src.mcp_cuentas.models_pago import EstadoIntent

AHORA = datetime(2026, 12, 5, 12, 0)
TERNA = ("cli-001", "app-agente", "conv-1")
OTRA_TERNA = ("cli-002", "app-agente", "conv-1")


def _crear(almacen: AlmacenIntentsEnMemoria, ahora=AHORA):
    return almacen.crear(
        terna=TERNA,
        origen_numero="0011-2233-4455-1234",
        origen_masked="*** 1234",
        beneficiario="0099-8877-6655-4321",
        beneficiario_masked="*** 4321",
        importe=Decimal("200.00"),
        moneda="PEN",
        concepto="arriendo",
        ahora=ahora,
    )


def test_crear_y_obtener_en_la_terna():
    almacen = AlmacenIntentsEnMemoria()
    intent = _crear(almacen)
    assert intent.payment_id.startswith("pay_")
    assert almacen.obtener(terna=TERNA, payment_id=intent.payment_id) is intent


def test_payment_id_de_otra_terna_es_inexistente():
    almacen = AlmacenIntentsEnMemoria()
    intent = _crear(almacen)
    assert almacen.obtener(terna=OTRA_TERNA, payment_id=intent.payment_id) is None


def test_payment_id_ausente_o_desconocido():
    almacen = AlmacenIntentsEnMemoria()
    assert almacen.obtener(terna=TERNA, payment_id="") is None
    assert almacen.obtener(terna=TERNA, payment_id="pay_nope") is None


def test_vencido_por_ttl_salvo_ejecutado():
    almacen = AlmacenIntentsEnMemoria(ttl_segundos=600)
    intent = _crear(almacen)
    futuro = AHORA + timedelta(seconds=601)
    assert almacen.vencido(intent, ahora=futuro) is True
    # Un intent ya ejecutado nunca vence (el replay idempotente debe seguir resolviendo al folio).
    intent.estado = EstadoIntent.ejecutado
    assert almacen.vencido(intent, ahora=futuro) is False


def test_fabrica_de_payment_id_inyectable():
    secuencia = iter(["pay_aaa", "pay_bbb"])
    almacen = AlmacenIntentsEnMemoria(generador_id=lambda: next(secuencia))
    assert _crear(almacen).payment_id == "pay_aaa"
    assert _crear(almacen).payment_id == "pay_bbb"
