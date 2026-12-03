"""Tipos de datos del módulo de cuentas (T013; movimientos en [004]).

Campos y restricciones según specs/001-consulta-cuentas/data-model.md y
specs/004-consulta-movimientos/data-model.md.

✅ SEC-001 CERRADA ([008]): `ResumenCuenta` ya NO expone `numero_cuenta` en claro; lleva una
referencia opaca (`id_ref`) y un número enmascarado (`masked`) producidos por el servicio de
tokenización. El número completo nunca sale del MCP hacia el agente (Principio III / FR-025).

⚠️ SEC-004 (ver WARNING.MD): `ResumenMovimientoCuenta` expone la referencia del producto y la
`glosa` EN CLARO. La glosa, además, es texto no confiable del origen (vector de inyección TM9).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel

from src.shared.identificadores import derivar_id_movimiento
from src.shared.saneo import sanear_glosa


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

    data-model.md → ResumenCuenta §2.1 ([008]): en vez del `numero_cuenta` en claro lleva `id_ref`
    (referencia opaca, resoluble solo por el MCP) y `masked` (número enmascarado). El número real
    nunca se expone al agente.
    """

    id_ref: str  # referencia opaca del número de cuenta (del vault)
    masked: str  # número enmascarado, p. ej. "*** 1234"
    tipo: TipoCuenta
    moneda: str
    saldo_disponible: Decimal
    estado: EstadoCuenta

    @classmethod
    def desde_cuenta(cls, cuenta: Cuenta, *, id_ref: str, masked: str) -> ResumenCuenta:
        # [008] El número ya fue tokenizado en el handler; aquí solo se arma la vista expuesta.
        return cls(
            id_ref=id_ref,
            masked=masked,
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
    # [013] Número de transacción propio del origen (no sensible); identificador estable y único que
    # distingue dos movimientos por lo demás idénticos. Fallback a hash de contenido si no se informa.
    id_tx: str | None = None

    @property
    def id_movimiento(self) -> str:
        """[013] Identificador no sensible del movimiento: el `id_tx` del origen si existe; si no, un
        hash del contenido (fallback)."""
        if self.id_tx:
            return self.id_tx
        return derivar_id_movimiento(
            numero=self.numero_cuenta,
            fecha_hora=self.fecha_hora,
            importe=self.importe,
            glosa=self.glosa,
        )


class ResumenMovimientoCuenta(BaseModel):
    """Vista expuesta al agente/LLM. [004]

    data-model.md → ResumenMovimientoCuenta. SEC-004: el **número de cuenta ya NO se expone** en el
    detalle (una consulta = un producto, ya identificado por el `id_ref` de entrada [015]; el número
    por fila era redundante). La glosa se **sanea** antes de exponerse ([016]). [013] Incluye
    `id_movimiento` (no sensible) para que el agente pueda señalar el movimiento al reclamar.
    """

    id_movimiento: str  # [013] identificador no sensible del movimiento (selector de reclamos)
    fecha: str  # YYYY-MM-DD
    hora: str  # HH:MM
    glosa: str  # SEC-004: EN CLARO
    moneda: str
    importe: Decimal  # signo = cargo/abono (sin transformar)
    saldo: Decimal  # saldo resultante

    @classmethod
    def desde_movimiento(cls, mov: MovimientoCuenta) -> ResumenMovimientoCuenta:
        # [016] La glosa se SANEA de forma determinista antes de exponerla (dato no confiable, TM9;
        # Principio VI/VII). El `id_movimiento` se sigue derivando del contenido CRUDO (INV-SG8): se
        # lee de `mov.id_movimiento`, no del texto saneado. SEC-004: el número de cuenta NO se copia
        # a la vista (se omite deliberadamente; el producto ya viene dado por el `id_ref` de entrada).
        return cls(
            id_movimiento=mov.id_movimiento,  # [013] no sensible (derivado del crudo)
            fecha=mov.fecha_hora.strftime("%Y-%m-%d"),
            hora=mov.fecha_hora.strftime("%H:%M"),
            glosa=sanear_glosa(mov.glosa),  # [016] neutralización determinista (INV-SG1..SG6)
            moneda=mov.moneda,
            importe=mov.importe,
            saldo=mov.saldo,
        )
