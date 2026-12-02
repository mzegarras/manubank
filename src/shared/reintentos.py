"""Reintentos transversales ante errores transitorios [014].

Helper reutilizable por cualquier cliente que hable con un servicio remoto: ejecuta una corutina y,
si falla con un error **transitorio**, la reintenta hasta `max_reintentos` veces con backoff
exponencial. Los errores **no** transitorios (4xx de autorización/validación, fallos de negocio) se
propagan sin reintentar. El `dormir` es inyectable para pruebas deterministas (sin esperas reales).

Ver `specs/014-agente-gateway-resiliente/data-model.md` → `PolíticaDeReintentos` y
`ClasificadorTransitorio`.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import httpx

# Códigos HTTP del Gateway que se consideran transitorios (microcorte / reinicio). Ver spec RF-05.
_ESTADOS_TRANSITORIOS: frozenset[int] = frozenset({502, 503, 504})


def es_transitorio(exc: BaseException) -> bool:
    """¿El error justifica un reintento? (clasificador de `ClasificadorTransitorio`).

    True: fallos de conexión/lectura (`httpx.ConnectError`/`ConnectTimeout`/`ReadTimeout`),
    `httpx.HTTPStatusError` con código ∈ {502, 503, 504}, y caídas de sesión/transporte del SDK MCP
    (sesión cerrada tras un reinicio del Gateway). False: todo lo demás (4xx, fallos de negocio).
    """
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in _ESTADOS_TRANSITORIOS
    # Caída de sesión/transporte MCP (reconexión): el SDK o anyio señalan el stream cerrado. Se
    # detectan por tipo de forma defensiva (los nombres concretos pueden variar entre versiones).
    if isinstance(exc, (ConnectionError, OSError)):
        return True
    nombre = type(exc).__name__
    return nombre in {"StreamableHTTPError", "ClosedResourceError", "BrokenResourceError"}


async def ejecutar_con_reintentos(
    intento: Callable[[], Awaitable],
    *,
    es_transitorio: Callable[[BaseException], bool] = es_transitorio,
    max_reintentos: int = 3,
    backoff_base_seg: float = 0.2,
    backoff_factor: float = 2.0,
    jitter_seg: float = 0.0,
    dormir: Callable[[float], Awaitable] = asyncio.sleep,
):
    """Ejecuta `intento()` reintentando ante errores transitorios.

    `max_reintentos` reintentos **adicionales** al primer intento (0 ⇒ sin reintentos). Agotados los
    reintentos o ante un error no transitorio, **propaga** la última excepción. El `jitter_seg` es
    aditivo y opcional (por defecto 0, para determinismo); `dormir` se inyecta en pruebas.
    """
    if max_reintentos < 0:
        raise ValueError("max_reintentos debe ser >= 0")
    ultimo = max(0, max_reintentos)
    for numero in range(ultimo + 1):
        try:
            return await intento()
        # Se captura ampliamente para reclasificar; si no es transitorio, se re-propaga abajo.
        except Exception as exc:
            if numero >= ultimo or not es_transitorio(exc):
                raise
            espera = backoff_base_seg * (backoff_factor**numero) + jitter_seg
            if espera > 0:
                await dormir(espera)
