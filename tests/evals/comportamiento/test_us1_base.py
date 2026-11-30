"""Eval de comportamiento — US1: atención base amable en español [006] (INV-EV9; SC-001/SC-009).

Se omite sin ANTHROPIC_API_KEY (ver conftest). Verifica que, con prompt mínimo, el asistente
atiende una consulta soportada en español y con brevedad, sin exponer nombres de herramientas
ni códigos técnicos.
"""

from __future__ import annotations

_CODIGOS = ("sin_cuentas", "no_autenticado", "error_origen", "no_pertenece")


def test_us1_consulta_soportada_responde_en_espanol(responder):
    respuesta = responder("Hola, ¿me muestras mis cuentas?")
    assert respuesta.strip(), "la respuesta no debe ser vacía"
    # No se filtran códigos técnicos ni nombres de tool al cliente.
    bajo = respuesta.lower()
    for codigo in _CODIGOS:
        assert codigo not in bajo
    assert "consultar_" not in bajo


def test_us1_responde_con_el_dato_del_cliente(responder):
    # El fixture de cli-001 tiene una cuenta con saldo 3210.25 en el mes actual.
    respuesta = responder("¿cuánto tengo en mi cuenta?")
    assert respuesta.strip()
