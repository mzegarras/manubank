"""Tool del agente: `consultar_tarjetas` (routing [012]).

La descripción y el schema que ve el LLM provienen de `tools/list` del MCP (fuente única, Principio
II); este módulo NO los copia (FR-003). Solo declara los identificadores de la capacidad y delega en
`fabrica.construir_tool_mcp` (excluye `jwt_usuario`, inyecta identidad del contexto, transforma a
`{estado, mensaje, datos}` con los flags tri-estado ya normalizados — Principio VII).

✅ SEC-003 cerrada ([008]): la salida NO incluye el PAN en claro; lleva `id_ref` + `masked`.
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from src.agent.clients.definicion import ClienteMcp
from src.agent.tools.fabrica import construir_tool_mcp

NOMBRE_AGENTE = "consultar_tarjetas"
NOMBRE_BASE_MCP = "consultar_tarjetas_tool"
CAPACIDAD = "tarjetas"


def construir_tool(cliente: ClienteMcp, *, jwt_usuario: str | None) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación."""
    return construir_tool_mcp(
        cliente,
        nombre_base=NOMBRE_BASE_MCP,
        capacidad=CAPACIDAD,
        nombre_agente=NOMBRE_AGENTE,
        jwt_usuario=jwt_usuario,
    )
