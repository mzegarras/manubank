"""Ensamblado del agente LangChain + Claude (T019).

Usa `create_agent` (LangChain 1.x): carga el system prompt de persona (tono amable),
registra la única tool `consultar_cuentas` (cliente del MCP vía Gateway) y devuelve un
agente invocable. El modelo Claude se fija por configuración (por defecto claude-opus-4-8).
"""

from __future__ import annotations

from langchain.agents import create_agent
from langchain_anthropic import ChatAnthropic

from src.agent.prompts.system_prompt import SYSTEM_PROMPT
from src.agent.tools.consultar_cuentas import McpCuentasClient, construir_tool
from src.shared.config import Config, cargar_config


def construir_agente(
    *,
    cliente_mcp: McpCuentasClient,
    jwt_usuario: str | None,
    config: Config | None = None,
):
    """Construye el agente. Invocar con `agente.invoke({"messages": [("user", texto)]})`.

    `jwt_usuario` es el contexto de seguridad firmado de la conversación; se liga a la
    tool, no al LLM. La credencial de Claude se lee del entorno (ANTHROPIC_API_KEY).
    """
    config = config or cargar_config()

    llm = ChatAnthropic(model=config.modelo_claude, timeout=None, stop=None)
    tools = [construir_tool(cliente_mcp, jwt_usuario=jwt_usuario)]

    return create_agent(llm, tools, system_prompt=SYSTEM_PROMPT)
