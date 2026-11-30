"""Tipos de datos del módulo de tarjetas (T011, T024).

Campos y restricciones según specs/003-mcp-tarjetas/data-model.md.

✅ SEC-003 CERRADA ([008]): `ResumenTarjeta` ya NO expone el PAN en claro; lleva una referencia
opaca (`id_ref`) y un número enmascarado (`masked`) producidos por el servicio de tokenización
(Principio III / FR-025). Los flags siguen sin ser sensibles.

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

    data-model.md → ResumenTarjeta §2.2 ([008]): en vez del PAN en claro lleva `id_ref` (referencia
    opaca) y `masked` (PAN enmascarado). Los flags NO son sensibles y se mantienen tri-estado.
    """

    id_ref: str  # referencia opaca del PAN (del vault)
    masked: str  # PAN enmascarado, p. ej. "**** ***** ***** 1234"
    tipo: TipoTarjeta
    marca: str
    moneda: str
    estado: EstadoTarjeta
    compras_internet: bool | None
    compras_extranjero: bool | None

    @classmethod
    def desde_tarjeta(cls, tarjeta: Tarjeta, *, id_ref: str, masked: str) -> ResumenTarjeta:
        # [008] El PAN ya fue tokenizado en el handler; aquí solo se arma la vista expuesta.
        # Los flags se copian tal cual, respetando el tri-estado (nunca se asume un default).
        return cls(
            id_ref=id_ref,
            masked=masked,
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
