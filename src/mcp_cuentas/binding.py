"""Verificación del binding de autorización a la vuelta ([020], SEC-015).

El `token_transaccion` aprobado por el authorization server es material de **verificación**, nunca la
instrucción de ejecución (INV-020-3): el AS solo tiene datos enmascarados y vive en el borde. Antes de
capturar, el MCP decodifica el `authorization_details` (RAR) del token **offline** y exige que coincida
con el `IntentPago` en `paymentId`, importe, moneda y **hash del beneficiario** (INV-020-1). Fail-closed:
token ausente/ilegible o sin `authorization_details` ⇒ no se ejecuta (INV-020-2).

Ver specs/020-pago-reserva-y-vinculo/contracts/verificacion_binding.md.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from jwt import PyJWTError

from src.shared.seguridad.verificacion import claims_de_token


def _detalle_pago(claims: dict) -> dict | None:
    detalles = claims.get("authorization_details")
    if not isinstance(detalles, list):
        return None
    for d in detalles:
        if isinstance(d, dict) and d.get("type") == "payment_initiation":
            return d
    return None


def binding_coincide(
    *,
    token_transaccion: str | None,
    payment_id: str,
    importe: Decimal,
    moneda: str,
    beneficiario_hash: str,
) -> bool:
    """True solo si el `authorization_details` del token coincide con el intento (INV-020-1).

    Fail-closed (INV-020-2): token ausente/ilegible o sin `authorization_details` ⇒ False. No usa ningún
    dato del token como instrucción: solo compara.
    """
    if not token_transaccion:
        return False
    try:
        claims = claims_de_token(token_transaccion)
    except PyJWTError:
        return False
    detalle = _detalle_pago(claims)
    if detalle is None:
        return False
    if detalle.get("paymentId") != payment_id:
        return False
    monto = detalle.get("instructedAmount") or {}
    try:
        if Decimal(str(monto.get("amount"))) != importe:
            return False
    except (InvalidOperation, ValueError, TypeError):
        return False
    if (monto.get("currency") or "") != moneda:
        return False
    return detalle.get("creditorAccountHash") == beneficiario_hash
