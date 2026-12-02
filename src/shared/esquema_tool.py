"""Helpers transversales para derivar el contrato de una tool del agente desde el MCP [012].

La descripción y el schema de entrada de cada tool del agente provienen de `tools/list` del MCP
(docstring + firma del `@mcp.tool()`), no de un texto cableado en el agente (Principio II, fuente
única). Este módulo contiene la normalización de ese material antes de exponerlo al LLM:

- `descripcion_desde_docstring`: el docstring llega con la indentación del código fuente; se limpia.
- `excluir_identidad`: el schema del MCP declara `jwt_usuario` (la identidad), que NUNCA debe ver el
  LLM (Principio IV); se elimina del schema visible. El wrapper lo inyecta desde el contexto seguro.
"""

from __future__ import annotations

import copy
import textwrap
from typing import Any

# Nombre convenido fijo del parámetro de identidad del usuario (clarificación [012] Q2). Toda tool
# del MCP que requiera identidad usa este nombre; el agente lo excluye del schema visible por el LLM.
NOMBRE_IDENTIDAD = "jwt_usuario"


def descripcion_desde_docstring(texto: str | None) -> str:
    """Normaliza el docstring de un `@mcp.tool()` para exponerlo como descripción al LLM.

    Aplica `dedent` (quita la indentación común de bloque) y `strip`. Devuelve "" si no hay texto.
    """
    if not texto:
        return ""
    return textwrap.dedent(texto).strip()


def excluir_identidad(
    input_schema: dict[str, Any], *, nombre: str = NOMBRE_IDENTIDAD
) -> dict[str, Any]:
    """Devuelve una copia del JSON Schema sin el parámetro de identidad (Principio IV).

    Elimina `properties[nombre]` y `nombre` de `required`. No muta el original. Si el parámetro no
    está, devuelve una copia equivalente (idempotente).
    """
    schema = copy.deepcopy(input_schema)
    propiedades = schema.get("properties")
    if isinstance(propiedades, dict):
        propiedades.pop(nombre, None)
    requeridos = schema.get("required")
    if isinstance(requeridos, list) and nombre in requeridos:
        schema["required"] = [r for r in requeridos if r != nombre]
    return schema
