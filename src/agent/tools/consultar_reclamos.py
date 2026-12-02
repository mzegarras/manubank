"""Tool del agente: `consultar_reclamos` (routing [012], [013]).

Lectura del estado de los reclamos del cliente. Descripción y schema desde `tools/list` del MCP
(fuente única, Principio II); este módulo solo declara el routing.
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from src.agent.clients.definicion import ClienteMcp
from src.agent.tools.fabrica import construir_tool_mcp

NOMBRE_AGENTE = "consultar_reclamos"
NOMBRE_BASE_MCP = "consultar_reclamos_tool"
CAPACIDAD = "reclamos"


def construir_tool(cliente: ClienteMcp, *, jwt_usuario: str | None) -> StructuredTool:
    return construir_tool_mcp(
        cliente,
        nombre_base=NOMBRE_BASE_MCP,
        capacidad=CAPACIDAD,
        nombre_agente=NOMBRE_AGENTE,
        jwt_usuario=jwt_usuario,
    )
