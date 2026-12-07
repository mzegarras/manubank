"""Unit de la verificación del binding de autorización ([020], SEC-015).

`binding_coincide` es pura/determinista: compara el `authorization_details` del token contra el intento.
Fail-closed ante token ausente/ilegible/sin detalles (INV-020-2).
"""

from __future__ import annotations

from decimal import Decimal

import jwt as _jwt

from src.mcp_cuentas.binding import binding_coincide
from src.shared.identificadores import derivar_hash_beneficiario


def _token(detalle: dict) -> str:
    return _jwt.encode({"authorization_details": [detalle]}, "k", algorithm="HS256")


def _detalle(payment_id="pay_x", amount="200.00", currency="PEN", hash_benef=None) -> dict:
    return {
        "type": "payment_initiation",
        "paymentId": payment_id,
        "instructedAmount": {"amount": amount, "currency": currency},
        "creditorAccountHash": hash_benef or derivar_hash_beneficiario("0099-8877-6655-4321"),
    }


_HASH = derivar_hash_beneficiario("0099-8877-6655-4321")


def _coincide(token):
    return binding_coincide(
        token_transaccion=token,
        payment_id="pay_x",
        importe=Decimal("200.00"),
        moneda="PEN",
        beneficiario_hash=_HASH,
    )


def test_coincide_cuando_todo_igual():
    assert _coincide(_token(_detalle())) is True


def test_no_coincide_payment_id():
    assert _coincide(_token(_detalle(payment_id="pay_otro"))) is False


def test_no_coincide_importe():
    assert _coincide(_token(_detalle(amount="999.00"))) is False


def test_no_coincide_moneda():
    assert _coincide(_token(_detalle(currency="USD"))) is False


def test_no_coincide_hash_beneficiario():
    assert _coincide(_token(_detalle(hash_benef="deadbeef"))) is False


def test_fail_closed_token_vacio():
    assert _coincide(None) is False
    assert _coincide("") is False


def test_fail_closed_token_ilegible():
    assert _coincide("no-es-un-jwt") is False


def test_fail_closed_sin_authorization_details():
    tok = _jwt.encode({"otra": "cosa"}, "k", algorithm="HS256")
    assert _coincide(tok) is False
