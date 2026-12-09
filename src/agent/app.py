"""Ensamblado del agente LangChain + Claude (T019 de 001; ampliado en 003).

Usa `create_agent` (LangChain 1.x): carga el system prompt de persona (tono amable),
registra las tools disponibles —`consultar_cuentas` (001) y `consultar_tarjetas` (003),
cada una cliente de su MCP vía el mismo Gateway— y devuelve un agente invocable. El modelo
Claude se fija por configuración (por defecto claude-opus-4-8).
"""

from __future__ import annotations

from langchain.agents import create_agent
from langchain_anthropic import ChatAnthropic

from src.agent.clients.definicion import ClienteMcp
from src.agent.prompts.system_prompt import SYSTEM_PROMPT
from src.agent.tools.confirmar_pago import construir_tool as construir_tool_confirmar_pago
from src.agent.tools.consultar_cuentas import construir_tool as construir_tool_cuentas
from src.agent.tools.consultar_movimientos_cuenta import (
    construir_tool as construir_tool_movimientos_cuenta,
)
from src.agent.tools.consultar_movimientos_tarjeta import (
    construir_tool as construir_tool_movimientos_tarjeta,
)
from src.agent.tools.consultar_reclamos import construir_tool as construir_tool_consultar_reclamos
from src.agent.tools.consultar_tarjetas import construir_tool as construir_tool_tarjetas
from src.agent.tools.preparar_pago import construir_tool as construir_tool_preparar_pago
from src.agent.tools.preparar_reclamo import construir_tool as construir_tool_preparar_reclamo
from src.agent.tools.presentar_reclamo import construir_tool as construir_tool_presentar_reclamo
from src.shared.config import Config, cargar_config
from src.shared.seguridad.contexto import ContextoInvalido, validar_jwt


def _conversacion_id(jwt_usuario: str | None, config: Config) -> str | None:
    """[011] conversacionId para correlación de trazas (cabecera no sensible, nunca el sub).

    Best-effort: si el JWT no es legible, se omite la cabecera (la traza no se correlaciona por
    conversación pero la consulta funciona). No es un control de seguridad — FR-009/FR-019.
    """
    if not jwt_usuario:
        return None
    try:
        return validar_jwt(
            jwt_usuario, secret=config.jwt_secret, algoritmo=config.jwt_algoritmo
        ).conversacion_id
    except ContextoInvalido:
        return None


def _construir_llm(config: Config, jwt_usuario: str | None) -> ChatAnthropic:
    """[011] LLM Gateway: el modelo sale por el gateway, nunca directo a Anthropic.

    Cuando hay `llm_gateway_url`, se apunta `base_url` al gateway, se antepone `anthropic/` al
    modelo (el gateway quita el prefijo) y se presenta el **token de aplicación** del borde como
    credencial — NO la clave del proveedor, que vive solo en el gateway (INV-A1/A2). Se adjunta el
    `conversacionId` como cabecera `x-conversation-id` para la correlación de trazas (INV-A6).
    Sin `llm_gateway_url` se conserva el comportamiento previo (SDK por defecto, clave del entorno).
    """
    if not config.llm_gateway_url:
        return ChatAnthropic(model=config.modelo_claude, timeout=None, stop=None)

    conv_id = _conversacion_id(jwt_usuario, config)
    default_headers = {"x-conversation-id": conv_id} if conv_id else None
    return ChatAnthropic(
        model=f"anthropic/{config.modelo_claude}",
        base_url=config.llm_gateway_url,
        api_key=config.gateway_app_token,
        default_headers=default_headers,
        timeout=None,
        stop=None,
    )


def construir_agente(
    *,
    cliente_cuentas: ClienteMcp,
    cliente_tarjetas: ClienteMcp,
    cliente_reclamos: ClienteMcp | None = None,
    jwt_usuario: str | None,
    config: Config | None = None,
):
    """Construye el agente. Invocar con `agente.invoke({"messages": [("user", texto)]})`.

    `jwt_usuario` es el contexto de seguridad firmado de la conversación; se liga a cada tool,
    no al LLM. [011] El tráfico del modelo sale por el gateway (LLM Gateway); el agente ya no
    custodia la credencial del proveedor (vive en el gateway).

    [012] La descripción y el schema de cada tool se obtienen de `tools/list` del MCP al construir
    (vía el cliente). Si el Gateway no responde, `construir_tool_*` propaga la excepción y la
    construcción **falla rápido** (INV-A7): no se expone ninguna capacidad sin descripción.
    """
    config = config or cargar_config()

    llm = _construir_llm(config, jwt_usuario)
    tools = [
        construir_tool_cuentas(cliente_cuentas, jwt_usuario=jwt_usuario),
        construir_tool_tarjetas(cliente_tarjetas, jwt_usuario=jwt_usuario),
        # [004] Las tools de movimientos reutilizan el cliente de su MCP respectivo (D2).
        construir_tool_movimientos_cuenta(cliente_cuentas, jwt_usuario=jwt_usuario),
        construir_tool_movimientos_tarjeta(cliente_tarjetas, jwt_usuario=jwt_usuario),
        # [019] Pago/transferencia (operación con efecto): preparar + confirmar, servidas por el MCP de
        # cuentas. [030] `confirmar_pago` conduce la autorización fuerte por enlace en el cliente (URL fuera
        # del LLM); por eso recibe `config` (allowlist + cadencia del polling).
        construir_tool_preparar_pago(cliente_cuentas, jwt_usuario=jwt_usuario),
        construir_tool_confirmar_pago(cliente_cuentas, jwt_usuario=jwt_usuario, config=config),
    ]

    # [013] Reclamos: tres tools (preparar/presentar/consultar) servidas por el MCP de reclamos. Con
    # el cliente genérico del gateway ([012]) es el mismo que el resto; en pruebas se inyecta un doble
    # dedicado. Si no se provee, el agente no expone la capacidad (compatibilidad con llamadas previas).
    if cliente_reclamos is not None:
        tools += [
            construir_tool_preparar_reclamo(cliente_reclamos, jwt_usuario=jwt_usuario),
            construir_tool_presentar_reclamo(cliente_reclamos, jwt_usuario=jwt_usuario),
            construir_tool_consultar_reclamos(cliente_reclamos, jwt_usuario=jwt_usuario),
        ]

    return create_agent(llm, tools, system_prompt=SYSTEM_PROMPT)
