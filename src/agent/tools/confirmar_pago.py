"""Tool del agente: `confirmar_pago` (routing [012]).

[029] Retirado el step-up (Device Grant): ya no hay interacción de enlace ni *polling* en el cliente,
así que este wrapper vuelve a ser **routing puro** como el resto (preparar_pago, consultar_*). La
descripción y el schema que ve el LLM provienen de `tools/list` del MCP (fuente única, Principio II);
este módulo NO los copia. `fabrica.construir_tool_mcp` excluye `jwt_usuario`/`ctx` del schema, inyecta la
identidad desde el contexto seguro (Principio IV) y transforma la salida a `{estado, mensaje, datos}`.
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from src.agent.clients.definicion import ClienteMcp
from src.agent.tools.fabrica import construir_tool_mcp

NOMBRE_AGENTE = "confirmar_pago"
NOMBRE_BASE_MCP = "confirmar_pago_tool"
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
