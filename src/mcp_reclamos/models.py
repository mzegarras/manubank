"""Tipos de datos del MCP de Reclamos [013].

Campos y restricciones según specs/013-gestion-reclamos/data-model.md.

Primera capacidad de ESCRITURA del proyecto (Principio VIII). La confirmación se materializa con un
token de un solo uso (ver `almacen_tokens.py`); aquí viven los tipos de negocio.

Notas de seguridad:
- `id_movimiento` NO es dato sensible (hash de contenido, [013]): viaja en claro como selector.
- El **número de producto** (cuenta/tarjeta) NUNCA entra en estos tipos expuestos.
- `descripcion` es texto libre del cliente: **dato no confiable** (Principio VI, SEC-008); se muestra,
  nunca se interpreta como instrucción.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel


class Motivo(str, Enum):
    """Conjunto cerrado de motivos (data-model.md `Motivo`). Ampliar es aditivo."""

    cargo_no_reconocido = "cargo_no_reconocido"
    cargo_duplicado = "cargo_duplicado"
    monto_incorrecto = "monto_incorrecto"
    otro = "otro"


# Estados mostrables del reclamo (data-model.md `EstadoReclamo`), normalizados de forma determinista
# (Principio VII). Un estado del origen ausente/desconocido ⇒ `NO_DISPONIBLE` (nunca se deduce).
ESTADO_RECIBIDO = "recibido"
ESTADO_EN_REVISION = "en revisión"
ESTADO_RESUELTO = "resuelto"
ESTADO_RECHAZADO = "rechazado"
ESTADO_NO_DISPONIBLE = "no disponible"

# Mapeo determinista desde los tokens del origen a los estados mostrables.
_ESTADOS_ORIGEN = {
    "recibido": ESTADO_RECIBIDO,
    "en_revision": ESTADO_EN_REVISION,
    "en revision": ESTADO_EN_REVISION,
    "en revisión": ESTADO_EN_REVISION,
    "resuelto": ESTADO_RESUELTO,
    "rechazado": ESTADO_RECHAZADO,
}


def normalizar_estado(valor: str | None) -> str:
    """Normaliza el estado del origen a un conjunto fijo mostrable (Principio VII).

    Ausente o desconocido ⇒ "no disponible" (nunca se asume ni se deduce).
    """
    if not valor:
        return ESTADO_NO_DISPONIBLE
    return _ESTADOS_ORIGEN.get(valor.strip().lower(), ESTADO_NO_DISPONIBLE)


class Reclamo(BaseModel):
    """Vista interna del MCP (viene del core). NO sale del MCP tal cual."""

    folio: str  # identificador de negocio del reclamo (no PII)
    id_movimiento: str  # movimiento reclamado (no sensible)
    motivo: Motivo
    descripcion: str  # texto libre del cliente — dato no confiable (SEC-008)
    estado: str  # estado del origen (se normaliza al exponerlo)
    fecha: str  # YYYY-MM-DD de presentación


class ResumenReclamo(BaseModel):
    """Vista expuesta al agente/LLM (data-model.md `ResumenReclamo`).

    Nunca lleva el número de producto. `estado` ya viene normalizado (Principio VII). `descripcion`
    es dato no confiable (Principio VI).
    """

    folio: str
    motivo: Motivo
    fecha: str
    id_movimiento: str  # no sensible
    estado: str  # normalizado: recibido|en revisión|resuelto|rechazado|no disponible
    descripcion: str  # dato no confiable (se muestra, nunca es instrucción)

    @classmethod
    def desde_reclamo(cls, reclamo: Reclamo) -> ResumenReclamo:
        return cls(
            folio=reclamo.folio,
            motivo=reclamo.motivo,
            fecha=reclamo.fecha,
            id_movimiento=reclamo.id_movimiento,
            estado=normalizar_estado(reclamo.estado),
            descripcion=reclamo.descripcion,
        )
