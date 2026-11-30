"""Entrypoint CLI del agente (demo).

Construye el agente (LangChain + Claude), lo conecta a los MCP vía la URL del Gateway, y
responde. La identidad (JWT de usuario) se toma del entorno como contexto de seguridad de la
conversación — en un entorno real la emite el login del banco.

Uso:
    python -m src.agent.main "¿me muestras mis cuentas?"   # un solo mensaje y termina
    python -m src.agent.main -i                            # chat interactivo (REPL)
    MANUBANK_DEMO_JWT=<jwt> python -m src.agent.main -i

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

# Banderas que activan el modo interactivo (REPL) en vez de responder un solo mensaje.
_FLAGS_INTERACTIVO = {"-i", "--interactivo", "repl"}
# Palabras para salir del REPL.
_SALIR = {"salir", "exit", "quit", ":q"}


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


def _construir_agente_demo():
    """Arma el agente de demo conectado a los MCP a través del gateway."""
    config = cargar_config()

    # El endpoint del gateway (agentgateway). El agente nunca apunta al MCP directamente.
    url_mcp = os.getenv("MANUBANK_MCP_GATEWAY_URL", config.mcp_gateway_url).rstrip("/")
    if not url_mcp.endswith("/mcp"):
        url_mcp = f"{url_mcp}/mcp"

    # Credencial de aplicación agente→gateway (frontera de confianza, FR-011). Ambos clientes
    # apuntan a la MISMA URL del gateway (multi-target); el agente no conoce la dirección interna
    # de ningún MCP.
    cliente_cuentas = McpCuentasHttp(url_mcp, app_token=config.gateway_app_token)
    cliente_tarjetas = McpTarjetasHttp(url_mcp, app_token=config.gateway_app_token)
    return construir_agente(
        cliente_cuentas=cliente_cuentas,
        cliente_tarjetas=cliente_tarjetas,
        jwt_usuario=_jwt_demo(),
        config=config,
    )


def _contenido(mensaje) -> str:
    return getattr(mensaje, "content", mensaje)


def _responder_una_vez(agente, mensaje: str) -> None:
    """Modo clásico: un mensaje, una respuesta, y termina."""
    resultado = agente.invoke({"messages": [("user", mensaje)]})
    # create_agent devuelve un estado con 'messages'; el último es la respuesta del agente.
    print(_contenido(resultado["messages"][-1]))


def _repl(agente) -> None:
    """Chat interactivo: lee mensajes de stdin y responde, manteniendo el contexto.

    Termina con una palabra de salida (salir/exit/quit), Ctrl-D o Ctrl-C.
    """
    print(
        "ManuBank — chat interactivo. Escribe tu consulta y pulsa Enter.\n"
        "Para salir: 'salir' (o Ctrl-D)."
    )
    historial: list = []  # acumula mensajes (usuario + agente + tools) para dar contexto
    while True:
        try:
            texto = input("\ntú> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n¡Hasta luego!")
            return
        if not texto:
            continue
        if texto.lower() in _SALIR:
            print("¡Hasta luego!")
            return
        historial.append(("user", texto))
        resultado = agente.invoke({"messages": historial})
        # Conserva el estado completo (incluye respuestas y llamadas a tools) para el siguiente turno.
        historial = resultado["messages"]
        print(f"\nManuBank> {_contenido(historial[-1])}")


def main() -> None:
    argv = sys.argv[1:]
    agente = _construir_agente_demo()

    if argv and argv[0] in _FLAGS_INTERACTIVO:
        _repl(agente)
    else:
        mensaje = " ".join(argv) or "Hola, ¿me muestras mis cuentas?"
        _responder_una_vez(agente, mensaje)


if __name__ == "__main__":
    main()
