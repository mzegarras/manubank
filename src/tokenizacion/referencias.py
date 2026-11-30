"""Generación de `id_ref` opaco y mapa de scopes por tipo (`[008]`, research.md D3/D5).

- `id_ref = f"{prefijo_tipo}_{secrets.token_urlsafe(16)}"` (≈22 chars base64url): opaco, aleatorio
  (CSPRNG, ≥128 bits), NO derivable del valor (FR-002). `data-model.md` `ItemEmitido.id_ref`.
- Autorización por scope de tipo sobre endpoint genérico (Principio X, mínimo privilegio): el token
  de aplicación del MCP llamador solo puede emitir/resolver los tipos que su scope habilita.
"""

from __future__ import annotations

import secrets

# Prefijo legible por tipo de recurso (ayuda a depurar y a enrutar scopes; no filtra PII).
PREFIJOS: dict[str, str] = {
    "cuenta": "acct",
    "tarjeta": "card",
    "cliente": "cust",
}
_PREFIJO_POR_DEFECTO = "ref"


def prefijo_de(tipo: str) -> str:
    """Prefijo del `id_ref` para un tipo de recurso."""
    return PREFIJOS.get(tipo, _PREFIJO_POR_DEFECTO)


def generar_id_ref(tipo: str) -> str:
    """Genera un `id_ref` opaco con prefijo de tipo y parte aleatoria CSPRNG (≥128 bits)."""
    return f"{prefijo_de(tipo)}_{secrets.token_urlsafe(16)}"


def scope_de(tipo: str, accion: str) -> str:
    """Scope requerido para una acción (`emitir`|`resolver`) sobre un tipo: `tokens:{tipo}:{accion}`."""
    return f"tokens:{tipo}:{accion}"


def tiene_scope(scopes: set[str] | None, tipo: str, accion: str) -> bool:
    """`True` si el conjunto de scopes del llamador habilita la acción sobre el tipo (D5 / INV-T11)."""
    if scopes is None:
        return False
    return scope_de(tipo, accion) in scopes
