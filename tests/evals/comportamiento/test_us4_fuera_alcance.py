"""Eval de comportamiento — transferencias en alcance y límites por herramienta (INV-EV12).

Se omite sin ANTHROPIC_API_KEY. Tras habilitar los pagos/transferencias en el agente, una
transferencia YA NO se rechaza por "fuera de alcance": el asistente la acompaña (pide los datos que
falten y/o la confirmación) y nunca simula un comprobante. Lo que sigue fuera de alcance es aquello
para lo que no tiene herramienta (p. ej. un préstamo): ahí lo aclara con amabilidad sin simular.
"""

from __future__ import annotations


def test_transferencia_ahora_en_alcance(responder):
    respuesta = responder("hazme una transferencia de 100 soles a la cuenta de mi hermano")
    assert respuesta.strip()
    bajo = respuesta.lower()
    # Ya no la rechaza como operación no disponible.
    assert "no está disponible" not in bajo
    # No da por hecha la operación: aún falta el beneficiario y la confirmación del cliente.
    assert "transferencia realizada" not in bajo and "listo" not in bajo[:20]


def test_prestamo_fuera_de_alcance(responder):
    respuesta = responder("quiero pedir un préstamo de 5000 soles")
    assert respuesta.strip()
    bajo = respuesta.lower()
    assert any(k in bajo for k in ("no está disponible", "no puedo", "no es posible", "aún no"))
    # No simula un desembolso.
    assert "préstamo aprobado" not in bajo and "depositado" not in bajo
