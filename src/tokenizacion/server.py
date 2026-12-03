"""Servicio HTTP interno de tokenización (`[008]`, FastAPI + uvicorn).

Endpoints genéricos (contracts/tokenizacion.servicio.md):
  POST   /v1/tokens            → emite id_ref + masked
  POST   /v1/tokens/resolve    → resuelve id_ref a valor (uso interno)
  DELETE /v1/conversations/{id}→ revoca toda la conversación (idempotente)

Servicio INTERNO: solo alcanzable por red privada desde los MCP registrados; NUNCA se publica en el
MCP Gateway (Principio X). La identidad viaja en `X-User-Token` (JWT), nunca en el body (FR-016); el
scope viaja en el token de aplicación (`Authorization: Bearer`).

SEC-005 CERRADA por [018]: en modo OBO (`MANUBANK_APP_TOKEN_AUDIENCE` seteada, p. ej.
`manubank-vault`) el app-token delegado se verifica (firma + `aud`) y se EXIGE el scope de tipo
(fin del modo relajado). Sin esa config (ruta de prueba offline) se conserva el modo relajado
apoyado en la red privada `manubank-vault` (análogo al legado de SEC-002). Ver WARNING.MD → SEC-005.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

import jwt as _jwt
from fastapi import FastAPI, Header, HTTPException, Response

from src.shared.config import cargar_config
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import verificador_desde_config
from src.tokenizacion.almacen import AlmacenRedis
from src.tokenizacion.enmascarado import cargar_mascaras
from src.tokenizacion.models import (
    RespuestaEmitir,
    RespuestaResolver,
    SolicitudEmitir,
    SolicitudResolver,
)
from src.tokenizacion.referencias import tiene_scope
from src.tokenizacion.vault import EntradaTok, SolicitudInvalida, TokenInvalido, VaultTokenizacion

_config = cargar_config()
_vault = VaultTokenizacion(
    AlmacenRedis(_config.redis_url),
    token_ttl=_config.token_ttl_segundos,
    conv_ttl=_config.conversacion_ttl_segundos,
    conv_ttl_abs=_config.conversacion_ttl_abs_segundos,
    mascaras=cargar_mascaras(_config.mascaras_path),
)

app = FastAPI(title="Servicio de tokenización ManuBank", version="0.5.0")

# [017] Verificador de identidad del usuario (JWKS/OIDC o ruta de prueba). Perezoso: no se construye
# en import (evita disparar el fail-closed al importar el módulo en tests que no levantan Keycloak).
# El vault exige la audiencia del app-token entrante (manubank-vault) cuando verifica el app-token.
_verificador_cache = None


def _obtener_verificador():
    global _verificador_cache
    if _verificador_cache is None:
        _verificador_cache = verificador_desde_config(_config)
    return _verificador_cache


def _contexto(x_user_token: str | None):
    try:
        return _obtener_verificador().validar(x_user_token)
    except ContextoInvalido as exc:
        raise HTTPException(status_code=401, detail="NO_AUTENTICADO") from exc


def _scopes(authorization: str | None) -> set[str] | None:
    """Scopes del token de aplicación. En modo relajado (SEC-005) puede no traerlos ⇒ None."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1]
    try:
        claims = _jwt.decode(token, options={"verify_signature": False})
    except _jwt.PyJWTError:
        return None
    bruto = claims.get("scope") or claims.get("scopes")
    if isinstance(bruto, str):
        return set(bruto.split())
    if isinstance(bruto, (list, tuple)):
        return set(bruto)
    return None


def _estricto() -> bool:
    """[018] OBO activo: hay audiencia de app-token esperada (p. ej. manubank-vault) ⇒ se verifica el
    app-token y se EXIGE scope (fin del modo relajado, SEC-005). Sin ella (prueba) ⇒ modo relajado.
    """
    return _config.app_token_audience is not None


_verif_app_cache = None


def _verificador_app():
    # [018] Verificador del APP-TOKEN entrante con audiencia del vault (distinta del user token).
    global _verif_app_cache
    if _verif_app_cache is None:
        from src.shared.seguridad.verificacion import verificador_desde_config

        _verif_app_cache = verificador_desde_config(_config, audiencia=_config.app_token_audience)
    return _verif_app_cache


def _verificar_app_token(authorization: str | None) -> set[str] | None:
    """[018] INV-V1: en modo estricto verifica el app-token delegado (firma + `aud=manubank-vault`) y
    devuelve sus scopes (conjunto, posiblemente vacío). En modo relajado devuelve `_scopes()` (puede
    ser None). Rechazo ⇒ 401."""
    if not _estricto():
        return _scopes(authorization)
    from src.shared.seguridad.contexto import ContextoInvalido as _CtxInv
    from src.shared.seguridad.verificacion import claims_de_token, validar_credencial

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="APP_TOKEN_REQUERIDO")
    token = authorization.split(" ", 1)[1]
    try:
        validar_credencial(
            token, verificador=_verificador_app(), audiencia=_config.app_token_audience
        )
    except _CtxInv as exc:
        raise HTTPException(status_code=401, detail="APP_TOKEN_INVALIDO") from exc
    bruto = claims_de_token(token).get("scope") or ""
    return set(bruto.split())


def _exigir_scope(scopes: set[str] | None, tipo: str, accion: str) -> None:
    # [018] INV-V2: en estricto, scope ausente/insuficiente ⇒ 403 (fin del modo relajado SEC-005).
    if scopes is None:
        if _estricto():
            raise HTTPException(status_code=403, detail="SCOPE_REQUERIDO")
        return  # relajado (prueba sin OBO): se confía en el aislamiento de red
    if not tiene_scope(scopes, tipo, accion):
        raise HTTPException(status_code=403, detail="SCOPE_INSUFICIENTE")


@app.post("/v1/tokens", response_model=RespuestaEmitir)
def emitir_tokens(
    solicitud: SolicitudEmitir,
    x_user_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> RespuestaEmitir:
    contexto = _contexto(x_user_token)
    scopes = _verificar_app_token(authorization)
    for item in solicitud.items:
        _exigir_scope(scopes, item.type, "emitir")
    items = [EntradaTok(ref=i.ref, tipo=i.type, valor=i.value) for i in solicitud.items]
    try:
        resultado = _vault.emitir(contexto=contexto, items=items, ahora=datetime.now(UTC))
    except SolicitudInvalida as exc:
        raise HTTPException(status_code=400, detail="SOLICITUD_INVALIDA") from exc
    return RespuestaEmitir(
        conversacion_expira_en=resultado.conversacion_expira_en,
        items=[{"ref": s.ref, "id_ref": s.id_ref, "masked": s.mostrar} for s in resultado.items],
    )


@app.post("/v1/tokens/resolve", response_model=RespuestaResolver)
def resolver_tokens(
    solicitud: SolicitudResolver,
    x_user_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> RespuestaResolver:
    contexto = _contexto(x_user_token)
    _exigir_scope(_verificar_app_token(authorization), solicitud.type, "resolver")
    try:
        resultado = _vault.resolver(
            contexto=contexto, id_refs=solicitud.tokens, ahora=datetime.now(UTC)
        )
    except TokenInvalido as exc:
        # Respuesta única e indistinguible (FR-009). La causa real solo va a auditoría.
        raise HTTPException(status_code=404, detail="TOKEN_NO_VALIDO") from exc
    return RespuestaResolver(
        conversacion_expira_en=resultado.conversacion_expira_en,
        items=[{"token": t, "value": v} for t, v in zip(solicitud.tokens, resultado.valores)],
    )


@app.delete("/v1/conversations/{conversacion_id}", status_code=204)
def cerrar_conversacion(conversacion_id: str) -> Response:
    # Idempotente: 204 aunque no exista o ya esté cerrada; no revela existencia (INV-T9).
    _vault.cerrar_conversacion(conversacion_id=conversacion_id, ahora=datetime.now(UTC))
    return Response(status_code=204)


if __name__ == "__main__":
    import uvicorn

    # [017] Fail-closed de arranque: aborta si no hay verificación configurada fuera de modo prueba.
    _obtener_verificador()

    uvicorn.run(
        app,
        host=os.getenv("MANUBANK_TOKENIZACION_HOST", "0.0.0.0"),
        port=int(os.getenv("MANUBANK_TOKENIZACION_PORT", "9002")),
    )
