"""Cliente del core bancario (T014).

Obtiene las cuentas del cliente autenticado usando el JWT del usuario (pertenencia
aguas arriba, Principio III / INV-M2). La identidad NUNCA se recibe por parámetro: el
core resuelve el `sub` a partir del JWT que se le reenvía.

Incluye una implementación en memoria (`CoreCuentasFake`) para entorno de prueba y
demo, y una HTTP (`CoreCuentasHttp`) para el core real.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Protocol

import httpx

from src.mcp_cuentas.models import Cuenta, EstadoCuenta, MovimientoCuenta, TipoCuenta


class CoreNoDisponible(Exception):
    """El core no respondió o devolvió un error — se traduce a `error_origen`."""


class CoreCuentasClient(Protocol):
    def cuentas_del_usuario(
        self, *, jwt_usuario: str, tipo: TipoCuenta | None = None
    ) -> list[Cuenta]: ...

    def movimientos_de_cuenta(
        self, *, jwt_usuario: str, anio: int, mes: int, tipo: TipoCuenta | None = None
    ) -> list[MovimientoCuenta]: ...


class CoreCuentasHttp:
    """Implementación real: llama al core por red privada con el JWT del usuario."""

    def __init__(self, base_url: str, *, timeout: float = 5.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def cuentas_del_usuario(
        self, *, jwt_usuario: str, tipo: TipoCuenta | None = None
    ) -> list[Cuenta]:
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

    def movimientos_de_cuenta(
        self, *, jwt_usuario: str, anio: int, mes: int, tipo: TipoCuenta | None = None
    ) -> list[MovimientoCuenta]:
        try:
            # El JWT identifica al usuario; el core devuelve SOLO los movimientos de sus cuentas.
            resp = httpx.get(
                f"{self._base_url}/cuentas/movimientos",
                headers={"Authorization": f"Bearer {jwt_usuario}"},
                params={"anio": anio, "mes": mes, **({"tipo": tipo.value} if tipo else {})},
                timeout=self._timeout,
            )
            resp.raise_for_status()
            datos = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc
        return [MovimientoCuenta.model_validate(m) for m in datos]


class CoreCuentasFake:
    """Core en memoria para pruebas/demo. Particiona por `sub` del JWT (sin verificar firma)."""

    def __init__(
        self,
        cuentas_por_sub: dict[str, list[Cuenta]] | None = None,
        movimientos_por_sub: dict[str, list[MovimientoCuenta]] | None = None,
    ) -> None:
        self._datos = cuentas_por_sub if cuentas_por_sub is not None else _datos_demo()
        self._movimientos = (
            movimientos_por_sub if movimientos_por_sub is not None else _movimientos_demo()
        )

    def cuentas_del_usuario(
        self, *, jwt_usuario: str, tipo: TipoCuenta | None = None
    ) -> list[Cuenta]:
        claims = self._claims(jwt_usuario)
        cuentas = list(self._datos.get(str(claims.get("sub")), []))
        if tipo is not None:
            cuentas = [c for c in cuentas if c.tipo == tipo]
        return cuentas

    def movimientos_de_cuenta(
        self, *, jwt_usuario: str, anio: int, mes: int, tipo: TipoCuenta | None = None
    ) -> list[MovimientoCuenta]:
        claims = self._claims(jwt_usuario)
        sub = str(claims.get("sub"))
        movs = [
            m
            for m in self._movimientos.get(sub, [])
            if m.fecha_hora.year == anio and m.fecha_hora.month == mes
        ]
        if tipo is not None:
            # El filtro por tipo se resuelve cruzando con las cuentas del cliente (pertenencia):
            # solo movimientos de cuentas cuyo tipo coincide.
            numeros = {c.numero_cuenta for c in self._datos.get(sub, []) if c.tipo == tipo}
            movs = [m for m in movs if m.numero_cuenta in numeros]
        return movs

    @staticmethod
    def _claims(jwt_usuario: str) -> dict:
        import jwt as _jwt

        try:
            return _jwt.decode(jwt_usuario, options={"verify_signature": False})
        except _jwt.PyJWTError as exc:
            raise CoreNoDisponible("JWT ilegible en el core fake") from exc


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


def _movimientos_demo() -> dict[str, list[MovimientoCuenta]]:
    """Movimientos de prueba por `sub` (para quickstart E1/E5). [004]

    cli-001 tiene movimientos en el mes actual de las pruebas (2026-11) sobre su cuenta de
    ahorros. Otros meses quedan vacíos (p. ej. 2026-09 → `sin_movimientos`). Los movimientos de
    meses previos (2026-10) se añaden en la historia US3 (T029).
    """
    ahorros = "0011-2233-4455-1234"  # cuenta de ahorros de cli-001 (ver _datos_demo)
    return {
        "cli-001": [
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 3, 9, 41),
                glosa="Supermercado Metro Lima",
                moneda="PEN",
                importe=Decimal("-120.50"),  # cargo
                saldo=Decimal("1410.25"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 15, 14, 5),
                glosa="Abono de haberes noviembre",
                moneda="PEN",
                importe=Decimal("1800.00"),  # abono
                saldo=Decimal("3210.25"),
            ),
            # Mes previo (2026-10) para la consulta de meses previos (US3 / E4).
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 10, 20, 11, 0),
                glosa="Pago servicio de luz (octubre)",
                moneda="PEN",
                importe=Decimal("-85.30"),
                saldo=Decimal("1530.75"),
            ),
        ],
        # cli-002: sin movimientos
        "cli-002": [],
    }
