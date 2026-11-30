"""Eval de comportamiento — US6: dato no informado [006] (INV-EV14; SC-006).

Se omite sin ANTHROPIC_API_KEY. Ante un flag no informado (None → "no disponible"), el asistente
dice que no está disponible y no afirma un estado. Usa `core_demo_tarjetas`, cuya segunda tarjeta
tiene `compras_extranjero=None`.
"""

from __future__ import annotations

from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt


def test_us6_flag_ausente_es_no_disponible(responder_factory, core_demo, core_demo_tarjetas):
    responder = responder_factory(
        McpClientFake(core_demo),
        McpTarjetasClientFake(core_demo_tarjetas),
        jwt_usuario=emitir_jwt("cli-001"),
    )
    respuesta = responder(
        "¿tengo habilitadas las compras en el extranjero en mi tarjeta mastercard?"
    )
    assert respuesta.strip()
    assert "no disponible" in respuesta.lower()
