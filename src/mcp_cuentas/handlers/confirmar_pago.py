"""Handler de `confirmar_pago` — segundo paso de la escritura de pago [019] (Principio VIII).

[029] Retirada la autorización fuerte out-of-band del pago: `confirmar_pago` ya **no** inicia ni sondea
ninguna autorización externa ni verifica binding/identidad. Captura **directo** por `payment_id` la
reserva registrada en `preparar_pago`. El gate del Principio VIII lo sostiene el patrón de dos pasos: el
`payment_id` solo existe si hubo un `preparar_pago` válido en la misma terna.

Orden fijo:
  1. (OBO resource-server: lo hace el server antes de llamar aquí)
  2. validar JWT de usuario (terna)
  3. cargar el `IntentPago` por `payment_id` EN LA TERNA; ausente/ajeno ⇒ `no_pertenece` indistinguible
     (anti-enumeración), sin tocar el core
  4. según estado:
     - `ejecutado` ⇒ `pago_realizado` con el MISMO folio (replay idempotente, INV-029-2)
     - vencido por TTL ⇒ cerrar la reserva + `pago_expirado` (propio; no es fuga)
     - `pendiente` ⇒ capturar en el core (idempotente) ⇒ `pago_realizado`; fondos insuficientes ⇒
       `fondos_insuficientes` (cierra la reserva); caída ⇒ `error_origen`

Caída del core ⇒ `error_origen` genérico, sin dejar el pago a medias.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from src.mcp_cuentas.almacen_intents import AlmacenIntentsEnMemoria, IntentPago
from src.mcp_cuentas.clients.core_cuentas import (
    CoreCuentasClient,
    CoreNoDisponible,
    FondosInsuficientes,
)
from src.mcp_cuentas.models_pago import Comprobante, EstadoIntent
from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import VerificadorJwt, VerificadorSinFirma

_OPERACION = "confirmar_pago"
_CAPACIDAD = "cuentas:pagos:confirmar"


@dataclass(frozen=True)
class RespuestaConfirmar:
    resultado: auditoria.Resultado | str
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


def _cerrar_reserva(core, jwt_usuario, payment_id) -> None:
    """[020] Cierra la reserva (best-effort): un fallo al cerrar no debe enmascarar el resultado."""
    try:
        core.cancelar(jwt_usuario=jwt_usuario, payment_id=payment_id)
    except CoreNoDisponible:
        pass


def _ejecutar(*, intent: IntentPago, jwt_usuario, core, contexto, timestamp) -> RespuestaConfirmar:
    """Captura la reserva en el core (idempotente). El core ejecuta con la instrucción GUARDADA por
    `payment_id` (no se reenvía importe/beneficiario, INV-020-3)."""
    try:
        folio = core.capturar(jwt_usuario=jwt_usuario, payment_id=intent.payment_id)
    except FondosInsuficientes:
        _cerrar_reserva(core, jwt_usuario, intent.payment_id)
        _auditar(contexto, "fondos_insuficientes", timestamp)
        return RespuestaConfirmar(resultado="fondos_insuficientes", payment_id=intent.payment_id)
    except CoreNoDisponible:
        _auditar(contexto, "error_origen", timestamp)
        return RespuestaConfirmar(resultado="error_origen", payment_id=intent.payment_id)
    intent.estado = EstadoIntent.ejecutado
    intent.folio = folio
    _auditar(contexto, "pago_realizado", timestamp, referencia=folio)
    return RespuestaConfirmar(
        resultado="pago_realizado",
        comprobante=Comprobante(folio=folio),
        payment_id=intent.payment_id,
    )


def confirmar_pago(
    *,
    jwt_usuario: str | None,
    payment_id: str,
    core: CoreCuentasClient,
    almacen: AlmacenIntentsEnMemoria,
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

    # 3. Cargar el intent en la terna. Ausente/ajeno ⇒ no_pertenece indistinguible.
    intent = almacen.obtener(terna=contexto.particion, payment_id=payment_id)
    if intent is None:
        _auditar(contexto, "no_pertenece", timestamp)
        return RespuestaConfirmar(resultado="no_pertenece")

    # 4a. Replay idempotente: ya ejecutado ⇒ mismo folio (sin segunda ejecución, INV-029-2).
    if intent.estado == EstadoIntent.ejecutado:
        return RespuestaConfirmar(
            resultado="pago_realizado",
            comprobante=Comprobante(folio=intent.folio or ""),
            payment_id=intent.payment_id,
        )

    # 4b. Expiración por TTL (propio ⇒ pago_expirado; no es fuga de enumeración).
    if intent.estado == EstadoIntent.expirado or almacen.vencido(intent, ahora=ahora):
        if intent.estado != EstadoIntent.expirado:
            intent.estado = EstadoIntent.expirado
            _cerrar_reserva(core, jwt_usuario, intent.payment_id)  # no dejar reserva colgada
            _auditar(contexto, "pago_expirado", timestamp)
        return RespuestaConfirmar(resultado="pago_expirado", payment_id=intent.payment_id)

    # 4c. Pendiente: capturar directo en el core (gate VIII = payment_id del two-step, INV-029-1/6).
    return _ejecutar(
        intent=intent,
        jwt_usuario=jwt_usuario,
        core=core,
        contexto=contexto,
        timestamp=timestamp,
    )
