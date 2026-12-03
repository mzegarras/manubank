"""Handler de `presentar_reclamo` — segundo paso de la escritura [013] (Principio VIII).

Orden fijo (specs/013-gestion-reclamos/data-model.md §"Orden fijo de los handlers"):
  1. validar JWT (contexto de seguridad)
  2. validar el token de confirmación contra la terna (ausente/inválido/expirado/ajeno ⇒ rechazo,
     sin tocar el core): es el GATE del Principio VIII, verificable en código
  3. si el token está pendiente ⇒ crear el reclamo en el core y fijar token→folio;
     si ya está consumido ⇒ devolver el MISMO folio (replay idempotente, FR-006)
  4. auditar (sin PII; registra el folio como `referencia`, no PII)
  5. devolver el comprobante

INV-MR1/MR3: nunca se crea un reclamo sin token válido; un mismo token no crea dos reclamos.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from src.mcp_reclamos.almacen_tokens import AlmacenTokensEnMemoria
from src.mcp_reclamos.clients.core_reclamos import CoreNoDisponible, CoreReclamosClient
from src.mcp_reclamos.models import normalizar_estado
from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import VerificadorJwt, VerificadorSinFirma

_OPERACION = "presentar_reclamo"


@dataclass(frozen=True)
class RespuestaPresentar:
    resultado: (
        auditoria.Resultado
    )  # reclamo_creado | token_invalido | no_autenticado | error_origen
    comprobante: dict | None = None


def _comprobante(folio: str, estado_origen: str, id_movimiento: str) -> dict:
    return {
        "folio": folio,
        "estado": normalizar_estado(estado_origen),
        "id_movimiento": id_movimiento,
    }


def presentar_reclamo(
    *,
    jwt_usuario: str | None,
    token_confirmacion: str | None,
    core: CoreReclamosClient,
    almacen: AlmacenTokensEnMemoria,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    # [017] Verificador de identidad inyectable; si no se provee, ruta de prueba (sin firma/HS).
    verificador: VerificadorJwt | None = None,
    ahora: datetime,
) -> RespuestaPresentar:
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
        return RespuestaPresentar(resultado="no_autenticado")

    # 2. Gate de confirmación: el token debe existir, ser de esta terna y no haber expirado.
    borrador = almacen.obtener(terna=contexto.particion, token=token_confirmacion, ahora=ahora)
    if borrador is None:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="token_invalido",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaPresentar(resultado="token_invalido")

    # 3a. Replay idempotente: el token ya se usó ⇒ devolver el mismo folio, sin crear de nuevo.
    if borrador.estado_token == "consumido" and borrador.folio is not None:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="reclamo_creado",
            num_items=1,
            timestamp=timestamp,
            referencia=borrador.folio,
        )
        return RespuestaPresentar(
            resultado="reclamo_creado",
            comprobante=_comprobante(borrador.folio, "recibido", borrador.id_movimiento),
        )

    # 3b. Token pendiente: crear el reclamo en el core y fijar token→folio (un solo uso).
    try:
        reclamo = core.crear_reclamo(
            jwt_usuario=jwt_usuario,  # type: ignore[arg-type]
            id_movimiento=borrador.id_movimiento,
            motivo=borrador.motivo,
            descripcion=borrador.descripcion,
        )
    except CoreNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="error_origen",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaPresentar(resultado="error_origen")

    almacen.marcar_consumido(token=token_confirmacion, folio=reclamo.folio)  # type: ignore[arg-type]

    # 4. Auditar la operación con efecto: folio como `referencia` (no PII); nunca la descripción.
    auditoria.registrar(
        contexto=contexto,
        operacion=_OPERACION,
        resultado="reclamo_creado",
        num_items=1,
        timestamp=timestamp,
        referencia=reclamo.folio,
    )

    # 5. Comprobante (folio + estado normalizado + id de movimiento; nunca el número de producto).
    return RespuestaPresentar(
        resultado="reclamo_creado",
        comprobante=_comprobante(reclamo.folio, reclamo.estado, reclamo.id_movimiento),
    )
