"""Auditoría estructurada sin PII (T006, FR-010, INV-M5).

Registra qué se consultó, por quién (referencia no reversible del sub) y en qué
conversación, sin datos sensibles en claro (ni número de cuenta/tarjeta, ni sub, ni saldos).

Neutra de capacidad [003]: el campo de conteo es `num_items` (no específico de cuentas) y
`Resultado` cubre cuentas y tarjetas; futuros módulos reutilizan esta función sin duplicarla.

[004] Ampliación aditiva para movimientos: `Resultado` suma `sin_movimientos` y `periodo_invalido`,
y se añade el campo OPCIONAL `periodo` (YYYY-MM, no sensible) — los sitios de llamada de 001/003 no
cambian (el periodo es `None` por defecto). FR-014: registrar "qué producto (operacion) y periodo".

[005] Ampliación aditiva para pertenencia: `Resultado` suma `no_pertenece` (intento sobre un
producto que no está entre los del `sub`: ajeno o inexistente). El registro de ese intento NUNCA
incluye el número del producto ni datos del recurso (FR-009): solo operacion, resultado,
num_items=0 y periodo. Los sitios de llamada de 001/003/004 no cambian.

[008] Ampliación aditiva para tokenización: `Resultado` suma `token_invalido` (resolución de un
`id_ref` inexistente/expirado/ajeno). El servicio de tokenización reutiliza esta función para
auditar `tokenizar`/`resolver_token`/`cerrar_conversacion` sin PII (nunca el valor, el `id_ref` ni el
`mostrar`). No se añaden campos: los registros siguen siendo neutros de capacidad.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict, dataclass
from typing import Literal

from src.shared.seguridad.contexto import ContextoDeSeguridad

_logger = logging.getLogger("manubank.auditoria")

Resultado = Literal[
    "ok",
    "sin_cuentas",
    "sin_tarjetas",
    "sin_movimientos",
    "no_pertenece",  # [005] el producto indicado no está entre los del sub (ajeno o inexistente)
    "no_autenticado",
    "error_origen",
    "periodo_invalido",
    "token_invalido",  # [008] resolución de un id_ref inválido/expirado/ajeno (neutro, sin revelar causa)
    "reclamo_creado",  # [013] se registró un reclamo (primera operación con efecto)
    "sin_reclamos",  # [013] el cliente no tiene reclamos registrados
    "pago_preparado",  # [019] se preparó un intent de pago (aún no ejecutado)
    "pago_realizado",  # [019] se ejecutó el pago tras la autorización step-up aprobada
    "pago_rechazado",  # [019] la autorización del pago fue rechazada en el authorization server
    "pago_expirado",  # [019] la autorización/intent expiró antes de aprobarse
    "datos_invalidos",  # [019] datos del pago inválidos (importe/moneda/beneficiario), sin tocar el core
    "fondos_insuficientes",  # [020] la cuenta origen no cubre el importe (en preparación o captura)
    "pago_no_autorizado",  # [020] el binding del token no coincide con el intento (SEC-015), no se ejecuta
    "reserva_registrada",  # [021] el core registró una reserva de pago (intención; aún no capturada)
]


@dataclass(frozen=True)
class RegistroAuditoria:
    sub_ref: str  # referencia NO reversible del sub (hash), nunca el sub en claro
    conversacion_id: str
    timestamp: str
    operacion: str
    resultado: Resultado
    num_items: int  # conteo de ítems devueltos (cuentas/tarjetas/movimientos), nunca los datos
    periodo: str | None = (
        None  # [004] YYYY-MM del periodo consultado; None en 001/003 y cuando no aplica
    )
    referencia: str | None = (
        None  # [013] folio del reclamo/pago (identificador de negocio, NO PII); None si no aplica
    )
    capacidad: str | None = (
        None  # [018] scope/capacidad del intento (p. ej. "cuentas:leer"); NO PII. None si no aplica
    )


def _ref_sub(sub: str) -> str:
    """Hash truncado del sub: identifica de forma estable sin ser reversible."""
    return "sub_" + hashlib.sha256(sub.encode("utf-8")).hexdigest()[:16]


def registrar(
    *,
    contexto: ContextoDeSeguridad | None,
    operacion: str,
    resultado: Resultado,
    num_items: int,
    timestamp: str,
    periodo: str | None = None,
    referencia: str | None = None,
    capacidad: str | None = None,
) -> RegistroAuditoria:
    """Construye y emite un RegistroAuditoria. `timestamp` se inyecta (ISO-8601) para ser testeable.

    `periodo` (YYYY-MM, no sensible) es opcional [004]: lo usan las consultas de movimientos; las de
    001/003 lo omiten y queda `None`. `referencia` (folio de un reclamo, no PII) es opcional [013]: la
    usa la creación de reclamos para dejar auditable qué se ejecutó (Principio VIII); nunca un dato
    sensible (número de producto, glosa, descripción ni el `sub`).
    """
    registro = RegistroAuditoria(
        sub_ref=_ref_sub(contexto.sub) if contexto else "sub_anon",
        conversacion_id=contexto.conversacion_id if contexto else "n/a",
        timestamp=timestamp,
        operacion=operacion,
        resultado=resultado,
        num_items=num_items,
        periodo=periodo,
        referencia=referencia,
        capacidad=capacidad,
    )
    _logger.info("auditoria %s", json.dumps(asdict(registro), ensure_ascii=False))
    return registro
