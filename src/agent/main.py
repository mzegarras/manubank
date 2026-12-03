"""Entrypoint CLI del agente (demo).

Construye el agente (LangChain + Claude), lo conecta a los MCP vía la URL del Gateway, y
responde. [017] La identidad (JWT de usuario) la **emite el authorization server** (Keycloak) y se
entrega al agente FUERA DE BANDA por entorno (`MANUBANK_DEMO_JWT`); el agente no autofirma tokens ni
pasa el JWT por el modelo (Principio IV). Mina el token con `scripts/token_usuario.py`.

Uso:
    export MANUBANK_DEMO_JWT="$(python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
    python -m src.agent.main "¿me muestras mis cuentas?"   # un solo mensaje y termina
    python -m src.agent.main -i                            # chat interactivo (REPL)

Variables relevantes: MANUBANK_MCP_GATEWAY_URL (MCP), MANUBANK_LLM_GATEWAY_URL (modelo),
MANUBANK_DEMO_JWT (JWT de usuario emitido por Keycloak, provisto fuera de banda).
"""

from __future__ import annotations

import logging
import os
import sys

from src.agent.aplicacion import obtener_app
from src.agent.app import construir_agente
from src.agent.clients.gateway_bridge import GatewayMcpBridge
from src.agent.contexto_identidad import fijar as fijar_identidad
from src.agent.contexto_identidad import reset as reset_identidad
from src.agent.observabilidad import init_observabilidad, span_turno
from src.shared.config import cargar_config
from src.shared.seguridad.contexto import ContextoInvalido, validar_jwt

# Banderas que activan el modo interactivo (REPL) en vez de responder un solo mensaje.
_FLAGS_INTERACTIVO = {"-i", "--interactivo", "repl"}
# Palabras para salir del REPL.
_SALIR = {"salir", "exit", "quit", ":q"}


class _SilenciarRuidoCierreMcp(logging.Filter):
    """Oculta el ruido de *teardown* del cliente streamable-http de MCP (agentgateway).

    [014] Con la sesión persistente, el cierre ocurre **una vez** al terminar el proceso (no por
    tool-call). Al cerrarla el SDK: (1) envía un DELETE que el gateway responde con 202 ("Session
    termination failed: 202"), y (2) puede recibir un evento SSE con el stream ya cerrado, que el SDK
    loguea —de forma engañosa— como "Error parsing SSE message" (en realidad un `ClosedResourceError`
    de cierre, el propio SDK lo documenta). Ninguno es un fallo real: el resultado ya se leyó y los
    fallos de transporte se mapean a `error_origen`. Solo se descartan esos dos mensajes."""

    _RUIDO = ("Session termination failed", "Error parsing SSE message")

    def filter(self, record: logging.LogRecord) -> bool:
        return not any(s in record.getMessage() for s in self._RUIDO)


def _jwt_usuario() -> str:
    """JWT de usuario **emitido por el authorization server** (Keycloak), provisto FUERA DE BANDA.

    [017] El usuario/borde lo mina con `scripts/token_usuario.py` (direct-grant) y lo entrega al
    agente por entorno (`MANUBANK_DEMO_JWT`); nunca pasa por el modelo (Principio IV). El agente NO
    fabrica ni autofirma tokens ni maneja credenciales del usuario: si no se provee, aborta.
    """
    provisto = os.getenv("MANUBANK_DEMO_JWT")
    if not provisto:
        raise SystemExit(
            "Falta MANUBANK_DEMO_JWT: mina el JWT de usuario con el authorization server, p. ej.\n"
            '  export MANUBANK_DEMO_JWT="$(python scripts/token_usuario.py --sub cli-001 '
            '--conv conv-demo-1)"'
        )
    return provisto


def _conversacion_id_demo(jwt_usuario: str, config) -> str | None:
    """[011] conversacionId para correlación de trazas (cabecera no sensible; nunca el sub)."""
    try:
        return validar_jwt(
            jwt_usuario, secret=config.jwt_secret, algoritmo=config.jwt_algoritmo
        ).conversacion_id
    except ContextoInvalido:
        return None


def _construir_agente_demo():
    """Arma el agente de demo conectado a los MCP a través del gateway.

    [014] Devuelve `(agente, cliente, jwt_usuario)`: el `cliente` es el **bridge singleton** (sesión
    persistente) que hay que cerrar al terminar el proceso; `jwt_usuario` se fija en el `ContextVar`
    por cada turno.
    """
    config = cargar_config()
    # [011] Activa la propagación de contexto de traza (no-op si MANUBANK_TRACING_ENABLED=false).
    init_observabilidad(config)

    # El endpoint del gateway (agentgateway). El agente nunca apunta al MCP directamente.
    url_mcp = os.getenv("MANUBANK_MCP_GATEWAY_URL", config.mcp_gateway_url).rstrip("/")
    if not url_mcp.endswith("/mcp"):
        url_mcp = f"{url_mcp}/mcp"

    jwt_usuario = _jwt_usuario()
    # [011] conversacionId para la cabecera x-conversation-id de correlación de trazas (INV-A6).
    conv_id = _conversacion_id_demo(jwt_usuario, config)

    # [014] Un ÚNICO bridge (sesión persistente, estilo MultiServerMCPClient nativo sobre mcp 2.x)
    # sirve todas las capacidades multiplexadas tras la misma URL del gateway. Se construye una vez y
    # se reutiliza (RF-01). Credencial de aplicación agente→gateway en Authorization (frontera, X);
    # reintentos+reconexión ante microcortes (RF-05) con la política de la config.
    cliente = GatewayMcpBridge(
        url_mcp,
        app_token=config.gateway_app_token,
        conversacion_id=conv_id,
        # [018] Subject token del canje OBO: el gateway lo exige en `x-user-authorization` para TODA
        # petición de la ruta MCP, incluido el handshake de descubrimiento. En el demo CLI/REPL hay
        # un único usuario por proceso (MANUBANK_DEMO_JWT), así que va como cabecera estática del pool.
        jwt_usuario=jwt_usuario,
        max_reintentos=config.mcp_max_reintentos,
        backoff_base_seg=config.mcp_backoff_base_seg,
        # [014] Pool HTTP a nivel de proceso (sockets calientes reutilizados entre peticiones).
        max_connections=config.mcp_max_connections,
        max_keepalive=config.mcp_max_keepalive,
    )
    agente = construir_agente(
        cliente_cuentas=cliente,
        cliente_tarjetas=cliente,
        cliente_reclamos=cliente,  # [013] el bridge sirve también el MCP de reclamos
        jwt_usuario=jwt_usuario,
        config=config,
    )
    return agente, cliente, jwt_usuario


def _contenido(mensaje) -> str:
    return getattr(mensaje, "content", mensaje)


def _responder_una_vez(agente, mensaje: str, jwt_usuario: str) -> None:
    """Modo clásico: un mensaje, una respuesta, y termina."""
    # [014] Fija la identidad de la petición en el ContextVar (el wrapper la inyecta como argumento).
    token = fijar_identidad(jwt_usuario)
    try:
        # [011] Un turno = una traza (span raíz "turno"); no-op si el tracing está desactivado.
        with span_turno():
            resultado = agente.invoke({"messages": [("user", mensaje)]})
    finally:
        reset_identidad(token)
    # create_agent devuelve un estado con 'messages'; el último es la respuesta del agente.
    print(_contenido(resultado["messages"][-1]))


def _repl(agente, jwt_usuario: str) -> None:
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
        # [014] Identidad por-petición en el ContextVar (misma sesión MCP reutilizada entre turnos).
        token = fijar_identidad(jwt_usuario)
        try:
            # [011] Cada turno del REPL es una traza independiente (span raíz "turno").
            with span_turno():
                resultado = agente.invoke({"messages": historial})
        finally:
            reset_identidad(token)
        # Conserva el estado completo (incluye respuestas y llamadas a tools) para el siguiente turno.
        historial = resultado["messages"]
        print(f"\nManuBank> {_contenido(historial[-1])}")


def main() -> None:
    # Silencia el ruido de cierre del cliente MCP (202 / SSE a mitad de teardown); ver el filtro.
    logging.getLogger("mcp.client.streamable_http").addFilter(_SilenciarRuidoCierreMcp())

    argv = sys.argv[1:]
    # [014] Singleton de aplicación: el agente LangGraph y el puente MCP (sesión persistente +
    # pool HTTP) se construyen UNA sola vez al arrancar (tools descubiertas una vez); el bridge se
    # cierra al terminar el proceso.
    agente, cliente, jwt_usuario = obtener_app(_construir_agente_demo)
    try:
        if argv and argv[0] in _FLAGS_INTERACTIVO:
            _repl(agente, jwt_usuario)
        else:
            mensaje = " ".join(argv) or "Hola, ¿me muestras mis cuentas?"
            _responder_una_vez(agente, mensaje, jwt_usuario)
    finally:
        cliente.cerrar()


if __name__ == "__main__":
    main()
