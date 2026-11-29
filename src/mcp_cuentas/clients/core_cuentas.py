"""Cliente del core bancario (T014).

Obtiene las cuentas del cliente autenticado usando el JWT del usuario (pertenencia
aguas arriba, Principio III / INV-M2). La identidad NUNCA se recibe por parámetro: el
core resuelve el `sub` a partir del JWT que se le reenvía.

Incluye una implementación en memoria (`CoreCuentasFake`) para entorno de prueba y
demo, y una HTTP (`CoreCuentasHttp`) para el core real.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol

import httpx

from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta


class CoreNoDisponible(Exception):
    """El core no respondió o devolvió un error — se traduce a `error_origen`."""


class CoreCuentasClient(Protocol):
    def cuentas_del_usuario(self, *, jwt_usuario: str, tipo: TipoCuenta | None = None) -> list[Cuenta]:
        ...


class CoreCuentasHttp:
    """Implementación real: llama al core por red privada con el JWT del usuario."""

    def __init__(self, base_url: str, *, timeout: float = 5.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def cuentas_del_usuario(self, *, jwt_usuario: str, tipo: TipoCuenta | None = None) -> list[Cuenta]:
        try:
            # El JWT identifica al usuario; el core devuelve SOLO sus cuentas.
            resp = httpx.get(
                f"{self._base_url}/cuentas",
                headers={"Authorization": f"Bearer {jwt_usuario}"},
                params={"tipo": tipo.value} if tipo else None,
                timeout=self._timeout,
            )
            resp.raise_for_status()
            datos = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc
        return [Cuenta.model_validate(c) for c in datos]


class CoreCuentasFake:
    """Core en memoria para pruebas/demo. Particiona por `sub` del JWT (sin verificar firma)."""

    def __init__(self, cuentas_por_sub: dict[str, list[Cuenta]] | None = None) -> None:
        self._datos = cuentas_por_sub if cuentas_por_sub is not None else _datos_demo()

    def cuentas_del_usuario(self, *, jwt_usuario: str, tipo: TipoCuenta | None = None) -> list[Cuenta]:
        import jwt as _jwt

        try:
            claims = _jwt.decode(jwt_usuario, options={"verify_signature": False})
        except _jwt.PyJWTError as exc:
            raise CoreNoDisponible("JWT ilegible en el core fake") from exc
        cuentas = list(self._datos.get(str(claims.get("sub")), []))
        if tipo is not None:
            cuentas = [c for c in cuentas if c.tipo == tipo]
        return cuentas


def _datos_demo() -> dict[str, list[Cuenta]]:
    """Clientes de prueba con cuentas conocidas (para quickstart E1/E3/E5)."""
    return {
        "cli-001": [
            Cuenta(
                numero_cuenta="0011-2233-4455-1234",
                tipo=TipoCuenta.ahorros,
                moneda="PEN",
                saldo_disponible=Decimal("1530.75"),
                estado=EstadoCuenta.activa,
            ),
            Cuenta(
                numero_cuenta="0011-2233-4455-9876",
                tipo=TipoCuenta.corriente,
                moneda="USD",
                saldo_disponible=Decimal("240.00"),
                estado=EstadoCuenta.activa,
            ),
        ],
        # cli-002: cliente sin cuentas (escenario E5 → sin_cuentas)
        "cli-002": [],
    }
