"""Auditoría estructurada sin PII (T006, FR-010, INV-M5).

Registra qué se consultó, por quién (referencia no reversible del sub) y en qué
conversación, sin datos sensibles en claro (ni número de cuenta, ni sub, ni saldos).
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict, dataclass
from typing import Literal

from src.shared.seguridad.contexto import ContextoDeSeguridad

_logger = logging.getLogger("manubank.auditoria")

Resultado = Literal["ok", "sin_cuentas", "no_autenticado", "error_origen"]


@dataclass(frozen=True)
class RegistroAuditoria:
    sub_ref: str  # referencia NO reversible del sub (hash), nunca el sub en claro
    conversacion_id: str
    timestamp: str
    operacion: str
    resultado: Resultado
    num_cuentas: int


def _ref_sub(sub: str) -> str:
    """Hash truncado del sub: identifica de forma estable sin ser reversible."""
    return "sub_" + hashlib.sha256(sub.encode("utf-8")).hexdigest()[:16]


def registrar(
    *,
    contexto: ContextoDeSeguridad | None,
    operacion: str,
    resultado: Resultado,
    num_cuentas: int,
    timestamp: str,
) -> RegistroAuditoria:
    """Construye y emite un RegistroAuditoria. `timestamp` se inyecta (ISO-8601) para ser testeable."""
    registro = RegistroAuditoria(
        sub_ref=_ref_sub(contexto.sub) if contexto else "sub_anon",
        conversacion_id=contexto.conversacion_id if contexto else "n/a",
        timestamp=timestamp,
        operacion=operacion,
        resultado=resultado,
        num_cuentas=num_cuentas,
    )
    _logger.info("auditoria %s", json.dumps(asdict(registro), ensure_ascii=False))
    return registro
