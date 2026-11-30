"""Paginación determinista de listados (Principio VII, [007]).

Transversal y reutilizable por cualquier handler que deba devolver una página de resultados
en vez de la lista completa. El recorte y el tamaño son **deterministas en código**, nunca a
criterio del modelo (FR-003 de 007): el modelo no decide qué elementos se omiten.

La unidad de la consulta de movimientos es el mes; cuando un periodo tiene muchos movimientos,
el handler ordena por recencia y devuelve la primera página (los más recientes) señalando si
`hay_mas`; la continuación ("ver el resto") se pide con un desplazamiento `desde`.
"""

from __future__ import annotations

from typing import TypeVar

# Tamaño fijo de página para movimientos (los 10 más recientes). Valor de usabilidad, no de
# seguridad; un único punto de verdad reutilizado por ambos MCP (cuentas y tarjetas).
TAMANO_PAGINA = 10

T = TypeVar("T")


def paginar(
    items: list[T], desde: int = 0, tamano: int = TAMANO_PAGINA
) -> tuple[list[T], int, bool]:
    """Recorta `items` a la página `[desde, desde+tamano)` de forma determinista.

    El llamador garantiza que `items` ya viene **ordenado** (p. ej. por recencia desc). Devuelve
    `(pagina, total, hay_mas)`:

    - `desde < 0` se trata como `0` (clamp, D5): una entrada fuera de rango degrada con gracia.
    - `total` es `len(items)` (nº total antes de paginar).
    - `pagina` es `items[desde:desde+tamano]` (puede ser vacía si `desde >= total`).
    - `hay_mas` es `True` si quedan elementos por mostrar tras esta página.

    Función pura: mismas entradas ⇒ mismas salidas (idempotente).
    """
    desde = max(0, desde)
    total = len(items)
    pagina = items[desde : desde + tamano]
    hay_mas = desde + len(pagina) < total
    return pagina, total, hay_mas
