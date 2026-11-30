"""Tipos de datos del módulo de tarjetas (T011, T024).

Campos y restricciones según specs/003-mcp-tarjetas/data-model.md.

⚠️ SEC-003 (ver WARNING.MD): en esta iteración `ResumenTarjeta` expone `numero_tarjeta`
(PAN) EN CLARO (sin tokenizar ni enmascarar). La invariante de no exposición de PII queda
suspendida hasta integrar el servicio de tokenización.

Los flags `compras_internet` / `compras_extranjero` son tri-estado `bool | None`:
True = habilitado, False = deshabilitado, None = no informado por el origen ("no disponible").
NO son datos sensibles.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel


class TipoTarjeta(str, Enum):
    credito = "credito"
    debito = "debito"


class EstadoTarjeta(str, Enum):
    activa = "activa"
    bloqueada = "bloqueada"
    vencida = "vencida"
    cancelada = "cancelada"


class Tarjeta(BaseModel):
    """Vista interna del MCP (viene del core). NO sale del MCP tal cual."""

    numero_tarjeta: str  # PAN completo — SENSIBLE
    tipo: TipoTarjeta
    marca: str  # red/marca: "visa", "mastercard", "amex", ...
    moneda: str  # ISO 4217, p. ej. "PEN", "USD"
    estado: EstadoTarjeta
    compras_internet: bool | None  # tri-estado (None = no disponible)
    compras_extranjero: bool | None  # tri-estado (None = no disponible)


class ResumenTarjeta(BaseModel):
    """Vista expuesta al agente/LLM.

    data-model.md → ResumenTarjeta. SEC-003: `numero_tarjeta` viaja EN CLARO; no hay
    `referencia` (token) ni `numero_enmascarado` en esta iteración. Los flags NO son sensibles.
    """

    numero_tarjeta: str  # SEC-003: EN CLARO
    tipo: TipoTarjeta
    marca: str
    moneda: str
    estado: EstadoTarjeta
    compras_internet: bool | None
    compras_extranjero: bool | None

    @classmethod
    def desde_tarjeta(cls, tarjeta: Tarjeta) -> ResumenTarjeta:
        # SEC-003: copia directa, sin enmascarar. Al remediar, aquí se tokeniza/enmascara el PAN.
        # Los flags se copian tal cual, respetando el tri-estado (nunca se asume un default).
        return cls(
            numero_tarjeta=tarjeta.numero_tarjeta,
            tipo=tarjeta.tipo,
            marca=tarjeta.marca,
            moneda=tarjeta.moneda,
            estado=tarjeta.estado,
            compras_internet=tarjeta.compras_internet,
            compras_extranjero=tarjeta.compras_extranjero,
        )


class MovimientoTarjeta(BaseModel):
    """Vista interna del MCP (viene del core). NO sale del MCP tal cual. [004]"""

    numero_tarjeta: str  # referencia del producto (PAN) — SENSIBLE
    fecha_hora: datetime  # momento del movimiento (se expone separado en fecha + hora)
    glosa: str  # descripción/concepto — SENSIBLE (SEC-004; texto no confiable, TM9)
    moneda: str  # ISO 4217, p. ej. "PEN", "USD"
    importe: Decimal  # con signo: negativo = cargo/consumo, positivo = abono/pago
    saldo: Decimal  # saldo resultante tras el movimiento


class ResumenMovimientoTarjeta(BaseModel):
    """Vista expuesta al agente/LLM. [004]

    data-model.md → ResumenMovimientoTarjeta. SEC-004: `numero_tarjeta` y `glosa` viajan EN CLARO.
    """

    numero_tarjeta: str  # SEC-004: EN CLARO
    fecha: str  # YYYY-MM-DD
    hora: str  # HH:MM
    glosa: str  # SEC-004: EN CLARO
    moneda: str
    importe: Decimal  # signo = cargo/abono (sin transformar)
    saldo: Decimal  # saldo resultante

    @classmethod
    def desde_movimiento(cls, mov: MovimientoTarjeta) -> ResumenMovimientoTarjeta:
        # SEC-004: copia directa; solo se separan fecha y hora. Al remediar, aquí se
        # tokeniza/enmascara la referencia (PAN) y se sanea la glosa.
        return cls(
            numero_tarjeta=mov.numero_tarjeta,
            fecha=mov.fecha_hora.strftime("%Y-%m-%d"),
            hora=mov.fecha_hora.strftime("%H:%M"),
            glosa=mov.glosa,
            moneda=mov.moneda,
            importe=mov.importe,
            saldo=mov.saldo,
        )
