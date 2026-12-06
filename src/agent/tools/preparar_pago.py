"""Tool del agente: `preparar_pago` (routing [012]).

La descripción y el schema que ve el LLM provienen de `tools/list` del MCP (fuente única, Principio
II); este módulo NO los copia. Solo declara los identificadores de la capacidad y delega en
`fabrica.construir_tool_mcp`, que excluye `jwt_usuario`/`ctx` del schema e inyecta la identidad desde
el contexto seguro (Principio IV) y transforma la salida a `{estado, mensaje, datos}`.
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from src.agent.clients.definicion import ClienteMcp
from src.agent.tools.fabrica import construir_tool_mcp

NOMBRE_AGENTE = "preparar_pago"
NOMBRE_BASE_MCP = "preparar_pago_tool"
CAPACIDAD = "pagos"


def construir_tool(cliente: ClienteMcp, *, jwt_usuario: str | None) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación."""
    return construir_tool_mcp(
        cliente,
        nombre_base=NOMBRE_BASE_MCP,
        capacidad=CAPACIDAD,
        nombre_agente=NOMBRE_AGENTE,
        jwt_usuario=jwt_usuario,
    )
