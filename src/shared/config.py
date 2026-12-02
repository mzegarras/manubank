"""Configuración por entorno. Sin secretos en código (se leen de variables de entorno)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    # LLM
    modelo_claude: str
    # [011] LLM Gateway: base_url de la ruta del modelo en el gateway (el SDK añade /v1/messages).
    # El agente NO habla con Anthropic directamente; su único egress del modelo es el gateway, que
    # custodia la ANTHROPIC_API_KEY (FR-001/FR-002). None ⇒ comportamiento previo (SDK por defecto).
    llm_gateway_url: str | None
    # [011] Activa la propagación de contexto de traza en el agente (solo-propagación, sin
    # exportador; nunca se conecta a Jaeger). Desactivada por defecto (tests/CLI) — FR-015/FR-016.
    tracing_enabled: bool
    # Integraciones
    mcp_gateway_url: str
    core_cuentas_url: str
    core_tarjetas_url: str
    # [013] Core de reclamos (HTTP real) y vida del token de confirmación (dos pasos, Principio VIII).
    core_reclamos_url: str
    reclamo_token_ttl_segundos: int
    # Credencial de aplicación que el agente presenta al gateway (frontera de confianza,
    # FR-011). Distinta e independiente del JWT de usuario. Secreto: por entorno, no en código.
    gateway_app_token: str | None
    # Seguridad del JWT de usuario
    jwt_secret: str | None
    jwt_algoritmo: str
    # Modo de datos de prueba: usa un core en memoria en vez de HTTP real.
    core_fake: bool
    # Servicio de tokenización ([008], servicio interno; NUNCA en el Gateway, Principio X).
    tokenizacion_url: str
    tokenizacion_fake: bool
    tokenizacion_app_token: str | None
    redis_url: str
    token_ttl_segundos: int
    conversacion_ttl_segundos: int
    conversacion_ttl_abs_segundos: int
    # [010] Ruta del YAML de reglas de enmascarado del vault. None ⇒ el empaquetado por defecto.
    mascaras_path: str | None
    # [014] Resiliencia del cliente del Gateway: nº máximo de reintentos ante errores transitorios
    # (502/503/504, ConnectError/ReadTimeout) y espera base del backoff. Ver data-model.md →
    # PolíticaDeReintentos.
    mcp_max_reintentos: int
    mcp_backoff_base_seg: float
    # [014] Pool HTTP del cliente del Gateway (sockets TCP/TLS calientes, reutilizados entre
    # peticiones y a través de reconexiones): límites del pool a nivel de proceso.
    mcp_max_connections: int
    mcp_max_keepalive: int

    @property
    def jwt_verificar_firma(self) -> bool:
        """Solo se puede verificar la firma si hay secreto configurado."""
        return bool(self.jwt_secret)


def cargar_config() -> Config:
    return Config(
        # Por defecto el modelo más capaz de Claude (configurable por entorno).
        modelo_claude=os.getenv("MANUBANK_MODELO_CLAUDE", "claude-opus-4-8"),
        # [011] En Docker: http://agentgateway:3000. Vacío/ausente ⇒ None (sin reruteo del modelo).
        llm_gateway_url=(os.getenv("MANUBANK_LLM_GATEWAY_URL") or None),
        tracing_enabled=os.getenv("MANUBANK_TRACING_ENABLED", "false").lower()
        in ("1", "true", "yes"),
        # El agente apunta al gateway (no al MCP directamente): http://agentgateway:3000/mcp.
        mcp_gateway_url=os.getenv("MANUBANK_MCP_GATEWAY_URL", "http://localhost:3000/mcp"),
        core_cuentas_url=os.getenv("MANUBANK_CORE_CUENTAS_URL", "http://localhost:9000"),
        core_tarjetas_url=os.getenv("MANUBANK_CORE_TARJETAS_URL", "http://localhost:9001"),
        core_reclamos_url=os.getenv("MANUBANK_CORE_RECLAMOS_URL", "http://localhost:9003"),
        reclamo_token_ttl_segundos=int(os.getenv("MANUBANK_RECLAMO_TOKEN_TTL_SEGUNDOS", "600")),
        gateway_app_token=os.getenv("MANUBANK_GATEWAY_APP_TOKEN"),
        jwt_secret=os.getenv("MANUBANK_JWT_SECRET"),
        jwt_algoritmo=os.getenv("MANUBANK_JWT_ALG", "HS256"),
        core_fake=os.getenv("MANUBANK_CORE_FAKE", "true").lower() in ("1", "true", "yes"),
        # [008] El MCP tokeniza el número contra el vault interno (no vía Gateway).
        tokenizacion_url=os.getenv("MANUBANK_TOKENIZACION_URL", "http://localhost:9002"),
        tokenizacion_fake=os.getenv("MANUBANK_TOKENIZACION_FAKE", "true").lower()
        in ("1", "true", "yes"),
        tokenizacion_app_token=os.getenv("MANUBANK_TOKENIZACION_APP_TOKEN"),
        redis_url=os.getenv("MANUBANK_REDIS_URL", "redis://localhost:6379/0"),
        token_ttl_segundos=int(os.getenv("MANUBANK_TOKEN_TTL_SEGUNDOS", "900")),
        conversacion_ttl_segundos=int(os.getenv("MANUBANK_CONVERSACION_TTL_SEGUNDOS", "3600")),
        conversacion_ttl_abs_segundos=int(
            os.getenv("MANUBANK_CONVERSACION_TTL_ABS_SEGUNDOS", "28800")
        ),
        mascaras_path=os.getenv("MANUBANK_MASCARAS_PATH"),
        # [014] Reintentos del cliente del Gateway (resiliencia). Default 3 (data-model.md).
        mcp_max_reintentos=int(os.getenv("MANUBANK_MCP_MAX_REINTENTOS", "3")),
        mcp_backoff_base_seg=float(os.getenv("MANUBANK_MCP_BACKOFF_BASE_SEG", "0.2")),
        # [014] Pool HTTP a nivel de proceso (sockets calientes para miles de usuarios).
        mcp_max_connections=int(os.getenv("MANUBANK_MCP_MAX_CONNECTIONS", "200")),
        mcp_max_keepalive=int(os.getenv("MANUBANK_MCP_MAX_KEEPALIVE", "50")),
    )
