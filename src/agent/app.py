"""Ensamblado del agente LangChain + Claude (T019 de 001; ampliado en 003).

Usa `create_agent` (LangChain 1.x): carga el system prompt de persona (tono amable),
registra las tools disponibles —`consultar_cuentas` (001) y `consultar_tarjetas` (003),
cada una cliente de su MCP vía el mismo Gateway— y devuelve un agente invocable. El modelo
Claude se fija por configuración (por defecto claude-opus-4-8).
"""

from __future__ import annotations

from langchain.agents import create_agent
from langchain_anthropic import ChatAnthropic

from src.agent.prompts.system_prompt import SYSTEM_PROMPT
from src.agent.tools.consultar_cuentas import McpCuentasClient
from src.agent.tools.consultar_cuentas import construir_tool as construir_tool_cuentas
from src.agent.tools.consultar_movimientos_cuenta import (
    construir_tool as construir_tool_movimientos_cuenta,
)
from src.agent.tools.consultar_movimientos_tarjeta import (
    construir_tool as construir_tool_movimientos_tarjeta,
)
from src.agent.tools.consultar_tarjetas import McpTarjetasClient
from src.agent.tools.consultar_tarjetas import construir_tool as construir_tool_tarjetas
from src.shared.config import Config, cargar_config


def construir_agente(
    *,
    cliente_cuentas: McpCuentasClient,
    cliente_tarjetas: McpTarjetasClient,
    jwt_usuario: str | None,
    config: Config | None = None,
):
    """Construye el agente. Invocar con `agente.invoke({"messages": [("user", texto)]})`.

    `jwt_usuario` es el contexto de seguridad firmado de la conversación; se liga a cada tool,
    no al LLM. La credencial de Claude se lee del entorno (ANTHROPIC_API_KEY).
    """
    config = config or cargar_config()

    llm = ChatAnthropic(model=config.modelo_claude, timeout=None, stop=None)
    tools = [
        construir_tool_cuentas(cliente_cuentas, jwt_usuario=jwt_usuario),
        construir_tool_tarjetas(cliente_tarjetas, jwt_usuario=jwt_usuario),
        # [004] Las tools de movimientos reutilizan el cliente de su MCP respectivo (D2).
        construir_tool_movimientos_cuenta(cliente_cuentas, jwt_usuario=jwt_usuario),
        construir_tool_movimientos_tarjeta(cliente_tarjetas, jwt_usuario=jwt_usuario),
    ]

    return create_agent(llm, tools, system_prompt=SYSTEM_PROMPT)
