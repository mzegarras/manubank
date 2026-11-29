"""Tipos de datos del módulo de cuentas (T013).

Campos y restricciones según specs/001-consulta-cuentas/data-model.md.

⚠️ SEC-001 (ver WARNING.MD): en esta iteración `ResumenCuenta` expone `numero_cuenta`
EN CLARO (sin tokenizar ni enmascarar). La invariante de no exposición de PII queda
suspendida hasta integrar el servicio de tokenización.
"""

from __future__ import annotations

from decimal import Decimal
from enum import Enum

from pydantic import BaseModel


class TipoCuenta(str, Enum):
    ahorros = "ahorros"
    corriente = "corriente"


class EstadoCuenta(str, Enum):
    activa = "activa"
    bloqueada = "bloqueada"
    inactiva = "inactiva"
    cerrada = "cerrada"


class Cuenta(BaseModel):
    """Vista interna del MCP (viene del core). NO sale del MCP tal cual."""

    numero_cuenta: str  # número completo — SENSIBLE
    tipo: TipoCuenta
    moneda: str  # ISO 4217, p. ej. "PEN", "USD"
    saldo_disponible: Decimal
    estado: EstadoCuenta


class ResumenCuenta(BaseModel):
    """Vista expuesta al agente/LLM.

    data-model.md → ResumenCuenta. SEC-001: `numero_cuenta` viaja EN CLARO; no hay
    `referencia` (token) ni `numero_enmascarado` en esta iteración.
    """

    numero_cuenta: str  # SEC-001: EN CLARO
    tipo: TipoCuenta
    moneda: str
    saldo_disponible: Decimal
    estado: EstadoCuenta

    @classmethod
    def desde_cuenta(cls, cuenta: Cuenta) -> ResumenCuenta:
        # SEC-001: copia directa, sin enmascarar. Al remediar, aquí se tokeniza/enmascara.
        return cls(
            numero_cuenta=cuenta.numero_cuenta,
            tipo=cuenta.tipo,
            moneda=cuenta.moneda,
            saldo_disponible=cuenta.saldo_disponible,
            estado=cuenta.estado,
        )
