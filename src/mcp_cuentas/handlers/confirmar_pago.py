"""Handler de `confirmar_pago` — segundo paso de la escritura de pago [019] (Principio VIII).

Idempotente y *pollable*. NO devuelve una elicitation del protocolo (research D1): la URL de
autorización viaja como resultado normal (`requiere_autorizacion`) y la consume el **cliente**.

Orden fijo (specs/019-pago-transferencia-stepup/data-model.md §4) y máquina de estados (§2):
  1. (OBO resource-server: lo hace el server antes de llamar aquí)
  2. validar JWT de usuario (terna)
  3. cargar el `IntentPago` por `payment_id` EN LA TERNA; ausente/ajeno ⇒ `no_pertenece` indistinguible
     (anti-enumeración), sin tocar el AS ni el core
  4. según estado:
     - vencido por TTL ⇒ `pago_expirado` (propio; no es fuga)
     - `pendiente` ⇒ iniciar Device Grant (RAR monto+beneficiario) → `autorizando` → `requiere_autorizacion`
     - `autorizando` ⇒ *poll* al AS: pendiente⇒`pago_pendiente`; aprobado⇒ejecutar en el core
       (idempotente)⇒`pago_realizado`; rechazado⇒`pago_rechazado`; expirado⇒`pago_expirado`
     - `aprobado` ⇒ ejecutar en el core (idempotente) ⇒ `pago_realizado`
     - `ejecutado` ⇒ `pago_realizado` con el MISMO folio (replay idempotente, INV-MP4)
     - `rechazado`/`expirado` ⇒ el estado terminal correspondiente

Gate (Principio VIII, INV-MP3): el core SOLO se invoca tras una autorización **aprobada**. Caída del
AS o del core ⇒ `error_origen` genérico, sin dejar el pago a medias.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlparse

from jwt import PyJWTError

from src.mcp_cuentas.almacen_intents import AlmacenIntentsEnMemoria, IntentPago
from src.mcp_cuentas.binding import binding_coincide
from src.mcp_cuentas.clients.autorizacion_stepup import (
    AutorizacionNoDisponible,
    AutorizacionStepUp,
    EstadoAutorizacion,
)
from src.mcp_cuentas.clients.core_cuentas import (
    CoreCuentasClient,
    CoreNoDisponible,
    FondosInsuficientes,
)
from src.mcp_cuentas.models_pago import Comprobante, EstadoIntent
from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.url_allowlist import validar_url_autorizacion
from src.shared.seguridad.verificacion import VerificadorJwt, VerificadorSinFirma, claims_de_token

_OPERACION = "confirmar_pago"
_CAPACIDAD = "cuentas:pagos:confirmar"
_MENSAJE_AUTORIZACION = "Autoriza el pago en tu banca en línea para completarlo."


@dataclass(frozen=True)
class RespuestaConfirmar:
    resultado: auditoria.Resultado | str  # incluye estados transitorios no auditables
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


def identidad_autorizador_coincide(token_transaccion: str | None, sub_esperado: str) -> bool:
    """[025] True solo si el `sub` del token de step-up (identidad REAL del autorizador, obtenida por la
    federación del AS a Keycloak) coincide con el dueño del pago (`sub_esperado`). Fail-closed: token
    ausente/ilegible o sin `sub` ⇒ False. La identidad no es un parámetro manipulable: proviene de la
    autenticación del usuario en el IdP (Principio IV). Pura/determinista (testeable, INV-025-4)."""
    if not token_transaccion:
        return False
    try:
        claims = claims_de_token(token_transaccion)
    except PyJWTError:
        return False
    sub = claims.get("sub")
    return bool(sub) and sub == sub_esperado


def _cerrar_reserva(core, jwt_usuario, payment_id) -> None:
    """[020] Cierra la reserva (best-effort): un fallo al cerrar no debe enmascarar el resultado."""
    try:
        core.cancelar(jwt_usuario=jwt_usuario, payment_id=payment_id)
    except CoreNoDisponible:
        pass


def _ejecutar(
    *, intent: IntentPago, jwt_usuario, core, almacen, contexto, timestamp
) -> RespuestaConfirmar:
    """Verifica el binding del token (SEC-015) y captura la reserva en el core (idempotente). Gate VIII:
    solo se llama con autorización aprobada y token de transacción no vacío."""
    # [020] Verificar el binding ANTES de capturar. El token es material de verificación, no instrucción
    # (INV-020-3): si el authorization_details no coincide con el intento ⇒ no se ejecuta (SEC-015).
    if not binding_coincide(
        token_transaccion=intent.token_transaccion,
        payment_id=intent.payment_id,
        importe=intent.importe,
        moneda=intent.moneda,
        beneficiario_hash=intent.beneficiario_hash,
    ):
        intent.estado = EstadoIntent.no_autorizado
        _cerrar_reserva(core, jwt_usuario, intent.payment_id)
        _auditar(contexto, "pago_no_autorizado", timestamp)
        return RespuestaConfirmar(resultado="pago_no_autorizado", payment_id=intent.payment_id)
    # [025] Además del binding (qué se paga), verificar la IDENTIDAD de quien autoriza (quién paga): el
    # `sub` del token de step-up —identidad real vía federación a Keycloak— DEBE ser el dueño del pago.
    # Si no coincide ⇒ no se captura (fail-closed, INV-025-4). Sin estados nuevos: reusa pago_no_autorizado.
    if not identidad_autorizador_coincide(intent.token_transaccion, contexto.sub):
        intent.estado = EstadoIntent.no_autorizado
        _cerrar_reserva(core, jwt_usuario, intent.payment_id)
        _auditar(contexto, "pago_no_autorizado", timestamp)
        return RespuestaConfirmar(resultado="pago_no_autorizado", payment_id=intent.payment_id)
    # Captura por payment_id: el core ejecuta con la instrucción reservada (no reenviamos importe/benef.).
    try:
        folio = core.capturar(
            jwt_usuario=jwt_usuario,
            payment_id=intent.payment_id,
            token_transaccion=intent.token_transaccion or "",
        )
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
    autorizacion: AutorizacionStepUp,
    almacen: AlmacenIntentsEnMemoria,
    dominios_permitidos: tuple[str, ...] | list[str],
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

    # 4a. Replay idempotente: ya ejecutado ⇒ mismo folio (sin segunda ejecución, INV-MP4).
    if intent.estado == EstadoIntent.ejecutado:
        return RespuestaConfirmar(
            resultado="pago_realizado",
            comprobante=Comprobante(folio=intent.folio or ""),
            payment_id=intent.payment_id,
        )

    # 4b. Estados terminales previos.
    if (
        intent.estado == EstadoIntent.no_autorizado
    ):  # [020] binding no coincidió en un intento previo
        return RespuestaConfirmar(resultado="pago_no_autorizado", payment_id=intent.payment_id)
    if intent.estado == EstadoIntent.rechazado:
        return RespuestaConfirmar(resultado="pago_rechazado", payment_id=intent.payment_id)
    if intent.estado == EstadoIntent.expirado or almacen.vencido(intent, ahora=ahora):
        if intent.estado != EstadoIntent.expirado:
            intent.estado = EstadoIntent.expirado
            _cerrar_reserva(core, jwt_usuario, intent.payment_id)  # [020] no dejar reserva colgada
            _auditar(contexto, "pago_expirado", timestamp)
        return RespuestaConfirmar(resultado="pago_expirado", payment_id=intent.payment_id)

    # 4c. Pendiente: iniciar el Device Grant y devolver la URL (la consume el cliente).
    if intent.estado == EstadoIntent.pendiente:
        try:
            iniciada = autorizacion.iniciar(
                jwt_usuario=jwt_usuario,
                payment_id=intent.payment_id,
                importe=intent.importe,
                moneda=intent.moneda,
                beneficiario_masked=intent.beneficiario_masked,
                beneficiario_hash=intent.beneficiario_hash,
            )
        except AutorizacionNoDisponible:
            _auditar(contexto, "error_origen", timestamp)
            return RespuestaConfirmar(resultado="error_origen", payment_id=intent.payment_id)
        # INV-MP9: el MCP solo emite URLs HTTPS de un dominio permitido (defensa en profundidad).
        if not validar_url_autorizacion(iniciada.url, dominios_permitidos):
            _auditar(contexto, "error_origen", timestamp)
            return RespuestaConfirmar(resultado="error_origen", payment_id=intent.payment_id)
        intent.device_code = iniciada.device_code
        intent.estado = EstadoIntent.autorizando
        return RespuestaConfirmar(
            resultado="requiere_autorizacion",
            url=iniciada.url,
            dominio=(urlparse(iniciada.url).hostname or ""),
            mensaje=_MENSAJE_AUTORIZACION,
            payment_id=intent.payment_id,
        )

    # 4d. Autorizando: sondear el AS (polling saliente, sin callback entrante).
    try:
        res = autorizacion.sondear(jwt_usuario=jwt_usuario, device_code=intent.device_code or "")
    except AutorizacionNoDisponible:
        _auditar(contexto, "error_origen", timestamp)
        return RespuestaConfirmar(resultado="error_origen", payment_id=intent.payment_id)

    if res.estado == EstadoAutorizacion.pendiente:
        return RespuestaConfirmar(resultado="pago_pendiente", payment_id=intent.payment_id)
    if res.estado == EstadoAutorizacion.rechazado:
        intent.estado = EstadoIntent.rechazado
        _cerrar_reserva(
            core, jwt_usuario, intent.payment_id
        )  # [020] cerrar la reserva no capturada
        _auditar(contexto, "pago_rechazado", timestamp)
        return RespuestaConfirmar(resultado="pago_rechazado", payment_id=intent.payment_id)
    if res.estado == EstadoAutorizacion.expirado:
        intent.estado = EstadoIntent.expirado
        _cerrar_reserva(
            core, jwt_usuario, intent.payment_id
        )  # [020] cerrar la reserva no capturada
        _auditar(contexto, "pago_expirado", timestamp)
        return RespuestaConfirmar(resultado="pago_expirado", payment_id=intent.payment_id)

    # Aprobado: ejecutar en el core (gate VIII). Guarda el token de transacción en el intent.
    intent.estado = EstadoIntent.aprobado
    intent.token_transaccion = res.token_transaccion
    return _ejecutar(
        intent=intent,
        jwt_usuario=jwt_usuario,
        core=core,
        almacen=almacen,
        contexto=contexto,
        timestamp=timestamp,
    )
