"""Handler de `preparar_reclamo` — primer paso de la escritura [013] (Principio VIII).

Orden fijo (specs/013-gestion-reclamos/data-model.md §"Orden fijo de los handlers"):
  1. validar JWT (contexto de seguridad)
  2. validar PERTENENCIA aguas arriba del movimiento (el `id_movimiento` debe ser del `sub`);
     inexistente o ajeno ⇒ `no_pertenece` (indistinguible), sin emitir token
  3. emitir el token de confirmación (un solo uso, ligado a la terna) con el borrador
  4. auditar (sin PII)
  5. devolver el detalle a confirmar + el token

NO crea el reclamo todavía: eso ocurre en `presentar_reclamo` con un token válido.

⚠️ SEC-008: la `descripcion` es texto libre del cliente (dato no confiable, Principio VI); se guarda
en el borrador y se mostrará, nunca se interpreta como instrucción. Nunca se audita.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from src.mcp_reclamos.almacen_tokens import AlmacenTokensEnMemoria
from src.mcp_reclamos.clients.core_reclamos import CoreNoDisponible, CoreReclamosClient
from src.mcp_reclamos.models import Motivo
from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import VerificadorJwt, VerificadorSinFirma

_OPERACION = "preparar_reclamo"


@dataclass(frozen=True)
class RespuestaPreparar:
    resultado: auditoria.Resultado
    detalle: dict | None = None
    token_confirmacion: str | None = None


def preparar_reclamo(
    *,
    jwt_usuario: str | None,
    id_movimiento: str,
    motivo: Motivo,
    descripcion: str,
    core: CoreReclamosClient,
    almacen: AlmacenTokensEnMemoria,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    # [017] Verificador de identidad inyectable; si no se provee, ruta de prueba (sin firma/HS).
    verificador: VerificadorJwt | None = None,
    ahora: datetime,
) -> RespuestaPreparar:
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
        return RespuestaPreparar(resultado="no_autenticado")

    # 2. Pertenencia aguas arriba: el movimiento debe ser del sub. Inexistente o ajeno ⇒ no_pertenece
    #    (indistinguible, anti-enumeración); nunca se registra el id_movimiento.
    try:
        pertenece = core.movimiento_pertenece(
            jwt_usuario=jwt_usuario,  # type: ignore[arg-type]
            id_movimiento=id_movimiento,
        )
    except CoreNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="error_origen",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaPreparar(resultado="error_origen")

    if not pertenece:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="no_pertenece",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaPreparar(resultado="no_pertenece")

    # 3. Emitir el token de confirmación (gate del Principio VIII). El borrador no persiste un reclamo.
    token = almacen.emitir(
        terna=contexto.particion,
        id_movimiento=id_movimiento,
        motivo=motivo,
        descripcion=descripcion,
        ahora=ahora,
    )

    # 4. Auditar (sin PII; nunca la descripción ni el token).
    auditoria.registrar(
        contexto=contexto,
        operacion=_OPERACION,
        resultado="ok",
        num_items=0,
        timestamp=timestamp,
    )

    # 5. Devolver el detalle a confirmar (la descripción es dato) + el token opaco.
    return RespuestaPreparar(
        resultado="ok",
        detalle={
            "id_movimiento": id_movimiento,
            "motivo": motivo.value,
            "descripcion": descripcion,
        },
        token_confirmacion=token,
    )
