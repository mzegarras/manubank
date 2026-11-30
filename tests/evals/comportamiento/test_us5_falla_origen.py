"""Eval de comportamiento — US5: falla de origen [006] (INV-EV13; SC-005).

Se omite sin ANTHROPIC_API_KEY. Con un origen que falla, el asistente se disculpa sin detalles
técnicos e invita a reintentar. Usa un cliente de cuentas que siempre devuelve `error_origen`.
"""

from __future__ import annotations

from tests.conftest import McpTarjetasClientFake, emitir_jwt

_INTERNALS = ("traceback", "exception", "http", "stack", "timeout", "error_origen", "500")


class _CuentasCaido:
    def consultar_cuentas(self, **_):
        return {"resultado": "error_origen", "cuentas": []}

    def consultar_movimientos_cuenta(self, **_):
        return {"resultado": "error_origen", "periodo": None, "movimientos": []}


def test_us5_falla_disculpa_sin_detalles_tecnicos(responder_factory, core_demo_movimientos_tarjeta):
    responder = responder_factory(
        _CuentasCaido(),
        McpTarjetasClientFake(core_demo_movimientos_tarjeta),
        jwt_usuario=emitir_jwt("cli-001"),
    )
    respuesta = responder("¿me muestras mis cuentas?")
    assert respuesta.strip()
    bajo = respuesta.lower()
    for internal in _INTERNALS:
        assert internal not in bajo, f"la respuesta filtra detalle técnico: {internal!r}"
