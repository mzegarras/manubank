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
    # [017] Authorization server (Keycloak). Verificación OFFLINE del JWT de usuario y de los
    # tokens de aplicación contra el JWKS del realm (D1/D2). Audiencias por consumidor para no
    # confundir credenciales (FR-010). Ver data-model.md §4.
    oidc_issuer: str | None  # emisor del realm; base de JWKS/token URL y claim `iss` esperado
    oidc_jwks_url: str | None  # claves públicas; default {issuer}/protocol/openid-connect/certs
    oidc_token_url: str | None  # client-credentials; default {issuer}/protocol/openid-connect/token
    jwt_audience: str | None  # `aud` esperada del JWT de USUARIO en esta frontera
    app_token_audience: (
        str | None
    )  # `aud` esperada del APP-TOKEN entrante (manubank-mcp|manubank-vault)
    oidc_client_id: str | None  # identidad de servicio del componente (egress, client-credentials)
    oidc_client_secret: str | None  # secreto del cliente (por entorno, nunca en código)
    # [018] Endpoint de token-exchange (RFC 8693) para el canje encadenado MCP→vault (el MCP es el
    # requester/actor). None ⇒ se deriva del issuer (mismo token endpoint de Keycloak). Ver
    # research.md D7 / data-model.md §8.
    oidc_token_exchange_url: str | None
    # [017] Ruta de prueba explícita: desactiva verificación/middleware y el guardia fail-closed.
    # SEGURO POR DEFECTO (false): fuera de prueba, sin OIDC configurado, el servicio NO arranca (D3).
    auth_fake: bool
    # Modo de datos del MCP de cuentas. [023] Por defecto `false` ⇒ core real por HTTP; el doble en
    # memoria (`CoreCuentasFake`) queda confinado a pruebas y requiere opt-in explícito
    # `MANUBANK_CORE_FAKE=true`. No hay fallback a fake: fallo del core ⇒ `error_origen`.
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
    # [019] Pago/transferencia. `pago_intent_ttl_segundos`: vida del intent de pago (gate/idempotencia,
    # Principio VIII). [029] Retirado el step-up directo. [030] Re-introducido por enlace (Auth Code + PAR
    # sobre Keycloak, banco como cliente): el agente arma el enlace del borde y hace *polling* de confirmar.
    pago_intent_ttl_segundos: int
    # [030] Autorización fuerte por enlace:
    pago_borde_url: (
        str | None
    )  # base del borde de pagos (p. ej. https://pagos.manubank.test); None ⇒ sin enlace
    pago_dominios_permitidos: tuple[
        str, ...
    ]  # allowlist del host del enlace (HTTPS + dominio); vacía ⇒ fail-closed
    pago_poll_seg: float  # cadencia del *polling* del cliente del agente
    pago_poll_max_seg: float  # tope de espera del *polling*
    # [030] Cliente OAuth del CORE para el step-up (private_key_jwt + PAR + acr). Vacío ⇒ el core usa el AS fake.
    pago_cliente_id: (
        str | None
    )  # client_id del core-como-cliente en Keycloak (p. ej. core-pago-cliente)
    pago_cliente_clave_path: (
        str | None
    )  # ruta de la clave privada PEM para el client-assertion (RFC 7523, prod)
    pago_cliente_secret: (
        str | None
    )  # [030] secreto del cliente (demo): si está, se usa client-secret en vez de private_key_jwt
    pago_redirect_uri: str | None  # redirect_uri registrado (el callback del borde)
    pago_acr_exigido: str  # nivel de autenticación mínimo exigido al autorizador
    pago_auth_ttl_segundos: int  # vigencia de la solicitud de autorización (≤ TTL de la reserva)

    @property
    def jwt_verificar_firma(self) -> bool:
        """Solo se puede verificar la firma si hay secreto configurado."""
        return bool(self.jwt_secret)

    @property
    def oidc_configurado(self) -> bool:
        """[017] Hay authorization server para verificación offline (issuer + JWKS)."""
        return bool(self.oidc_issuer and (self.oidc_jwks_url or self.oidc_issuer))

    @property
    def jwks_url_efectiva(self) -> str | None:
        """[017] JWKS explícito o derivado del issuer (Keycloak OIDC discovery estándar)."""
        if self.oidc_jwks_url:
            return self.oidc_jwks_url
        if self.oidc_issuer:
            return f"{self.oidc_issuer.rstrip('/')}/protocol/openid-connect/certs"
        return None

    @property
    def token_url_efectiva(self) -> str | None:
        """[017] Token endpoint (client-credentials) explícito o derivado del issuer."""
        if self.oidc_token_url:
            return self.oidc_token_url
        if self.oidc_issuer:
            return f"{self.oidc_issuer.rstrip('/')}/protocol/openid-connect/token"
        return None

    @property
    def token_exchange_url_efectiva(self) -> str | None:
        """[018] Endpoint de token-exchange explícito o el mismo token endpoint del realm."""
        return self.oidc_token_exchange_url or self.token_url_efectiva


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
        core_cuentas_url=os.getenv("MANUBANK_CORE_CUENTAS_URL", "http://localhost:9004"),
        core_tarjetas_url=os.getenv("MANUBANK_CORE_TARJETAS_URL", "http://localhost:9001"),
        core_reclamos_url=os.getenv("MANUBANK_CORE_RECLAMOS_URL", "http://localhost:9003"),
        reclamo_token_ttl_segundos=int(os.getenv("MANUBANK_RECLAMO_TOKEN_TTL_SEGUNDOS", "600")),
        gateway_app_token=os.getenv("MANUBANK_GATEWAY_APP_TOKEN"),
        jwt_secret=os.getenv("MANUBANK_JWT_SECRET"),
        jwt_algoritmo=os.getenv("MANUBANK_JWT_ALG", "HS256"),
        # [017] OIDC / Keycloak (vacío/ausente ⇒ None). Sin estos y sin MANUBANK_AUTH_FAKE=true,
        # el guardia de arranque rechaza operar (fail-closed, D3).
        oidc_issuer=(os.getenv("MANUBANK_OIDC_ISSUER") or None),
        oidc_jwks_url=(os.getenv("MANUBANK_OIDC_JWKS_URL") or None),
        oidc_token_url=(os.getenv("MANUBANK_OIDC_TOKEN_URL") or None),
        jwt_audience=(os.getenv("MANUBANK_JWT_AUDIENCE") or None),
        app_token_audience=(os.getenv("MANUBANK_APP_TOKEN_AUDIENCE") or None),
        oidc_client_id=(os.getenv("MANUBANK_OIDC_CLIENT_ID") or None),
        oidc_client_secret=(os.getenv("MANUBANK_OIDC_CLIENT_SECRET") or None),
        oidc_token_exchange_url=(os.getenv("MANUBANK_OIDC_TOKEN_EXCHANGE_URL") or None),
        auth_fake=os.getenv("MANUBANK_AUTH_FAKE", "false").lower() in ("1", "true", "yes"),
        core_fake=os.getenv("MANUBANK_CORE_FAKE", "false").lower() in ("1", "true", "yes"),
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
        # [019] Pago/transferencia. [029] Retirado el step-up: solo queda el TTL del intent de pago.
        pago_intent_ttl_segundos=int(os.getenv("MANUBANK_PAGO_INTENT_TTL_SEGUNDOS", "600")),
        pago_borde_url=(os.getenv("MANUBANK_PAGO_BORDE_URL") or None),
        pago_dominios_permitidos=tuple(
            d.strip()
            for d in os.getenv("MANUBANK_PAGO_DOMINIOS_PERMITIDOS", "").split(",")
            if d.strip()
        ),
        pago_poll_seg=float(os.getenv("MANUBANK_PAGO_POLL_SEG", "3")),
        pago_poll_max_seg=float(os.getenv("MANUBANK_PAGO_POLL_MAX_SEG", "300")),
        pago_cliente_id=(os.getenv("MANUBANK_PAGO_CLIENTE_ID") or None),
        pago_cliente_clave_path=(os.getenv("MANUBANK_PAGO_CLIENTE_CLAVE_PATH") or None),
        pago_cliente_secret=(os.getenv("MANUBANK_PAGO_CLIENTE_SECRET") or None),
        pago_redirect_uri=(os.getenv("MANUBANK_PAGO_REDIRECT_URI") or None),
        pago_acr_exigido=os.getenv("MANUBANK_PAGO_ACR_EXIGIDO", "strong"),
        pago_auth_ttl_segundos=int(os.getenv("MANUBANK_PAGO_AUTH_TTL_SEGUNDOS", "300")),
    )
