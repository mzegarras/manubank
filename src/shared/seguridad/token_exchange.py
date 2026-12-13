"""Canje de token delegado (OAuth On-Behalf-Of / token-exchange RFC 8693) — `[018]`.

Lo usa el **MCP** para el tramo encadenado **MCP→vault** (el vault no es target del gateway,
Principio X: el canje de ese hop es responsabilidad del MCP, en código). El MCP presenta como
`subject_token` el token delegado que recibió (`aud=manubank-mcp-*`) y se autentica como su propio
cliente (requester/actor); obtiene un token con `aud=manubank-vault` y el `scope` de tipo mínimo.

El tramo **agente→MCP** NO usa esto: ahí el canje lo hace el gateway por configuración
(`backendAuth.oauthTokenExchange`), ver `gateway/agentgateway/config.yaml`.

**Fail-closed** (FR-008): si el STS no responde o rechaza, se lanza `TokenDelegadoNoDisponible`; el
handler lo mapea a `error_origen`, **nunca** procede sin token ni devuelve PII en claro.

`http`/`ahora` inyectables para pruebas deterministas sin red. El fake
(`ProveedorTokenDelegadoFake`) emite un JWT sin firmar con los claims pedidos para la suite offline.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

GRANT_TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
TOKEN_TYPE_ACCESS = "urn:ietf:params:oauth:token-type:access_token"
TOKEN_TYPE_JWT = "urn:ietf:params:oauth:token-type:jwt"


class TokenDelegadoNoDisponible(Exception):
    """No se pudo obtener el token delegado (STS caído/rechazo) ⇒ el MCP falla seguro (error_origen)."""


class ProveedorTokenDelegado(Protocol):
    def token(self, *, subject_token: str, audience: str, scope: str) -> str:
        """Devuelve un access_token delegado para `audience` con `scope`, a partir de `subject_token`."""
        ...


def _clave(subject_token: str, audience: str, scope: str) -> str:
    # No se cachea el subject en claro: hash estable para la clave de caché.
    h = hashlib.sha256(f"{subject_token}|{audience}|{scope}".encode()).hexdigest()[:32]
    return h


class TokenExchangeHttp:
    """Cliente real RFC 8693 contra el token endpoint del authorization server (Keycloak).

    Cachea por (subject_token, audience, scope) hasta poco antes de `exp` y renueva al vencer.
    """

    def __init__(
        self,
        *,
        token_exchange_url: str,
        client_id: str,
        client_secret: str | None,
        margen_seg: int = 30,
        timeout: float = 5.0,
        http=None,
        ahora: Callable[[], datetime] | None = None,
    ) -> None:
        self._url = token_exchange_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._margen_seg = margen_seg
        self._timeout = timeout
        self._http = http  # objeto con .post(...)->resp estilo httpx; None ⇒ httpx perezoso
        self._ahora = ahora or (lambda: datetime.now(UTC))
        self._cache: dict[str, tuple[str, float]] = {}

    def token(self, *, subject_token: str, audience: str, scope: str) -> str:
        ahora = self._ahora().timestamp()
        clave = _clave(subject_token, audience, scope)
        cacheado = self._cache.get(clave)
        if cacheado is not None and ahora < (cacheado[1] - self._margen_seg):
            return cacheado[0]
        return self._intercambiar(subject_token, audience, scope, clave, ahora)

    def _intercambiar(
        self, subject_token: str, audience: str, scope: str, clave: str, ahora: float
    ) -> str:
        # La audiencia NO se pide por el parámetro `audience` (Keycloak responde 400 "Requested
        # audience not available"): se solicita como un SCOPE `aud-<x>` cuyo audience-mapper fija el
        # `aud` destino — mismo patrón que el canje agente→MCP del gateway ([018]). Convención del
        # realm: manubank-core-tarjetas → aud-core-tarjetas, manubank-core → aud-core, manubank-vault
        # → aud-vault. Se concatena con el scope de la capacidad (p. ej. core:tarjetas:leer).
        aud_scope = "aud-" + audience.removeprefix("manubank-")
        datos = {
            "grant_type": GRANT_TOKEN_EXCHANGE,
            "client_id": self._client_id,
            "subject_token": subject_token,
            # Keycloak (Standard Token Exchange) EXIGE que el subject_token sea un access_token:
            # con `...token-type:jwt` responde 400 "subject_token supports access tokens only".
            # El subject es el token delegado que recibió el MCP (access_token), así que es correcto.
            "subject_token_type": TOKEN_TYPE_ACCESS,
            "requested_token_type": TOKEN_TYPE_ACCESS,
            "scope": f"{aud_scope} {scope}".strip(),
        }
        if self._client_secret:
            datos["client_secret"] = self._client_secret
        try:
            resp = self._post(datos)
            resp.raise_for_status()
            cuerpo = resp.json()
            access = cuerpo["access_token"]
            expires_in = int(cuerpo.get("expires_in", 60))
        except Exception as exc:  # red caída, 4xx/5xx, cuerpo inesperado ⇒ fail-closed
            raise TokenDelegadoNoDisponible(str(exc)) from exc
        self._cache[clave] = (str(access), ahora + expires_in)
        return str(access)

    def _post(self, datos: dict):
        if self._http is not None:
            return self._http.post(self._url, data=datos, timeout=self._timeout)
        import httpx

        return httpx.post(self._url, data=datos, timeout=self._timeout)


class ProveedorTokenDelegadoFake:
    """[018] Fake offline: emite un JWT **sin firmar** (HS256 con secreto ficticio) con los claims
    del canje — preserva `sub`/`conversacionId` del subject y pone `aud`/`scope`/`act`. Para tests y
    la ruta `MANUBANK_AUTH_FAKE=true`; el verificador de prueba lo decodifica sin verificar firma.
    """

    _SECRETO = "fake-delegado"

    def __init__(self, *, actor: str = "mcp", ttl_seg: int = 900) -> None:
        self._actor = actor
        self._ttl = ttl_seg

    def token(self, *, subject_token: str, audience: str, scope: str) -> str:
        import jwt

        sub_claims = jwt.decode(subject_token, options={"verify_signature": False})
        payload = {
            "sub": sub_claims.get("sub", "sub-fake"),
            "azp": sub_claims.get("azp", self._actor),
            "conversacionId": sub_claims.get("conversacionId", "conv-fake"),
            "aud": audience,
            "scope": scope,
            "act": {"sub": self._actor, "act": sub_claims.get("act")},
        }
        return jwt.encode(payload, self._SECRETO, algorithm="HS256")
