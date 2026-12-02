"""Tool del agente: `consultar_movimientos_cuenta` (routing [012]).

La descripción y el schema que ve el LLM —incluida la guía de `anio`/`mes`/`tipo`/`id_ref`/`desde`—
provienen de `tools/list` del MCP (fuente única, Principio II); este módulo NO los copia (FR-003).
Delega en `fabrica.construir_tool_mcp`: excluye `jwt_usuario`, inyecta la identidad del contexto
(Principio IV) y transforma la salida a `{estado, mensaje, datos}`.

[009] El selector `id_ref` (referencia opaca de una cuenta) lo resuelve el MCP; es un SELECTOR, no
identidad. ⚠️ SEC-004: la salida de movimientos sigue en claro (fuera de alcance).
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from src.agent.clients.definicion import ClienteMcp
from src.agent.tools.fabrica import construir_tool_mcp

NOMBRE_AGENTE = "consultar_movimientos_cuenta"
NOMBRE_BASE_MCP = "consultar_movimientos_cuenta_tool"
CAPACIDAD = "movimientos"


def construir_tool(cliente: ClienteMcp, *, jwt_usuario: str | None) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación."""
    return construir_tool_mcp(
        cliente,
        nombre_base=NOMBRE_BASE_MCP,
        capacidad=CAPACIDAD,
        nombre_agente=NOMBRE_AGENTE,
        jwt_usuario=jwt_usuario,
    )
