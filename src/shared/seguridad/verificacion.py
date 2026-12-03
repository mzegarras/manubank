"""Verificación de identidad transversal (`[017]`).

Introduce un `VerificadorJwt` inyectable que centraliza la política de identidad del proyecto, de
modo que la verificación del **JWT de usuario** (y, reutilizada, la de los **tokens de aplicación**
de servicio) viva en un solo lugar testeable, fuera del modelo (Principios IV/V).

Dos implementaciones (research.md D1/D2):

- `VerificadorOIDC` — verificación **offline** contra el JWKS del authorization server (Keycloak):
  firma RS256, `exp`/`nbf`, `iss` y `aud`. Usa `jwt.PyJWKClient`, que cachea las claves por `kid` y
  las re-descubre ante un `kid` desconocido ⇒ tolera la **rotación de claves** sin reconfiguración
  (FR-012). Fija `algorithms=["RS256"]` ⇒ rechaza `alg=none`/confusión de algoritmo (FR-004).
- `VerificadorSinFirma` — **solo entorno de prueba**: reutiliza `validar_jwt` (HS256 con secreto o sin
  verificar firma). Equivale a la rama de prueba actual.

La fábrica `verificador_desde_config` es **fail-closed** (research.md D3 / FR-011a): fuera de la ruta
de prueba explícita (`MANUBANK_AUTH_FAKE`), si no hay authorization server configurado, **lanza**
`ConfiguracionInsegura` para que el servicio **no arranque** en vez de degradar en silencio.
"""

from __future__ import annotations

from typing import Protocol

import jwt
from jwt import PyJWKClient

from src.shared.seguridad.contexto import ContextoDeSeguridad, ContextoInvalido, validar_jwt


class ConfiguracionInsegura(Exception):
    """Arranque en entorno no-prueba sin verificación de identidad configurada (fail-closed)."""


class AudienciaInvalida(ContextoInvalido):
    """[018] El token no está dirigido a este servicio (`aud` ajena) ⇒ anti passthrough (INV-M3)."""


class ScopeInsuficiente(ContextoInvalido):
    """[018] El token no trae el scope de la capacidad invocada ⇒ rechazo de mínimo privilegio (INV-M2)."""


def claims_de_token(token: str) -> dict:
    """[018] Decodifica los claims SIN verificar firma. Uso: leer `aud`/`scope` DESPUÉS de que el
    verificador ya validó firma/exp/iss sobre el **mismo** token (o en la ruta de prueba sin firma).
    """
    return jwt.decode(token, options={"verify_signature": False})


def _audiencias(claims: dict) -> set[str]:
    aud = claims.get("aud")
    if aud is None:
        return set()
    return {aud} if isinstance(aud, str) else set(aud)


def verificar_audiencia(claims: dict, esperada: str) -> None:
    """[018] Exige que `esperada` esté entre las audiencias del token; si no, `AudienciaInvalida`.

    El canje de un servicio NO sirve en otro: cada resource server exige su propia audiencia (INV-M3).
    """
    if esperada not in _audiencias(claims):
        raise AudienciaInvalida("token dirigido a otra audiencia")


def scopes_de_claims(claims: dict) -> set[str]:
    """[018] Conjunto de scopes del claim `scope` (string separado por espacios, OAuth)."""
    bruto = claims.get("scope") or ""
    return set(bruto.split())


def verificar_scope(claims: dict, requerido: str) -> None:
    """[018] Exige el scope de la capacidad invocada; si falta, `ScopeInsuficiente` (INV-M2)."""
    if requerido not in scopes_de_claims(claims):
        raise ScopeInsuficiente("scope insuficiente para la capacidad")


def validar_credencial(
    token: str | None,
    *,
    verificador: VerificadorJwt,
    audiencia: str | None = None,
    scope: str | None = None,
) -> ContextoDeSeguridad:
    """[018] Verificación resource-server del token delegado (INV-M1..M3).

    1) delega en `verificador.validar` (firma/`iss`/`exp`/terna; y `aud` si es OIDC configurado);
    2) si `audiencia`/`scope` se indican, exige **explícitamente** `aud`=audiencia (anti passthrough)
       y el `scope` de la capacidad —**igual en real y en la ruta de prueba sin firma** (research D9)—.

    Lanza `ContextoInvalido` (o sus subclases `AudienciaInvalida`/`ScopeInsuficiente`) fail-closed.
    """
    contexto = verificador.validar(token)
    if audiencia is not None or scope is not None:
        claims = claims_de_token(token or "")
        if audiencia is not None:
            verificar_audiencia(claims, audiencia)
        if scope is not None:
            verificar_scope(claims, scope)
    return contexto


class VerificadorJwt(Protocol):
    def validar(self, token: str | None) -> ContextoDeSeguridad:
        """Valida el token y extrae la terna; lanza `ContextoInvalido` si no es utilizable."""
        ...


class VerificadorSinFirma:
    """Ruta de prueba: delega en `validar_jwt` (HS256 con secreto o sin verificar firma)."""

    def __init__(self, *, secret: str | None = None, algoritmo: str = "HS256") -> None:
        self._secret = secret
        self._algoritmo = algoritmo

    def validar(self, token: str | None) -> ContextoDeSeguridad:
        return validar_jwt(token, secret=self._secret, algoritmo=self._algoritmo)


class VerificadorOIDC:
    """Verificación offline contra el JWKS del realm (firma RS256 + exp/nbf + iss + aud)."""

    def __init__(
        self,
        *,
        jwks_url: str,
        issuer: str | None,
        audience: str | list[str] | None,
        algoritmos: list[str] | None = None,
        jwks_client: PyJWKClient | None = None,
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        self._algoritmos = algoritmos or ["RS256"]
        # PyJWKClient cachea por `kid` y re-descubre ante uno desconocido (rotación, FR-012).
        self._jwks = jwks_client or PyJWKClient(jwks_url)

    def validar(self, token: str | None) -> ContextoDeSeguridad:
        if not token:
            raise ContextoInvalido("Falta el JWT de usuario")
        try:
            clave = self._jwks.get_signing_key_from_jwt(token)
            opciones: dict = {"require": ["exp"]}
            if self._audience is None:
                opciones["verify_aud"] = False
            claims = jwt.decode(
                token,
                clave.key,
                algorithms=self._algoritmos,  # fija RS256 ⇒ rechaza alg=none (FR-004)
                audience=self._audience,
                issuer=self._issuer,
                options=opciones,
            )
        except jwt.ExpiredSignatureError as exc:
            raise ContextoInvalido("JWT expirado") from exc
        except (jwt.InvalidTokenError, jwt.PyJWTError) as exc:
            # Firma inválida, iss/aud incorrectos, nbf futuro, alg no permitido, kid no resoluble…
            raise ContextoInvalido("JWT inválido") from exc
        except Exception as exc:  # p. ej. PyJWKClientError (JWKS inalcanzable) ⇒ fail-closed
            raise ContextoInvalido("No se pudo verificar el JWT") from exc

        sub = claims.get("sub")
        azp = claims.get("azp")
        conversacion_id = claims.get("conversacionId")
        if not (sub and azp and conversacion_id):
            raise ContextoInvalido("JWT sin la terna (sub, azp, conversacionId)")
        return ContextoDeSeguridad(sub=str(sub), azp=str(azp), conversacion_id=str(conversacion_id))


def verificador_desde_config(config, *, audiencia: str | None = None) -> VerificadorJwt:
    """Construye el `VerificadorJwt` según la config (fail-closed, D3).

    - `auth_fake` ⇒ `VerificadorSinFirma` (ruta de prueba explícita).
    - no `auth_fake` y sin authorization server ⇒ lanza `ConfiguracionInsegura` (no arranca).
    - no `auth_fake` y con OIDC ⇒ `VerificadorOIDC`.

    `audiencia` sobrescribe `config.jwt_audience` (p. ej. el vault/MCP exigen la audiencia del
    app-token entrante). **Debe invocarse en el entrypoint**, nunca en la importación del módulo
    (así la introspección de `tools/list` en evals no dispara el guardia).
    """
    if config.auth_fake:
        return VerificadorSinFirma(secret=config.jwt_secret, algoritmo=config.jwt_algoritmo)
    if not config.oidc_configurado:
        raise ConfiguracionInsegura(
            "Sin authorization server (MANUBANK_OIDC_ISSUER) y sin MANUBANK_AUTH_FAKE=true: "
            "la verificación de identidad no está configurada (fail-closed, SEC-011)."
        )
    return VerificadorOIDC(
        jwks_url=config.jwks_url_efectiva,  # type: ignore[arg-type]
        issuer=config.oidc_issuer,
        audience=audiencia if audiencia is not None else config.jwt_audience,
    )
