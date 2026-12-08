"""Normalización de identificadores de producto (T003, [005]).

Transversal y reutilizable por los MCP (cuentas y tarjetas) y por futuros módulos. Se usa para
comparar el número de producto que el cliente indica contra los números reales del usuario,
tolerando el formateo humano (espacios y guiones) SIN admitir coincidencias parciales.

Regla de seguridad (research.md D4): la comparación se hace sobre el número COMPLETO normalizado;
no se emparejan prefijos ni sufijos ("últimos 4 dígitos"), lo que evitaría abrir una vía de
enumeración por fuzzing (amenaza TP2).
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from decimal import Decimal


def normalizar_numero(valor: str | None) -> str:
    """Normaliza un número de cuenta/tarjeta para compararlo: quita espacios y guiones.

    Ejemplos: ``"4111 1111 1111 1234"`` y ``"4111-1111-1111-1234"`` ⇒ ``"4111111111111234"``.
    `None` o cadena vacía ⇒ ``""`` (no coincide con ningún producto real).
    """
    if not valor:
        return ""
    return valor.replace(" ", "").replace("-", "").strip()


def derivar_id_movimiento(
    *, numero: str, fecha_hora: datetime, importe: Decimal, glosa: str
) -> str:
    """Deriva un identificador de movimiento **no sensible**, estable por contenido [013].

    Los movimientos del core no traen un id propio; se deriva aquí de forma determinista (hash
    unidireccional) a partir de su composición. El resultado NO revela el número de producto ni la
    glosa (va por SHA-256), por lo que es un identificador opaco **no sensible** apto para viajar en
    claro como selector de un reclamo (ver specs/013-gestion-reclamos/data-model.md `Movimiento.id_movimiento`).
    """
    base = f"{normalizar_numero(numero)}|{fecha_hora.isoformat()}|{importe}|{glosa}"
    return "mov_" + hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]
