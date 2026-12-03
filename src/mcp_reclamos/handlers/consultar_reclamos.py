"""Handler de `consultar_reclamos` — lectura del estado de los reclamos [013].

Orden fijo (specs/013-gestion-reclamos/data-model.md §"Orden fijo de los handlers"):
  1. validar JWT (contexto de seguridad)
  2. consultar el core con el JWT (solo reclamos del sub; opcionalmente uno por `folio`)
  3. vacío sin folio ⇒ `sin_reclamos`; folio ajeno/inexistente ⇒ `no_pertenece` (indistinguible)
  4. construir ResumenReclamo[] normalizando el estado (Principio VII)
  5. auditar (sin PII) y devolver

⚠️ SEC-008: la `descripcion` se devuelve como dato (Principio VI); el agente la muestra, nunca la
ejecuta como instrucción (prompt injection almacenado). Nunca se expone el número de producto.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from src.mcp_reclamos.clients.core_reclamos import CoreNoDisponible, CoreReclamosClient
from src.mcp_reclamos.models import ResumenReclamo
from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import VerificadorJwt, VerificadorSinFirma

_OPERACION = "consultar_reclamos"


@dataclass(frozen=True)
class RespuestaConsultar:
    resultado: auditoria.Resultado
    reclamos: list[ResumenReclamo] = field(default_factory=list)


def consultar_reclamos(
    *,
    jwt_usuario: str | None,
    folio: str | None,
    core: CoreReclamosClient,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    # [017] Verificador de identidad inyectable; si no se provee, ruta de prueba (sin firma/HS).
    verificador: VerificadorJwt | None = None,
    ahora: datetime,
) -> RespuestaConsultar:
    timestamp = ahora.isoformat()

    # 1. Validar contexto de seguridad.
    try:
        contexto = (
            verificador or VerificadorSinFirma(secret=jwt_secret, algoritmo=jwt_algoritmo)
        ).validar(jwt_usuario)
    except ContextoInvalido:
        auditoria.registrar(
            contexto=None,
            operacion=_OPERACION,
            resultado="no_autenticado",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsultar(resultado="no_autenticado")

    # 2. Consultar el core con el JWT del usuario (pertenencia aguas arriba).
    try:
        reclamos = core.reclamos_del_usuario(
            jwt_usuario=jwt_usuario,  # type: ignore[arg-type]
            folio=folio,
        )
    except CoreNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="error_origen",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsultar(resultado="error_origen")

    # 3. Folio indicado sin resultado ⇒ no_pertenece (indistinguible entre ajeno e inexistente).
    if folio is not None and not reclamos:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="no_pertenece",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsultar(resultado="no_pertenece")

    # 3b. Sin folio y sin reclamos ⇒ estado propio (no lista vacía — Principio III).
    if not reclamos:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="sin_reclamos",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsultar(resultado="sin_reclamos")

    # 4. Construir la vista expuesta (estado normalizado; descripción como dato).
    resumenes = [ResumenReclamo.desde_reclamo(r) for r in reclamos]

    # 5. Auditar y devolver.
    auditoria.registrar(
        contexto=contexto,
        operacion=_OPERACION,
        resultado="ok",
        num_items=len(resumenes),
        timestamp=timestamp,
    )
    return RespuestaConsultar(resultado="ok", reclamos=resumenes)
