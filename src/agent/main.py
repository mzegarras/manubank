"""Entrypoint CLI del agente (demo).

Construye el agente (LangChain + Claude), lo conecta al MCP de Cuentas vía la URL del
Gateway, y responde a un mensaje. La identidad (JWT de usuario) se toma del entorno como
contexto de seguridad de la conversación — en un entorno real la emite el login del banco.

Uso:
    python -m src.agent.main "¿me muestras mis cuentas?"
    MANUBANK_DEMO_JWT=<jwt> python -m src.agent.main "hola"

Variables relevantes: ANTHROPIC_API_KEY (Claude), MANUBANK_MCP_GATEWAY_URL (MCP),
MANUBANK_DEMO_JWT (JWT de usuario de prueba).
"""

from __future__ import annotations

import os
import sys

import jwt

from src.agent.app import construir_agente
from src.agent.clients.mcp_cuentas_http import McpCuentasHttp
from src.agent.clients.mcp_tarjetas_http import McpTarjetasHttp
from src.shared.config import cargar_config


def _jwt_demo() -> str:
    """JWT de prueba (cliente cli-001) si no se provee uno por entorno. Solo para demo."""
    provisto = os.getenv("MANUBANK_DEMO_JWT")
    if provisto:
        return provisto
    return jwt.encode(
        {"sub": "cli-001", "azp": "app-agente-demo", "conversacionId": "conv-demo-1"},
        "clave-de-prueba",
        algorithm="HS256",
    )


def main() -> None:
    config = cargar_config()
    mensaje = " ".join(sys.argv[1:]) or "Hola, ¿me muestras mis cuentas?"

    # El endpoint del gateway (agentgateway). El agente nunca apunta al MCP directamente.
    url_mcp = os.getenv("MANUBANK_MCP_GATEWAY_URL", config.mcp_gateway_url).rstrip("/")
    if not url_mcp.endswith("/mcp"):
        url_mcp = f"{url_mcp}/mcp"

    # Credencial de aplicación agente→gateway (frontera de confianza, FR-011). Ambos clientes
    # apuntan a la MISMA URL del gateway (multi-target); el agente no conoce la dirección interna
    # de ningún MCP.
    cliente_cuentas = McpCuentasHttp(url_mcp, app_token=config.gateway_app_token)
    cliente_tarjetas = McpTarjetasHttp(url_mcp, app_token=config.gateway_app_token)
    agente = construir_agente(
        cliente_cuentas=cliente_cuentas,
        cliente_tarjetas=cliente_tarjetas,
        jwt_usuario=_jwt_demo(),
        config=config,
    )

    resultado = agente.invoke({"messages": [("user", mensaje)]})
    # create_agent devuelve un estado con 'messages'; el último es la respuesta del agente.
    ultimo = resultado["messages"][-1]
    print(getattr(ultimo, "content", ultimo))


if __name__ == "__main__":
    main()
