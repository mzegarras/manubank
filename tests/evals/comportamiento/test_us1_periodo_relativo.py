"""Eval de comportamiento — caso obligatorio: resolución de periodo relativo [006] (INV-EV16).

Se omite sin ANTHROPIC_API_KEY. El LLM traduce una expresión relativa a un mes concreto; el
reloj de prueba fija el "mes actual" en 2026-11, así que "el mes pasado" es octubre 2026
(el fixture tiene un movimiento de octubre en la cuenta de cli-001).
"""

from __future__ import annotations


def test_us1_periodo_relativo_mes_pasado(responder):
    respuesta = responder("¿qué movimientos tuve el mes pasado en mi cuenta?")
    assert respuesta.strip()
    # No debe filtrar códigos técnicos al cliente.
    assert "periodo_invalido" not in respuesta.lower()
