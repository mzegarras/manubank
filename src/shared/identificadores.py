"""Normalización de identificadores de producto (T003, [005]).

Transversal y reutilizable por los MCP (cuentas y tarjetas) y por futuros módulos. Se usa para
comparar el número de producto que el cliente indica contra los números reales del usuario,
tolerando el formateo humano (espacios y guiones) SIN admitir coincidencias parciales.

Regla de seguridad (research.md D4): la comparación se hace sobre el número COMPLETO normalizado;
no se emparejan prefijos ni sufijos ("últimos 4 dígitos"), lo que evitaría abrir una vía de
enumeración por fuzzing (amenaza TP2).
"""

from __future__ import annotations


def normalizar_numero(valor: str | None) -> str:
    """Normaliza un número de cuenta/tarjeta para compararlo: quita espacios y guiones.

    Ejemplos: ``"4111 1111 1111 1234"`` y ``"4111-1111-1111-1234"`` ⇒ ``"4111111111111234"``.
    `None` o cadena vacía ⇒ ``""`` (no coincide con ningún producto real).
    """
    if not valor:
        return ""
    return valor.replace(" ", "").replace("-", "").strip()
