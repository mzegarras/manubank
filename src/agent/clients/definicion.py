"""Contrato del cliente MCP por-target visto por el agente [012].

Define la estructura de transferencia `DefinicionTool` (una entrada de `tools/list`) y el protocolo
`ClienteMcp` que todo cliente por-target cumple: obtener las definiciones de las tools publicadas y
invocar una por su nombre base. El agente consume SIEMPRE a través de este protocolo (vía el Gateway),
nunca toca el MCP ni el core directamente (Principio X / INV-A8).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class DefinicionTool:
    """Una tool publicada por el MCP en `tools/list`.

    `name`: nombre publicado por el Gateway (puede llevar prefijo de target).
    `description`: docstring del `@mcp.tool()` (literal, con indentación; se normaliza antes de usarse).
    `input_schema`: JSON Schema de la firma; incluye `jwt_usuario` en `properties` y en `required`.
    """

    name: str
    description: str
    input_schema: dict[str, Any]


class ClienteMcp(Protocol):
    """Cliente de un MCP a través del Gateway (una capacidad = una operación por nombre base)."""

    def listar_tools(self) -> list[DefinicionTool]:
        """Definiciones de las tools publicadas (idealmente memoizado por instancia)."""
        ...

    def invocar(self, nombre_base: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Invoca la tool cuyo nombre publicado termina en `nombre_base`; devuelve el dict interno."""
        ...
