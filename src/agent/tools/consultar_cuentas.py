"""Tool del agente: `consultar_cuentas` (routing [012]).

La descripción y el schema que ve el LLM provienen de `tools/list` del MCP (fuente única, Principio
II); este módulo NO los copia (FR-003). Solo declara los identificadores de la capacidad (routing) y
delega en `fabrica.construir_tool_mcp`, que excluye `jwt_usuario` del schema e inyecta la identidad
desde el contexto seguro (Principio IV) y transforma la salida a `{estado, mensaje, datos}`.

✅ SEC-001 cerrada ([008]): la salida NO incluye el número de cuenta en claro; lleva `id_ref` + `masked`.
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from src.agent.clients.definicion import ClienteMcp
from src.agent.tools.fabrica import construir_tool_mcp

NOMBRE_AGENTE = "consultar_cuentas"
NOMBRE_BASE_MCP = "consultar_cuentas_tool"
CAPACIDAD = "cuentas"


def construir_tool(cliente: ClienteMcp, *, jwt_usuario: str | None) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación."""
    return construir_tool_mcp(
        cliente,
        nombre_base=NOMBRE_BASE_MCP,
        capacidad=CAPACIDAD,
        nombre_agente=NOMBRE_AGENTE,
        jwt_usuario=jwt_usuario,
    )
