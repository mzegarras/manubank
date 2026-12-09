"""Handler de `confirmar_pago` — segundo paso de la escritura de pago [019] (Principio VIII).

[030] Autorización fuerte por enlace (Auth Code + PAR sobre Keycloak; el banco es el cliente OAuth). El MCP
**no** verifica nada del step-up (eso lo hace el core a la vuelta): es *pollable* y se entera por el **estado
de la reserva** en el core.

Orden fijo:
  1. (OBO resource-server: lo hace el server antes de llamar aquí)
  2. validar JWT de usuario (terna)
  3. cargar el `IntentPago` por `payment_id` EN LA TERNA; ausente/ajeno ⇒ `no_pertenece` indistinguible
  4. según estado:
     - `ejecutado` ⇒ `pago_realizado` con el MISMO folio (replay idempotente)
     - vencido por TTL del intent ⇒ `pago_expirado`
     - `pendiente` (1.ª llamada) ⇒ `autorizando` + `requiere_autorizacion` con el enlace del borde (lo
       consume el cliente del agente, NO el modelo)
     - `autorizando` ⇒ consultar el estado de la reserva en el core:
         registrada ⇒ `pago_pendiente`; capturada ⇒ `pago_realizado` (folio); cerrada ⇒ `pago_rechazado`;
         expirada ⇒ `pago_expirado`; core caído ⇒ `error_origen`

El enlace es determinista (`{pago_borde_url}/pagar/{payment_id}`); el MCP no inicia la autorización (lo hace
el borde cuando el usuario abre el enlace). Gate VIII: `pago_realizado` solo si la reserva está `capturada`
(lo cual, en el core, solo ocurre tras la vuelta verificada).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlparse

from src.mcp_cuentas.almacen_intents import AlmacenIntentsEnMemoria
from src.mcp_cuentas.clients.core_cuentas import CoreCuentasClient, CoreNoDisponible
from src.mcp_cuentas.models_pago import Comprobante, EstadoIntent
from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import VerificadorJwt, VerificadorSinFirma

_OPERACION = "confirmar_pago"
_CAPACIDAD = "cuentas:pagos:confirmar"
_MENSAJE_AUTORIZACION = "Autoriza el pago en el enlace del banco para completarlo."


@dataclass(frozen=True)
class RespuestaConfirmar:
    resultado: auditoria.Resultado | str
    url: str | None = None
    dominio: str | None = None
    mensaje: str | None = None
    comprobante: Comprobante | None = None
    payment_id: str | None = None


def _auditar(contexto, resultado, timestamp, *, referencia=None):
    auditoria.registrar(
        contexto=contexto,
        operacion=_OPERACION,
        resultado=resultado,
        num_items=0,
        timestamp=timestamp,
        referencia=referencia,
        capacidad=_CAPACIDAD,
    )


def confirmar_pago(
    *,
    jwt_usuario: str | None,
    payment_id: str,
    core: CoreCuentasClient,
    almacen: AlmacenIntentsEnMemoria,
    pago_borde_url: str | None,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    verificador: VerificadorJwt | None = None,
    ahora: datetime,
) -> RespuestaConfirmar:
    timestamp = ahora.isoformat()

    # 2. Validar contexto de seguridad.
    try:
        contexto = (
            verificador or VerificadorSinFirma(secret=jwt_secret, algoritmo=jwt_algoritmo)
        ).validar(jwt_usuario)
    except ContextoInvalido:
        _auditar(None, "no_autenticado", timestamp)
        return RespuestaConfirmar(resultado="no_autenticado")

    # 3. Cargar el intent en la terna.
    intent = almacen.obtener(terna=contexto.particion, payment_id=payment_id)
    if intent is None:
        _auditar(contexto, "no_pertenece", timestamp)
        return RespuestaConfirmar(resultado="no_pertenece")

    # 4a. Replay idempotente.
    if intent.estado == EstadoIntent.ejecutado:
        return RespuestaConfirmar(
            resultado="pago_realizado",
            comprobante=Comprobante(folio=intent.folio or ""),
            payment_id=intent.payment_id,
        )

    # 4b. Expiración por TTL del intent.
    if intent.estado == EstadoIntent.expirado or almacen.vencido(intent, ahora=ahora):
        if intent.estado != EstadoIntent.expirado:
            intent.estado = EstadoIntent.expirado
            _auditar(contexto, "pago_expirado", timestamp)
        return RespuestaConfirmar(resultado="pago_expirado", payment_id=intent.payment_id)

    # 4c. Pendiente: emitir el enlace (lo intercepta el cliente; el modelo no lo ve).
    if intent.estado == EstadoIntent.pendiente:
        if not pago_borde_url:
            _auditar(contexto, "error_origen", timestamp)
            return RespuestaConfirmar(resultado="error_origen", payment_id=intent.payment_id)
        url = f"{pago_borde_url.rstrip('/')}/pagar/{intent.payment_id}"
        intent.estado = EstadoIntent.autorizando
        return RespuestaConfirmar(
            resultado="requiere_autorizacion",
            url=url,
            dominio=(urlparse(url).hostname or ""),
            mensaje=_MENSAJE_AUTORIZACION,
            payment_id=intent.payment_id,
        )

    # 4d. Autorizando: sondear el estado de la reserva en el core.
    try:
        estado = core.estado_reserva(jwt_usuario=jwt_usuario, payment_id=intent.payment_id)
    except CoreNoDisponible:
        _auditar(contexto, "error_origen", timestamp)
        return RespuestaConfirmar(resultado="error_origen", payment_id=intent.payment_id)

    nombre = (estado or {}).get("estado")
    if nombre == "capturada":
        intent.estado = EstadoIntent.ejecutado
        intent.folio = (estado or {}).get("folio")
        _auditar(contexto, "pago_realizado", timestamp, referencia=intent.folio)
        return RespuestaConfirmar(
            resultado="pago_realizado",
            comprobante=Comprobante(folio=intent.folio or ""),
            payment_id=intent.payment_id,
        )
    if nombre == "cerrada":
        intent.estado = EstadoIntent.expirado  # terminal interno; no se reintenta
        _auditar(contexto, "pago_rechazado", timestamp)
        return RespuestaConfirmar(resultado="pago_rechazado", payment_id=intent.payment_id)
    if nombre == "expirada" or nombre is None:
        intent.estado = EstadoIntent.expirado
        _auditar(contexto, "pago_expirado", timestamp)
        return RespuestaConfirmar(resultado="pago_expirado", payment_id=intent.payment_id)
    # registrada ⇒ aún sin aprobar.
    return RespuestaConfirmar(resultado="pago_pendiente", payment_id=intent.payment_id)
