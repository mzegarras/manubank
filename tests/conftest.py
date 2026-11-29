"""Utilidades compartidas de prueba: emisión de JWT y dobles del MCP/core."""

from __future__ import annotations

from decimal import Decimal

import jwt
import pytest

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.handlers.consultar_cuentas import consultar_cuentas
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from src.mcp_tarjetas.clients.core_tarjetas import CoreTarjetasFake
from src.mcp_tarjetas.handlers.consultar_tarjetas import consultar_tarjetas
from src.mcp_tarjetas.models import EstadoTarjeta, Tarjeta, TipoTarjeta

TS = "2026-11-28T12:00:00+00:00"  # timestamp fijo para auditoría determinista


def emitir_jwt(sub: str, *, azp: str = "app-agente", conversacion_id: str = "conv-1") -> str:
    """Emite un JWT de prueba con la terna firmada (sin secreto → modo prueba)."""
    return jwt.encode(
        {"sub": sub, "azp": azp, "conversacionId": conversacion_id},
        "clave-de-prueba",
        algorithm="HS256",
    )


@pytest.fixture
def core_demo() -> CoreCuentasFake:
    return CoreCuentasFake(
        {
            "cli-001": [
                Cuenta(
                    numero_cuenta="0011-2233-4455-1234",
                    tipo=TipoCuenta.ahorros,
                    moneda="PEN",
                    saldo_disponible=Decimal("1530.75"),
                    estado=EstadoCuenta.activa,
                ),
            ],
            "cli-002": [],  # cliente sin cuentas
        }
    )


class McpClientFake:
    """Doble del MCP de Cuentas: ejecuta el handler real con un core en memoria."""

    def __init__(self, core: CoreCuentasFake) -> None:
        self._core = core

    def consultar_cuentas(self, *, jwt_usuario: str | None, tipo: str | None) -> dict:
        respuesta = consultar_cuentas(
            jwt_usuario=jwt_usuario,
            tipo=TipoCuenta(tipo) if tipo else None,
            core=self._core,
            jwt_secret=None,  # modo prueba
            jwt_algoritmo="HS256",
            timestamp=TS,
        )
        return {
            "resultado": respuesta.resultado,
            "cuentas": [c.model_dump(mode="json") for c in respuesta.cuentas],
        }


@pytest.fixture
def core_demo_tarjetas() -> CoreTarjetasFake:
    """Tarjetas de prueba con flags variados (cubre E1/E3/E6)."""
    return CoreTarjetasFake(
        {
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
                    compras_extranjero=None,  # no informado → "no disponible"
                ),
            ],
            "cli-002": [],  # cliente sin tarjetas
        }
    )


class McpTarjetasClientFake:
    """Doble del MCP de Tarjetas: ejecuta el handler real con un core en memoria."""

    def __init__(self, core: CoreTarjetasFake) -> None:
        self._core = core

    def consultar_tarjetas(self, *, jwt_usuario: str | None, tipo: str | None) -> dict:
        respuesta = consultar_tarjetas(
            jwt_usuario=jwt_usuario,
            tipo=TipoTarjeta(tipo) if tipo else None,
            core=self._core,
            jwt_secret=None,  # modo prueba
            jwt_algoritmo="HS256",
            timestamp=TS,
        )
        return {
            "resultado": respuesta.resultado,
            "tarjetas": [t.model_dump(mode="json") for t in respuesta.tarjetas],
        }
