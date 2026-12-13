"""Verificación resource-server del core de tarjetas [031] (Principio X / contracts §0).

Espejo de `core_cuentas/seguridad.py`: el core verifica el **token delegado OBO** como resource server
(`aud=manubank-core-tarjetas` + `scope` de la capacidad) **antes** de la lógica, **fail-closed**,
reutilizando los helpers transversales de [017]/[018] (`validar_credencial`, `verificador_desde_config`).

**Gated por config** (research D4): si `MANUBANK_APP_TOKEN_AUDIENCE` (=`manubank-core-tarjetas`) está, se
EXIGE `aud`+`scope`; si no (suite offline / `MANUBANK_AUTH_FAKE=true`), se verifica solo la firma del
token (apoyo en red privada), como el core de cuentas en el demo (SEC-017). La identidad (`sub`) se
resuelve del token.
"""

from __future__ import annotations

from src.shared.config import Config
from src.shared.seguridad.contexto import ContextoDeSeguridad
from src.shared.seguridad.verificacion import (
    VerificadorJwt,
    validar_credencial,
    verificador_desde_config,
)

AUDIENCIA_CORE = "manubank-core-tarjetas"


def construir_verificador(config: Config) -> VerificadorJwt:
    """Verificador del token entrante. **Sin `aud` fija** (como los MCP/core en [018]): la audiencia del
    core se exige explícitamente en `verificar_acceso`, así el mismo verificador sirve para token
    delegado y (en modo prueba) JWT de usuario. Fail-closed de arranque lo aporta
    `verificador_desde_config`.
    """
    return verificador_desde_config(config, audiencia=None)


def verificar_acceso(
    bearer: str | None,
    *,
    scope: str,
    verificador: VerificadorJwt,
    exigir_obo: bool,
) -> ContextoDeSeguridad:
    """Verificación resource-server (INV-CT2). Devuelve el contexto (incluye `sub`) o lanza
    `ContextoInvalido`/`AudienciaInvalida`/`ScopeInsuficiente` (el server las mapea a 401/403).

    `exigir_obo` (= `config.app_token_audience is not None`): en real exige `aud=manubank-core-tarjetas`
    + `scope`; en modo prueba solo verifica firma (aud/scope = None).
    """
    audiencia = AUDIENCIA_CORE if exigir_obo else None
    scope_req = scope if exigir_obo else None
    return validar_credencial(bearer, verificador=verificador, audiencia=audiencia, scope=scope_req)
