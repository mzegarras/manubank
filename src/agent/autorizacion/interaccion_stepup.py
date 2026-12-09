"""Interacción de autorización del pago por enlace, en el **cliente del agente** ([030]).

Cuando `confirmar_pago` devuelve `requiere_autorizacion`, aquí se (1) valida la URL (HTTPS + allowlist),
(2) se imprime el enlace al cliente (y opcionalmente se abre el navegador) y (3) se hace *polling* de
`confirmar_pago` hasta un estado terminal. **La URL nunca llega al modelo** (INV-030-5/14): el *loop* vive en
código del cliente y solo el resultado terminal (sin URL) se devuelve al LLM.

Es el único wrapper del agente que **no** es routing puro (desviación justificada en plan.md; se compone con
`construir_tool_mcp`). La E/S (`InteraccionIO`) es inyectable para pruebas (sin navegador ni esperas reales).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from src.shared.seguridad.url_allowlist import validar_url_autorizacion

# Estados terminales de `confirmar_pago`: detienen el *polling* y se devuelven al LLM.
TERMINALES = {
    "pago_realizado",
    "pago_rechazado",
    "pago_expirado",
    "no_pertenece",
    "no_autenticado",
    "error_origen",
    "datos_invalidos",
    "fondos_insuficientes",
}

_ERROR_ENLACE = {
    "estado": "error_origen",
    "mensaje": "No se pudo validar el enlace de autorización del pago.",
    "datos": {},
}


@dataclass
class InteraccionIO:
    """E/S del cliente (inyectable). Por defecto: imprime por stdout y espera con `time.sleep`."""

    imprimir: Callable[[str], None] = print
    dormir: Callable[[float], None] = time.sleep
    abrir: Callable[[str], None] | None = None  # opcional: abrir el navegador


def conducir_autorizacion(
    invocar: Callable[[], dict],
    *,
    dominios: tuple[str, ...] | list[str],
    poll_seg: float,
    poll_max_seg: float,
    io: InteraccionIO | None = None,
) -> dict:
    """Conduce el flujo y devuelve el resultado **terminal** de `confirmar_pago`. `invocar` ejecuta una
    llamada a `confirmar_pago` (mismo `payment_id`) y devuelve su `{estado, mensaje, datos}`."""
    io = io or InteraccionIO()
    res = invocar()
    if res.get("estado") != "requiere_autorizacion":
        return res  # p. ej. ya terminal, o pago_pendiente sin enlace (no debería)

    url = (res.get("datos") or {}).get("url")
    if not validar_url_autorizacion(url, dominios):
        return dict(_ERROR_ENLACE)  # fail-closed: no abrimos ni exponemos la URL al modelo

    io.imprimir(f"Abre este enlace para autorizar el pago:\n{url}")
    if io.abrir is not None:
        io.abrir(url)

    esperado = 0.0
    while esperado < poll_max_seg:
        io.dormir(poll_seg)
        esperado += poll_seg
        res = invocar()
        if res.get("estado") in TERMINALES:
            return res
    return res  # timeout: último estado (pago_pendiente); nunca lleva la URL
