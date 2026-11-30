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

import logging
import os
import sys

import jwt

from src.agent.app import construir_agente
from src.agent.clients.mcp_cuentas_http import McpCuentasHttp
from src.agent.clients.mcp_tarjetas_http import McpTarjetasHttp
from src.agent.observabilidad import init_observabilidad, span_turno
from src.shared.config import cargar_config
from src.shared.seguridad.contexto import ContextoInvalido, validar_jwt

# Banderas que activan el modo interactivo (REPL) en vez de responder un solo mensaje.
_FLAGS_INTERACTIVO = {"-i", "--interactivo", "repl"}
# Palabras para salir del REPL.
_SALIR = {"salir", "exit", "quit", ":q"}


class _SilenciarRuidoCierreMcp(logging.Filter):
    """Oculta el ruido de *teardown* del cliente streamable-http de MCP (agentgateway).

    Como el agente abre y cierra una sesión MCP por cada llamada a tool, al cerrarla el SDK:
    (1) envía un DELETE que el gateway responde con 202 ("Session termination failed: 202"), y
    (2) puede recibir un evento SSE con el stream ya cerrado, que el SDK loguea —de forma engañosa—
    como "Error parsing SSE message" (en realidad es un `ClosedResourceError` de cierre, el propio
    SDK lo documenta). Ninguno es un fallo real: el resultado ya se leyó y los fallos de transporte
    se mapean a `error_origen` en los clientes del MCP. Solo se descartan esos dos mensajes; el resto
    del logger sigue visible.
    """

    _RUIDO = ("Session termination failed", "Error parsing SSE message")

    def filter(self, record: logging.LogRecord) -> bool:
        return not any(s in record.getMessage() for s in self._RUIDO)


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


def _conversacion_id_demo(jwt_usuario: str, config) -> str | None:
    """[011] conversacionId para correlación de trazas (cabecera no sensible; nunca el sub)."""
    try:
        return validar_jwt(
            jwt_usuario, secret=config.jwt_secret, algoritmo=config.jwt_algoritmo
        ).conversacion_id
    except ContextoInvalido:
        return None


def _construir_agente_demo():
    """Arma el agente de demo conectado a los MCP a través del gateway."""
    config = cargar_config()
    # [011] Activa la propagación de contexto de traza (no-op si MANUBANK_TRACING_ENABLED=false).
    init_observabilidad(config)

    # El endpoint del gateway (agentgateway). El agente nunca apunta al MCP directamente.
    url_mcp = os.getenv("MANUBANK_MCP_GATEWAY_URL", config.mcp_gateway_url).rstrip("/")
    if not url_mcp.endswith("/mcp"):
        url_mcp = f"{url_mcp}/mcp"

    jwt_usuario = _jwt_demo()
    # [011] conversacionId para la cabecera x-conversation-id de correlación de trazas (INV-A6).
    conv_id = _conversacion_id_demo(jwt_usuario, config)

    # Credencial de aplicación agente→gateway (frontera de confianza, FR-011). Ambos clientes
    # apuntan a la MISMA URL del gateway (multi-target); el agente no conoce la dirección interna
    # de ningún MCP.
    cliente_cuentas = McpCuentasHttp(
        url_mcp, app_token=config.gateway_app_token, conversacion_id=conv_id
    )
    cliente_tarjetas = McpTarjetasHttp(
        url_mcp, app_token=config.gateway_app_token, conversacion_id=conv_id
    )
    return construir_agente(
        cliente_cuentas=cliente_cuentas,
        cliente_tarjetas=cliente_tarjetas,
        jwt_usuario=jwt_usuario,
        config=config,
    )


def _contenido(mensaje) -> str:
    return getattr(mensaje, "content", mensaje)


def _responder_una_vez(agente, mensaje: str) -> None:
    """Modo clásico: un mensaje, una respuesta, y termina."""
    # [011] Un turno = una traza (span raíz "turno"); no-op si el tracing está desactivado.
    with span_turno():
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
        # [011] Cada turno del REPL es una traza independiente (span raíz "turno").
        with span_turno():
            resultado = agente.invoke({"messages": historial})
        # Conserva el estado completo (incluye respuestas y llamadas a tools) para el siguiente turno.
        historial = resultado["messages"]
        print(f"\nManuBank> {_contenido(historial[-1])}")


def main() -> None:
    # Silencia el ruido de cierre del cliente MCP (202 / SSE a mitad de teardown); ver el filtro.
    logging.getLogger("mcp.client.streamable_http").addFilter(_SilenciarRuidoCierreMcp())

    argv = sys.argv[1:]
    agente = _construir_agente_demo()

    if argv and argv[0] in _FLAGS_INTERACTIVO:
        _repl(agente)
    else:
        mensaje = " ".join(argv) or "Hola, ¿me muestras mis cuentas?"
        _responder_una_vez(agente, mensaje)


if __name__ == "__main__":
    main()
