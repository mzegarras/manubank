"""Enmascarado determinista del valor sensible (`[008]`, FR-003/FR-004).

El `mostrar` revela a lo sumo los últimos 4 dígitos del valor normalizado y oculta el resto. Se
calcula al emitir y NO se persiste (`data-model.md` §6, research.md D4). Determinista (Principio VII):
se resuelve aquí, no en el modelo ni en el LLM.
"""

from __future__ import annotations

from src.shared.identificadores import normalizar_numero

# Prefijo de máscara por tipo (uso común en banca). Cuenta y genérico: "*** "; tarjeta: "**** ".
_PREFIJO_MASCARA = {
    "cuenta": "*** ",
    "tarjeta": "**** ",
}
_PREFIJO_POR_DEFECTO = "*** "


def enmascarar(tipo: str, valor: str) -> str:
    """Devuelve la representación enmascarada: prefijo + últimos ≤4 caracteres del valor normalizado.

    Si el valor tiene menos de 4 caracteres útiles, revela los que haya (o ninguno).
    """
    normalizado = normalizar_numero(valor)
    ultimos = normalizado[-4:] if normalizado else ""
    prefijo = _PREFIJO_MASCARA.get(tipo, _PREFIJO_POR_DEFECTO)
    return f"{prefijo}{ultimos}"
