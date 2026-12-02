"""Unit — `id_movimiento` distingue cargos duplicados por su `id_tx` [013].

Un cargo duplicado (mismo comercio, importe, tarjeta y hasta el mismo minuto) debe seguir siendo
distinguible: el identificador expuesto es el número de transacción del origen (`id_tx`), no el
contenido. Si no hay `id_tx`, cae a un hash de contenido (fallback).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from src.mcp_tarjetas.models import MovimientoTarjeta


def _mov(**kw) -> MovimientoTarjeta:
    base = {
        "numero_tarjeta": "4111-1111-1111-4321",
        "fecha_hora": datetime(2026, 12, 2, 13, 0),
        "glosa": "Tienda XYZ",
        "moneda": "PEN",
        "importe": Decimal("-250.00"),
        "saldo": Decimal("-1000.00"),
    }
    base.update(kw)
    return MovimientoTarjeta(**base)


def test_cargo_duplicado_mismo_contenido_ids_distintos_por_id_tx():
    # Dos cobros IGUALES en todo (incluso el mismo instante) pero con tx distinto ⇒ ids distintos.
    a = _mov(id_tx="tx-0007")
    b = _mov(id_tx="tx-0008")
    assert a.id_movimiento == "tx-0007"
    assert b.id_movimiento == "tx-0008"
    assert a.id_movimiento != b.id_movimiento


def test_sin_id_tx_cae_a_hash_de_contenido():
    m = _mov()
    assert m.id_movimiento.startswith("mov_")  # fallback (hash de contenido)


def test_sin_id_tx_contenido_identico_colisiona_por_diseno():
    # Documenta el límite del fallback: sin id_tx, dos movimientos idénticos NO se distinguen.
    assert _mov().id_movimiento == _mov().id_movimiento
