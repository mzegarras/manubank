"""Cliente de autorización step-up por Device Authorization Grant (`[019]`, research D4/D5).

El pago exige una **autorización fuerte fuera de banda**: el cliente aprueba **monto y beneficiario**
en el navegador contra el authorization server (Keycloak, expuesto). Se usa el **Device Authorization
Grant (RFC 8628)** con `authorization_details` (RAR, RFC 9396) que liga la aprobación a *esta*
transferencia. El MCP se entera de la aprobación por **polling saliente** al token endpoint: **no hay
callback entrante** (Principio X intacto, el MCP no expone puerto de host).

Simétrico al patrón core/tokenización (Protocol + Http real + Fake):
- `AutorizacionStepUp`: Protocolo que consume el handler de `confirmar_pago`.
- `AutorizacionStepUpHttp`: implementación real contra Keycloak (device-authorization + token poll).
- `AutorizacionStepUpFake`: en memoria, controlable en pruebas (pendiente/aprobado/rechazado/expirado).
- `AutorizacionNoDisponible`: caída del AS ⇒ el handler lo mapea a `error_origen` (nunca ejecuta).

El `device_code` y el `token_transaccion` son de **uso interno** del MCP; nunca salen al agente. La
`url` (verification_uri_complete) la consume el **cliente**, no el LLM.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Protocol


class AutorizacionNoDisponible(Exception):
    """El authorization server no respondió o devolvió un error ⇒ `error_origen` en el MCP."""


class EstadoAutorizacion(str, Enum):
    pendiente = "pendiente"  # authorization_pending del AS (el usuario aún no aprobó)
    aprobado = "aprobado"  # el AS aprobó; hay token de transacción
    rechazado = "rechazado"  # access_denied del AS
    expirado = "expirado"  # expired_token del AS


@dataclass(frozen=True)
class AutorizacionIniciada:
    """Resultado de iniciar el Device Grant. `url` la ve el cliente; `device_code` es interno."""

    url: str  # verification_uri_complete (HTTPS, dominio del banco)
    device_code: str


@dataclass(frozen=True)
class ResultadoAutorizacion:
    """Estado del *polling*. `token_transaccion` solo viene cuando `estado` es `aprobado`."""

    estado: EstadoAutorizacion
    token_transaccion: str | None = None


class AutorizacionStepUp(Protocol):
    def iniciar(
        self,
        *,
        jwt_usuario: str | None,
        importe: Decimal,
        moneda: str,
        beneficiario_masked: str,
    ) -> AutorizacionIniciada:
        """Inicia el Device Grant ligando monto+beneficiario (RAR); devuelve la URL + el device_code."""
        ...

    def sondear(self, *, jwt_usuario: str | None, device_code: str) -> ResultadoAutorizacion:
        """Sondea el token endpoint del AS para ese device_code (polling saliente)."""
        ...


class AutorizacionStepUpHttp:
    """Device Grant real contra Keycloak (device-authorization + token poll). Sin callback entrante."""

    def __init__(
        self, base_url: str, *, client_id: str | None = None, timeout: float = 5.0
    ) -> None:
        self._base = base_url.rstrip("/")
        self._client_id = client_id
        self._timeout = timeout

    def iniciar(
        self,
        *,
        jwt_usuario: str | None,
        importe: Decimal,
        moneda: str,
        beneficiario_masked: str,
    ) -> AutorizacionIniciada:
        import json

        import httpx

        # RFC 9396: authorization_details liga la aprobación a esta transferencia (monto+beneficiario).
        detalles = json.dumps(
            [
                {
                    "type": "payment_initiation",
                    "instructedAmount": {"amount": str(importe), "currency": moneda},
                    "creditorAccount": {"masked": beneficiario_masked},
                }
            ]
        )
        try:
            resp = httpx.post(
                f"{self._base}/protocol/openid-connect/auth/device",
                data={
                    "client_id": self._client_id or "",
                    "scope": "openid",
                    "authorization_details": detalles,
                },
                timeout=self._timeout,
            )
            resp.raise_for_status()
            datos = resp.json()
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise AutorizacionNoDisponible(str(exc)) from exc
        url = datos.get("verification_uri_complete") or datos.get("verification_uri")
        if not url or "device_code" not in datos:
            raise AutorizacionNoDisponible("respuesta de device-authorization incompleta")
        return AutorizacionIniciada(url=url, device_code=datos["device_code"])

    def sondear(self, *, jwt_usuario: str | None, device_code: str) -> ResultadoAutorizacion:
        import httpx

        try:
            resp = httpx.post(
                f"{self._base}/protocol/openid-connect/token",
                data={
                    "client_id": self._client_id or "",
                    "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                    "device_code": device_code,
                },
                timeout=self._timeout,
            )
            datos = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise AutorizacionNoDisponible(str(exc)) from exc
        if resp.status_code == 200 and datos.get("access_token"):
            return ResultadoAutorizacion(
                estado=EstadoAutorizacion.aprobado, token_transaccion=datos["access_token"]
            )
        error = datos.get("error")
        if error == "authorization_pending" or error == "slow_down":
            return ResultadoAutorizacion(estado=EstadoAutorizacion.pendiente)
        if error == "access_denied":
            return ResultadoAutorizacion(estado=EstadoAutorizacion.rechazado)
        if error == "expired_token":
            return ResultadoAutorizacion(estado=EstadoAutorizacion.expirado)
        # Cualquier otro error del AS = servicio no disponible (no se asume aprobación).
        raise AutorizacionNoDisponible(str(error or resp.status_code))


@dataclass
class AutorizacionStepUpFake:
    """Device Grant en memoria para pruebas/demo. Controla la aprobación de forma determinista.

    Por device_code guarda un estado; `iniciar` lo deja `pendiente`. Los tests (y el AS fake del demo)
    transicionan con `aprobar`/`rechazar`/`expirar`. `url_base` produce una `verification_uri_complete`
    HTTPS de un dominio permitido.
    """

    url_base: str = "https://auth.manubank.test/device"
    client_id: str = "mcp-cuentas"
    _estados: dict[str, EstadoAutorizacion] = field(default_factory=dict)
    _contador: int = 0
    # Si se fija, iniciar() deja los nuevos device_code directamente en este estado (demo auto-aprobado).
    estado_inicial: EstadoAutorizacion = EstadoAutorizacion.pendiente
    ultimo_device_code: str | None = (
        None  # para que las pruebas transicionen sin rastrear el código
    )

    def iniciar(
        self,
        *,
        jwt_usuario: str | None,
        importe: Decimal,
        moneda: str,
        beneficiario_masked: str,
    ) -> AutorizacionIniciada:
        self._contador += 1
        device_code = f"dev_{self._contador}"
        self._estados[device_code] = self.estado_inicial
        self.ultimo_device_code = device_code
        return AutorizacionIniciada(
            url=f"{self.url_base}?user_code={device_code}", device_code=device_code
        )

    def sondear(self, *, jwt_usuario: str | None, device_code: str) -> ResultadoAutorizacion:
        estado = self._estados.get(device_code, EstadoAutorizacion.pendiente)
        if estado == EstadoAutorizacion.aprobado:
            return ResultadoAutorizacion(estado=estado, token_transaccion=f"txtok_{device_code}")
        return ResultadoAutorizacion(estado=estado)

    # ---- control de pruebas / AS fake del demo ----
    def aprobar(self, device_code: str) -> None:
        self._estados[device_code] = EstadoAutorizacion.aprobado

    def rechazar(self, device_code: str) -> None:
        self._estados[device_code] = EstadoAutorizacion.rechazado

    def expirar(self, device_code: str) -> None:
        self._estados[device_code] = EstadoAutorizacion.expirado
