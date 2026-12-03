"""Adquisición de token de aplicación por client-credentials (`[017]`, research.md D8).

Cada componente (agente, MCPs) obtiene su **token de servicio** del authorization server (Keycloak)
con su propia identidad (client-credentials) y lo presenta aguas abajo en `Authorization: Bearer`
(NUNCA el JWT de usuario, Principio IV / FR-010). El token se **cachea** hasta poco antes de su
expiración y se **renueva** de forma esporádica (no por petición).

**Fail-closed** (FR-011b): si el authorization server no responde y no hay token vigente, se lanza
`TokenServicioNoDisponible`; el egress del componente debe fallar de forma segura (nunca proceder
sin token ni degradar a "anónimo").

`http`/`ahora` son inyectables para pruebas deterministas sin red.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime


class TokenServicioNoDisponible(Exception):
    """No se pudo obtener/renovar el token de aplicación ⇒ el egress falla seguro (fail-closed)."""


class ProveedorTokenServicio:
    """Proveedor de token de servicio con cacheo y renovación por expiración."""

    def __init__(
        self,
        *,
        token_url: str,
        client_id: str,
        client_secret: str | None,
        margen_seg: int = 30,
        timeout: float = 5.0,
        http=None,
        ahora: Callable[[], datetime] | None = None,
    ) -> None:
        self._token_url = token_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._margen_seg = margen_seg
        self._timeout = timeout
        self._http = http  # objeto con .post(...)->resp estilo httpx; None ⇒ httpx perezoso
        self._ahora = ahora or (lambda: datetime.now(UTC))
        self._token: str | None = None
        self._expira_en: float = 0.0  # epoch seg

    def token(self) -> str:
        """Devuelve un access_token vigente (cacheado); renueva si quedan < `margen_seg` para `exp`."""
        ahora = self._ahora().timestamp()
        if self._token is not None and ahora < (self._expira_en - self._margen_seg):
            return self._token
        return self._renovar(ahora)

    def _renovar(self, ahora: float) -> str:
        datos = {"grant_type": "client_credentials", "client_id": self._client_id}
        if self._client_secret:
            datos["client_secret"] = self._client_secret
        try:
            resp = self._post(datos)
            resp.raise_for_status()
            cuerpo = resp.json()
            access = cuerpo["access_token"]
            expires_in = int(cuerpo.get("expires_in", 60))
        except Exception as exc:  # red caída, 4xx/5xx, cuerpo inesperado ⇒ fail-closed
            if self._token is not None and ahora < self._expira_en:
                return self._token  # aún hay uno vigente: úsalo antes de fallar
            raise TokenServicioNoDisponible(str(exc)) from exc
        self._token = str(access)
        self._expira_en = ahora + expires_in
        return self._token

    def _post(self, datos: dict):
        if self._http is not None:
            return self._http.post(self._token_url, data=datos, timeout=self._timeout)
        import httpx

        return httpx.post(self._token_url, data=datos, timeout=self._timeout)
