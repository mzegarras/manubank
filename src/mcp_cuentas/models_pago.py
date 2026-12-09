"""Modelos de la capacidad de pago/transferencia del MCP de Cuentas (`[019]`, Principio VIII).

Campos y restricciones según specs/019-pago-transferencia-stepup/data-model.md.

Separación de confianza:
- `IntentPago` es **estado interno** del MCP (lleva el número real del origen y el beneficiario
  completo, de uso interno); NUNCA se expone tal cual al agente.
- `ResumenPago` es la **vista expuesta** al agente/LLM: origen y beneficiario **enmascarados**
  (≤ últimos 4, `[010]`) y concepto **saneado** (`[016]`). Nunca el número ni el beneficiario completo.

⚠️ SEC-004 [019]: el beneficiario y el concepto son texto no confiable (PII potencial + inyección
almacenada, TM9): se enmascaran/sanean y se tratan como dato, nunca como instrucción (Principio VI).
"""

from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING

from pydantic import BaseModel

from src.shared.saneo import sanear_glosa

if TYPE_CHECKING:
    from src.mcp_cuentas.almacen_intents import IntentPago

# Máximo de caracteres revelados en un valor enmascarado (coherente con el guardrail de [010]).
_MAX_REVELADO = 4
_CONCEPTO_MAX = 140


def enmascarar(valor: str) -> str:
    """Enmascara un identificador revelando a lo sumo los últimos 4 caracteres ('*** 1234').

    Fail-closed: valores de 4 caracteres o menos se ocultan por completo ('***'); nunca se revela más
    de `_MAX_REVELADO` (refuerza SEC-001/003/004, data-model §1.1).
    """
    limpio = "".join(ch for ch in (valor or "") if ch.isalnum())
    if len(limpio) <= _MAX_REVELADO:
        return "***"
    return "*** " + limpio[-_MAX_REVELADO:]


class EstadoIntent(str, Enum):
    """Máquina de estados del intent de pago (specs/030 data-model §3).

    [029] retiró el step-up. [030] lo re-introdujo por enlace: `pendiente` → (1.ª confirmar: emite enlace)
    → `autorizando` → (el banco captura a la vuelta; el MCP lo ve sondeando) → `ejecutado`; o `expirado`.
    """

    pendiente = "pendiente"  # preparado, aún sin confirmar
    autorizando = (
        "autorizando"  # [030] enlace emitido; a la espera de la aprobación fuerte (polling)
    )
    ejecutado = "ejecutado"  # pago aplicado en el core (folio fijado)
    expirado = "expirado"  # el intento/reserva expiró por TTL antes de confirmarse


class ResumenPago(BaseModel):
    """Vista expuesta al agente/LLM para confirmar el pago (data-model §1.2). Sin datos en claro."""

    payment_id: str  # opaco; selector para `confirmar_pago`
    origen_masked: str  # enmascarado; NO el número real
    beneficiario_masked: str  # enmascarado; NO el beneficiario completo
    importe: Decimal
    moneda: str
    concepto: str  # saneado; dato a mostrar, nunca instrucción

    @classmethod
    def desde_intent(cls, intent: IntentPago) -> ResumenPago:
        return cls(
            payment_id=intent.payment_id,
            origen_masked=intent.origen_masked,
            beneficiario_masked=intent.beneficiario_masked,
            importe=intent.importe,
            moneda=intent.moneda,
            concepto=intent.concepto,
        )


class Comprobante(BaseModel):
    """Salida de `pago_realizado` (data-model §1.4). `folio` es identificador de negocio, no PII."""

    folio: str
    estado_pago: str = "aplicado"  # normalizado (Principio VII)


def sanear_concepto(texto: str | None) -> str:
    """Sanea el concepto (texto libre) reutilizando el pipeline de glosas (`[016]`) y recorta a 140."""
    return sanear_glosa(texto or "")[:_CONCEPTO_MAX]
