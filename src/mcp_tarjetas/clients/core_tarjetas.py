"""Cliente del core bancario para tarjetas (T012, T025).

Obtiene las tarjetas del cliente autenticado usando el JWT del usuario (pertenencia
aguas arriba, Principio III / INV-MT2). La identidad NUNCA se recibe por parámetro: el
core resuelve el `sub` a partir del JWT que se le reenvía.

Incluye una implementación en memoria (`CoreTarjetasFake`) para entorno de prueba y
demo, y una HTTP (`CoreTarjetasHttp`) para el core real.
"""

from __future__ import annotations

from typing import Protocol

import httpx

from src.mcp_tarjetas.models import EstadoTarjeta, Tarjeta, TipoTarjeta


class CoreNoDisponible(Exception):
    """El core no respondió o devolvió un error — se traduce a `error_origen`."""


class CoreTarjetasClient(Protocol):
    def tarjetas_del_usuario(
        self, *, jwt_usuario: str, tipo: TipoTarjeta | None = None
    ) -> list[Tarjeta]: ...


class CoreTarjetasHttp:
    """Implementación real: llama al core por red privada con el JWT del usuario."""

    def __init__(self, base_url: str, *, timeout: float = 5.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def tarjetas_del_usuario(
        self, *, jwt_usuario: str, tipo: TipoTarjeta | None = None
    ) -> list[Tarjeta]:
        try:
            # El JWT identifica al usuario; el core devuelve SOLO sus tarjetas.
            resp = httpx.get(
                f"{self._base_url}/tarjetas",
                headers={"Authorization": f"Bearer {jwt_usuario}"},
                params={"tipo": tipo.value} if tipo else None,
                timeout=self._timeout,
            )
            resp.raise_for_status()
            datos = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc
        return [Tarjeta.model_validate(t) for t in datos]


class CoreTarjetasFake:
    """Core en memoria para pruebas/demo. Particiona por `sub` del JWT (sin verificar firma)."""

    def __init__(self, tarjetas_por_sub: dict[str, list[Tarjeta]] | None = None) -> None:
        self._datos = tarjetas_por_sub if tarjetas_por_sub is not None else _datos_demo()

    def tarjetas_del_usuario(
        self, *, jwt_usuario: str, tipo: TipoTarjeta | None = None
    ) -> list[Tarjeta]:
        import jwt as _jwt

        try:
            claims = _jwt.decode(jwt_usuario, options={"verify_signature": False})
        except _jwt.PyJWTError as exc:
            raise CoreNoDisponible("JWT ilegible en el core fake") from exc
        tarjetas = list(self._datos.get(str(claims.get("sub")), []))
        if tipo is not None:
            tarjetas = [t for t in tarjetas if t.tipo == tipo]
        return tarjetas


def _datos_demo() -> dict[str, list[Tarjeta]]:
    """Clientes de prueba con tarjetas conocidas (para quickstart E1/E3/E4/E6).

    Flags variados a propósito (US2 / E3): internet=ON/extranjero=OFF, ambos OFF, y un flag
    None (no informado por el origen → "no disponible").
    """
    return {
        "cli-001": [
            Tarjeta(
                numero_tarjeta="4111-1111-1111-1234",
                tipo=TipoTarjeta.credito,
                marca="visa",
                moneda="PEN",
                estado=EstadoTarjeta.activa,
                compras_internet=True,
                compras_extranjero=False,
            ),
            Tarjeta(
                numero_tarjeta="5500-0000-0000-9876",
                tipo=TipoTarjeta.debito,
                marca="mastercard",
                moneda="USD",
                estado=EstadoTarjeta.activa,
                compras_internet=False,
                compras_extranjero=None,  # el origen no informa este flag → "no disponible"
            ),
        ],
        # cli-002: cliente sin tarjetas (escenario E6 → sin_tarjetas)
        "cli-002": [],
    }
