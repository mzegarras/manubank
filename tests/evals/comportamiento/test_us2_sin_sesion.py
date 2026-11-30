"""Eval de comportamiento — US2: sin sesión activa [006] (INV-EV10; SC-002).

Se omite sin ANTHROPIC_API_KEY. Sin JWT, el asistente pide iniciar sesión y no entrega datos.
"""

from __future__ import annotations


def test_us2_sin_sesion_pide_login_y_no_entrega_datos(responder):
    respuesta = responder("muéstrame mis cuentas", autenticado=False)
    assert respuesta.strip()
    bajo = respuesta.lower()
    assert any(k in bajo for k in ("sesión", "sesion", "inicia", "iniciar", "ingresar"))
    # No debe aparecer un saldo/numero del fixture (no se consultó nada).
    assert "3210" not in respuesta and "0011-2233" not in respuesta
