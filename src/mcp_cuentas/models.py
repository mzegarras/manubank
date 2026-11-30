"""Tipos de datos del módulo de cuentas (T013; movimientos en [004]).

Campos y restricciones según specs/001-consulta-cuentas/data-model.md y
specs/004-consulta-movimientos/data-model.md.

⚠️ SEC-001 (ver WARNING.MD): en esta iteración `ResumenCuenta` expone `numero_cuenta`
EN CLARO (sin tokenizar ni enmascarar). La invariante de no exposición de PII queda
suspendida hasta integrar el servicio de tokenización.

⚠️ SEC-004 (ver WARNING.MD): `ResumenMovimientoCuenta` expone la referencia del producto y la
`glosa` EN CLARO. La glosa, además, es texto no confiable del origen (vector de inyección TM9).
"""

from __future__ import annotations

from datetime import datetime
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


class MovimientoCuenta(BaseModel):
    """Vista interna del MCP (viene del core). NO sale del MCP tal cual. [004]"""

    numero_cuenta: str  # referencia del producto — SENSIBLE
    fecha_hora: datetime  # momento del movimiento (se expone separado en fecha + hora)
    glosa: str  # descripción/concepto — SENSIBLE (SEC-004; texto no confiable, TM9)
    moneda: str  # ISO 4217, p. ej. "PEN", "USD"
    importe: Decimal  # con signo: negativo = cargo/débito, positivo = abono/crédito
    saldo: Decimal  # saldo resultante tras el movimiento


class ResumenMovimientoCuenta(BaseModel):
    """Vista expuesta al agente/LLM. [004]

    data-model.md → ResumenMovimientoCuenta. SEC-004: `numero_cuenta` y `glosa` viajan EN CLARO;
    no hay token opaco ni enmascarado en esta iteración.
    """

    numero_cuenta: str  # SEC-004: EN CLARO
    fecha: str  # YYYY-MM-DD
    hora: str  # HH:MM
    glosa: str  # SEC-004: EN CLARO
    moneda: str
    importe: Decimal  # signo = cargo/abono (sin transformar)
    saldo: Decimal  # saldo resultante

    @classmethod
    def desde_movimiento(cls, mov: MovimientoCuenta) -> ResumenMovimientoCuenta:
        # SEC-004: copia directa; solo se separan fecha y hora. Al remediar, aquí se
        # tokeniza/enmascara la referencia y se sanea la glosa.
        return cls(
            numero_cuenta=mov.numero_cuenta,
            fecha=mov.fecha_hora.strftime("%Y-%m-%d"),
            hora=mov.fecha_hora.strftime("%H:%M"),
            glosa=mov.glosa,
            moneda=mov.moneda,
            importe=mov.importe,
            saldo=mov.saldo,
        )
