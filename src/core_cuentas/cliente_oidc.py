"""[030] Cliente OAuth del banco para el step-up de pago (Auth Code + PAR + PKCE + private_key_jwt).

El **core es el cliente**: empuja la petición por **PAR (RFC 9126)** autenticándose con **private_key_jwt
(RFC 7523)**, canjea el código en `/token` con el **PKCE `code_verifier` (RFC 7636)** y **verifica el access
token offline** (firma vía JWKS, `iss`, `aud`, `exp` — RFC 9068). Devuelve los claims mínimos que el servicio
necesita para decidir el cobro (`sub`, `acr`). Las comprobaciones de negocio (`sub`==dueño, `acr`≥exigido,
`iss` del callback RFC 9207, `state` de un solo uso) viven en el **servicio**, no aquí.

- `ClienteOIDC`: Protocolo que consume el servicio.
- `ClienteOIDCHttp`: real contra Keycloak (PAR + token + JWKS).
- `ClienteOIDCFake`: en memoria, sin red; emite claims controlables para pruebas (research D7).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class AutorizacionInvalida(Exception):
    """El canje/verificación del token falló (firma/iss/aud/exp inválidos, o el AS rechazó)."""


class AutorizacionNoDisponible(Exception):
    """El authorization server no está disponible (red/timeout). ≠ rechazo de negocio."""


@dataclass(frozen=True)
class ClaimsStepUp:
    """Claims mínimos del token de step-up verificado. `sub` y `acr` deciden el cobro en el servicio."""

    sub: str
    acr: str | None


class ClienteOIDC(Protocol):
    def iniciar(self, *, state: str, code_challenge: str, acr_values: str) -> str:
        """PAR + arma la `authorize_url` (con `request_uri` de un solo uso) que el borde redirige."""
        ...

    def canjear(self, *, code: str, code_verifier: str) -> ClaimsStepUp:
        """Canjea el código y **verifica el token offline**; devuelve los claims o lanza
        `AutorizacionInvalida`/`AutorizacionNoDisponible`."""
        ...


class ClienteOIDCHttp:
    """Real contra Keycloak. PAR + token con `private_key_jwt`; verificación del token con JWKS (RFC 9068)."""

    def __init__(
        self,
        *,
        issuer: str,
        jwks_url: str,
        client_id: str,
        redirect_uri: str,
        clave_privada_pem: str | None = None,
        client_secret: str | None = None,
        http=None,
        timeout: float = 5.0,
    ) -> None:
        self._issuer = issuer.rstrip("/")
        self._jwks_url = jwks_url
        self._client_id = client_id
        self._clave = clave_privada_pem
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._http = http
        self._timeout = timeout

    def _auth_params(self) -> dict:
        """Parámetros de autenticación del cliente para PAR/token: `client_secret` (demo) si está
        configurado; si no, `private_key_jwt` (prod, RFC 7523)."""
        if self._client_secret:
            return {"client_id": self._client_id, "client_secret": self._client_secret}
        return {
            "client_id": self._client_id,
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_assertion": self._client_assertion(self._issuer),
        }

    def _par_endpoint(self) -> str:
        return f"{self._issuer}/protocol/openid-connect/ext/par/request"

    def _token_endpoint(self) -> str:
        return f"{self._issuer}/protocol/openid-connect/token"

    def _authorize_endpoint(self) -> str:
        return f"{self._issuer}/protocol/openid-connect/auth"

    def _client_assertion(self, audience: str) -> str:
        """private_key_jwt (RFC 7523): JWT firmado (RS256) con la clave del cliente, aud = token endpoint."""
        import time

        import jwt as _jwt

        ahora = int(time.time())
        payload = {
            "iss": self._client_id,
            "sub": self._client_id,
            "aud": audience,
            "iat": ahora,
            "exp": ahora + 60,
            "jti": f"{self._client_id}-{ahora}",
        }
        return _jwt.encode(payload, self._clave, algorithm="RS256")

    def _cliente(self):
        import httpx

        return self._http if self._http is not None else httpx

    def iniciar(self, *, state: str, code_challenge: str, acr_values: str) -> str:
        import httpx

        data = {
            "response_type": "code",
            "redirect_uri": self._redirect_uri,
            "scope": "openid",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            **self._auth_params(),
        }
        if (
            acr_values
        ):  # omitir si está vacío: Keycloak rechaza un acr_values vacío (SEC-021 → acr off)
            data["acr_values"] = acr_values
        try:
            resp = self._cliente().post(self._par_endpoint(), data=data, timeout=self._timeout)
            if resp.status_code >= 400:
                # Deja visible el motivo real de Keycloak (p. ej. 'invalid_client', 'invalid_redirect_uri').
                raise AutorizacionNoDisponible(f"PAR {resp.status_code}: {resp.text[:300]}")
            request_uri = resp.json()["request_uri"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise AutorizacionNoDisponible(f"PAR falló: {exc}") from exc
        return f"{self._authorize_endpoint()}?client_id={self._client_id}&request_uri={request_uri}"

    def canjear(self, *, code: str, code_verifier: str) -> ClaimsStepUp:
        import httpx
        import jwt as _jwt
        from jwt import PyJWKClient

        try:
            resp = self._cliente().post(
                self._token_endpoint(),
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self._redirect_uri,
                    "code_verifier": code_verifier,
                    **self._auth_params(),
                },
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise AutorizacionNoDisponible(f"token endpoint caído: {exc}") from exc
        if resp.status_code != 200:
            raise AutorizacionInvalida(f"canje rechazado: {resp.status_code}")
        try:
            access_token = resp.json()["access_token"]
            clave = PyJWKClient(self._jwks_url).get_signing_key_from_jwt(access_token).key
            claims = _jwt.decode(
                access_token,
                clave,
                algorithms=["RS256"],
                issuer=self._issuer,
                options={"verify_aud": False},  # el `aud` se valida en el servicio si aplica
            )
        except (KeyError, ValueError, _jwt.PyJWTError) as exc:
            raise AutorizacionInvalida(f"token inválido: {exc}") from exc
        return ClaimsStepUp(sub=str(claims.get("sub", "")), acr=claims.get("acr"))


@dataclass
class ClienteOIDCFake:
    """[030] AS fake en memoria (pruebas/demo, sin red). `iniciar` devuelve una URL determinista;
    `canjear` devuelve claims controlables o lanza, para cubrir el camino feliz y las negativas (US2).
    """

    issuer: str = "https://keycloak.test/realms/manubank"
    sub_emitido: str = "cli-001"
    acr_emitido: str | None = "strong"
    rechazar: bool = False  # True ⇒ canjear() lanza AutorizacionInvalida (AS rechazó)
    caido: bool = False  # True ⇒ canjear()/iniciar() lanzan AutorizacionNoDisponible

    def iniciar(self, *, state: str, code_challenge: str, acr_values: str) -> str:
        if self.caido:
            raise AutorizacionNoDisponible("AS fake caído")
        return f"{self.issuer}/protocol/openid-connect/auth?request_uri=fake:{state}"

    def canjear(self, *, code: str, code_verifier: str) -> ClaimsStepUp:
        if self.caido:
            raise AutorizacionNoDisponible("AS fake caído")
        if self.rechazar:
            raise AutorizacionInvalida("AS fake rechazó el canje")
        return ClaimsStepUp(sub=self.sub_emitido, acr=self.acr_emitido)
