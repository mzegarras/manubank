"""Modelos de entrada/salida del core [021].

Son **espejo** del contrato que el MCP ya valida (research.md D8): la salida produce exactamente el
JSON que `src/mcp_cuentas/clients/core_cuentas.py` consume con `Cuenta.model_validate` /
`MovimientoCuenta.model_validate`. Los decimales se serializan como **texto** (evita binario flotante
y coincide con cómo el cliente envía/parsea importes). El core NO sanea la glosa (eso es del MCP,
Principio VI); la devuelve cruda.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, field_serializer, field_validator


class CuentaOut(BaseModel):
    """Vista de cuenta devuelta por `GET /cuentas` (data-model.md → Cuenta)."""

    numero_cuenta: str
    tipo: str  # ahorros | corriente (enum del cliente lo valida aguas arriba)
    moneda: str
    saldo_disponible: Decimal
    estado: str  # activa | bloqueada | inactiva | cerrada

    @field_serializer("saldo_disponible")
    def _ser_saldo(self, v: Decimal) -> str:
        return str(v)


class MovimientoOut(BaseModel):
    """Vista de movimiento devuelta por `GET /cuentas/movimientos` (data-model.md → Movimiento)."""

    numero_cuenta: str
    fecha_hora: datetime
    glosa: str  # texto crudo del origen (el saneo es del MCP, [016])
    moneda: str
    importe: Decimal  # con signo: negativo=cargo, positivo=abono
    saldo: Decimal
    id_tx: str | None = None

    @field_serializer("importe", "saldo")
    def _ser_dec(self, v: Decimal) -> str:
        return str(v)

    @field_serializer("fecha_hora")
    def _ser_dt(self, v: datetime) -> str:
        return v.isoformat()


class ReservaIn(BaseModel):
    """Cuerpo de `POST /cuentas/pagos/reservas` (data-model.md → Reserva)."""

    payment_id: str
    origen: str
    beneficiario: str
    importe: Decimal
    moneda: str
    concepto: str

    @field_validator("importe")
    @classmethod
    def _importe_positivo(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise ValueError("importe debe ser > 0")
        return v


class ReservaRefOut(BaseModel):
    reserva_ref: str


class FolioOut(BaseModel):
    folio: str


class VueltaIn(BaseModel):
    """[030] Cuerpo de la vuelta de la aprobación que el borde reenvía al core."""

    code: str = ""
    state: str = ""
    iss: str = ""
