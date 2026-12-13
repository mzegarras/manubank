"""Modelos de salida del core de tarjetas [031] (espejo de `core_cuentas/models.py`).

Producen **exactamente** el JSON que `src/mcp_tarjetas/clients/core_tarjetas.py` consume con
`Tarjeta.model_validate` / `MovimientoTarjeta.model_validate` (drop-in, research D2). Los decimales se
serializan como **texto** (evita binario flotante y coincide con el parseo del cliente); los flags de
control de uso viajan como JSON `true`/`false`/`null` (tri-estado, Principio VII). El core NO sanea la
glosa (eso es del MCP, [016]); la devuelve cruda.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, field_serializer


class TarjetaOut(BaseModel):
    """Vista de tarjeta devuelta por `GET /tarjetas` (data-model.md → TarjetaOut)."""

    numero_tarjeta: str
    tipo: str  # credito | debito (el enum lo valida el cliente aguas arriba)
    marca: str
    moneda: str
    estado: str  # activa | bloqueada | vencida | cancelada
    compras_internet: bool | None  # tri-estado: None = no disponible
    compras_extranjero: bool | None  # tri-estado: None = no disponible


class MovimientoTarjetaOut(BaseModel):
    """Vista de movimiento devuelta por `GET /tarjetas/movimientos` (data-model.md →
    MovimientoTarjetaOut)."""

    numero_tarjeta: str
    fecha_hora: datetime
    glosa: str  # texto crudo del origen (el saneo es del MCP, [016])
    moneda: str
    importe: Decimal  # con signo: negativo=consumo, positivo=abono/pago
    saldo: Decimal
    id_tx: str | None = None

    @field_serializer("importe", "saldo")
    def _ser_dec(self, v: Decimal) -> str:
        return str(v)

    @field_serializer("fecha_hora")
    def _ser_dt(self, v: datetime) -> str:
        return v.isoformat()
