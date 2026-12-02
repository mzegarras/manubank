"""Tool del agente: `preparar_reclamo` (routing [012], [013]).

Primer paso de la escritura (Principio VIII): prepara el reclamo y obtiene el detalle a confirmar + la
referencia de confirmación. La descripción y el schema provienen de `tools/list` del MCP (fuente única,
Principio II); este módulo solo declara el routing y delega en `fabrica.construir_tool_mcp`.
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from src.agent.clients.definicion import ClienteMcp
from src.agent.tools.fabrica import construir_tool_mcp

NOMBRE_AGENTE = "preparar_reclamo"
NOMBRE_BASE_MCP = "preparar_reclamo_tool"
CAPACIDAD = "reclamos"


def construir_tool(cliente: ClienteMcp, *, jwt_usuario: str | None) -> StructuredTool:
    return construir_tool_mcp(
        cliente,
        nombre_base=NOMBRE_BASE_MCP,
        capacidad=CAPACIDAD,
        nombre_agente=NOMBRE_AGENTE,
        jwt_usuario=jwt_usuario,
    )
