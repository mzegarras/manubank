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

from src.shared.identificadores import derivar_id_movimiento
from src.shared.saneo import sanear_glosa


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
    # [013] Número de transacción propio del origen (no sensible). Es el identificador ESTABLE y ÚNICO
    # del movimiento: distingue dos cargos por lo demás idénticos (p. ej. un cargo duplicado). Si el
    # origen no lo informa, `id_movimiento` cae a un hash de contenido (solo sirve si no hay duplicados).
    id_tx: str | None = None

    @property
    def id_movimiento(self) -> str:
        """[013] Identificador no sensible del movimiento: el `id_tx` del origen si existe; si no, un
        hash del contenido (fallback)."""
        if self.id_tx:
            return self.id_tx
        return derivar_id_movimiento(
            numero=self.numero_tarjeta,
            fecha_hora=self.fecha_hora,
            importe=self.importe,
            glosa=self.glosa,
        )


class ResumenMovimientoTarjeta(BaseModel):
    """Vista expuesta al agente/LLM. [004]

    data-model.md → ResumenMovimientoTarjeta. SEC-004: el **PAN ya NO se expone** en el detalle (una
    consulta = una tarjeta, ya identificada por el `id_ref` de entrada [015]; el número por fila era
    redundante). La glosa se **sanea** antes de exponerse ([016]). [013] Incluye `id_movimiento` (no
    sensible) como selector para presentar un reclamo.
    """

    id_movimiento: str  # [013] identificador no sensible del movimiento (selector de reclamos)
    fecha: str  # YYYY-MM-DD
    hora: str  # HH:MM
    glosa: str  # SEC-004: EN CLARO
    moneda: str
    importe: Decimal  # signo = cargo/abono (sin transformar)
    saldo: Decimal  # saldo resultante

    @classmethod
    def desde_movimiento(cls, mov: MovimientoTarjeta) -> ResumenMovimientoTarjeta:
        # [016] La glosa se SANEA de forma determinista antes de exponerla (dato no confiable, TM9;
        # Principio VI/VII). El `id_movimiento` se sigue derivando del contenido CRUDO (INV-SG8).
        # SEC-004: el PAN NO se copia a la vista (se omite; la tarjeta ya viene dada por el `id_ref`).
        return cls(
            id_movimiento=mov.id_movimiento,  # [013] no sensible (derivado del crudo)
            fecha=mov.fecha_hora.strftime("%Y-%m-%d"),
            hora=mov.fecha_hora.strftime("%H:%M"),
            glosa=sanear_glosa(mov.glosa),  # [016] neutralización determinista (INV-SG1..SG6)
            moneda=mov.moneda,
            importe=mov.importe,
            saldo=mov.saldo,
        )
