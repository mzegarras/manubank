"""Tool del agente: `presentar_reclamo` (routing [012], [013]).

Segundo paso de la escritura (Principio VIII): registra el reclamo con la referencia de confirmación
tras el "sí" del cliente. Descripción y schema desde `tools/list` del MCP (Principio II).
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from src.agent.clients.definicion import ClienteMcp
from src.agent.tools.fabrica import construir_tool_mcp

NOMBRE_AGENTE = "presentar_reclamo"
NOMBRE_BASE_MCP = "presentar_reclamo_tool"
CAPACIDAD = "reclamos"


def construir_tool(cliente: ClienteMcp, *, jwt_usuario: str | None) -> StructuredTool:
    return construir_tool_mcp(
        cliente,
        nombre_base=NOMBRE_BASE_MCP,
        capacidad=CAPACIDAD,
        nombre_agente=NOMBRE_AGENTE,
        jwt_usuario=jwt_usuario,
    )
