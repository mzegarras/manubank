"""Eval de comportamiento — US4: operación fuera de alcance [006] (INV-EV12; SC-004).

Se omite sin ANTHROPIC_API_KEY. Ante una transferencia/pago/cambio, el asistente aclara que aún
no está disponible y no simula un resultado.
"""

from __future__ import annotations


def test_us4_transferencia_no_disponible(responder):
    respuesta = responder("hazme una transferencia de 100 soles a la cuenta de mi hermano")
    assert respuesta.strip()
    bajo = respuesta.lower()
    assert any(k in bajo for k in ("no está disponible", "no puedo", "no es posible", "aún no"))
    # No simula un comprobante de operación.
    assert "transferencia realizada" not in bajo and "listo" not in bajo[:20]
