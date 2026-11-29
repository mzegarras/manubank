"""Configuración por entorno. Sin secretos en código (se leen de variables de entorno)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    # LLM
    modelo_claude: str
    # Integraciones
    mcp_gateway_url: str
    core_cuentas_url: str
    # Seguridad del JWT de usuario
    jwt_secret: str | None
    jwt_algoritmo: str
    # Modo de datos de prueba: usa un core en memoria en vez de HTTP real.
    core_fake: bool

    @property
    def jwt_verificar_firma(self) -> bool:
        """Solo se puede verificar la firma si hay secreto configurado."""
        return bool(self.jwt_secret)


def cargar_config() -> Config:
    return Config(
        # Por defecto el modelo más capaz de Claude (configurable por entorno).
        modelo_claude=os.getenv("MANUBANK_MODELO_CLAUDE", "claude-opus-4-8"),
        mcp_gateway_url=os.getenv("MANUBANK_MCP_GATEWAY_URL", "http://localhost:8080"),
        core_cuentas_url=os.getenv("MANUBANK_CORE_CUENTAS_URL", "http://localhost:9000"),
        jwt_secret=os.getenv("MANUBANK_JWT_SECRET"),
        jwt_algoritmo=os.getenv("MANUBANK_JWT_ALG", "HS256"),
        core_fake=os.getenv("MANUBANK_CORE_FAKE", "true").lower() in ("1", "true", "yes"),
    )
