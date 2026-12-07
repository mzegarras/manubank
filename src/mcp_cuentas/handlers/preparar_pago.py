"""Handler de `preparar_pago` — primer paso de la escritura de pago [019] (Principio VIII).

Orden fijo (specs/019-pago-transferencia-stepup/data-model.md §4):
  1. (OBO resource-server: lo hace el server antes de llamar aquí)
  2. validar JWT de usuario (contexto de seguridad / terna)
  3. resolver el `id_ref` del ORIGEN contra el vault (en el MCP, Principio X) → número real (uso interno)
  4. validar PERTENENCIA del origen aguas arriba (el número debe estar entre las cuentas del `sub`);
     no resoluble/ajeno ⇒ `no_pertenece` indistinguible, SIN tocar el core (anti-enumeración)
  5. validar datos del pago (importe>0, moneda coherente con el origen, beneficiario no vacío) ⇒
     `datos_invalidos` si falla (sin crear intent)
  6. enmascarar (origen + beneficiario) + sanear (concepto)
  7. crear el `IntentPago` (TTL, terna) — gate/idempotencia por `payment_id`
  8. auditar `pago_preparado` (sin PII: nunca URL, importe, beneficiario ni número)
  9. devolver `ResumenPago` + `payment_id`

NO ejecuta el pago: eso ocurre en `confirmar_pago` tras la autorización step-up aprobada.

⚠️ SEC-004 [019]: beneficiario y concepto son dato no confiable (Principio VI); se enmascaran/sanean y
nunca se interpretan como instrucción. El número del origen jamás sale del MCP.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from src.mcp_cuentas.almacen_intents import AlmacenIntentsEnMemoria
from src.mcp_cuentas.clients.core_cuentas import (
    CoreCuentasClient,
    CoreNoDisponible,
    FondosInsuficientes,
)
from src.mcp_cuentas.models_pago import ResumenPago, enmascarar, sanear_concepto
from src.shared import auditoria
from src.shared.identificadores import derivar_hash_beneficiario, normalizar_numero
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import VerificadorJwt, VerificadorSinFirma
from src.shared.tokenizacion_cliente import (
    ClienteTokenizacion,
    ReferenciaNoValida,
    TokenizacionNoDisponible,
)

_OPERACION = "preparar_pago"
_CAPACIDAD = "cuentas:pagos:preparar"


@dataclass(frozen=True)
class RespuestaPreparar:
    resultado: auditoria.Resultado
    detalle: ResumenPago | None = None
    payment_id: str | None = None


def _normalizar_importe(importe: object) -> Decimal | None:
    """Convierte el importe a Decimal (>0, 2 decimales). None si no es válido."""
    try:
        valor = Decimal(str(importe))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if valor <= 0:
        return None
    return valor.quantize(Decimal("0.01")) if valor == valor.quantize(Decimal("0.01")) else None


def preparar_pago(
    *,
    jwt_usuario: str | None,
    id_ref: str,
    beneficiario: str,
    importe: object,
    moneda: str,
    concepto: str | None,
    core: CoreCuentasClient,
    tokenizador: ClienteTokenizacion,
    almacen: AlmacenIntentsEnMemoria,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    verificador: VerificadorJwt | None = None,
    ahora: datetime,
) -> RespuestaPreparar:
    timestamp = ahora.isoformat()

    # 2. Validar contexto de seguridad.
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
            capacidad=_CAPACIDAD,
        )
        return RespuestaPreparar(resultado="no_autenticado")

    # 3. Resolver el id_ref del origen (vault). No resoluble ⇒ no_pertenece; caída ⇒ error_origen.
    try:
        origen_numero = tokenizador.resolver(
            jwt_usuario=jwt_usuario, tipo="cuenta", id_refs=[id_ref]
        )[0]
    except ReferenciaNoValida:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="no_pertenece",
            num_items=0,
            timestamp=timestamp,
            capacidad=_CAPACIDAD,
        )
        return RespuestaPreparar(resultado="no_pertenece")
    except TokenizacionNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="error_origen",
            num_items=0,
            timestamp=timestamp,
            capacidad=_CAPACIDAD,
        )
        return RespuestaPreparar(resultado="error_origen")

    # 4. Pertenencia aguas arriba: el número resuelto debe estar entre las cuentas del sub.
    try:
        cuentas = core.cuentas_del_usuario(jwt_usuario=jwt_usuario)  # type: ignore[arg-type]
    except CoreNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="error_origen",
            num_items=0,
            timestamp=timestamp,
            capacidad=_CAPACIDAD,
        )
        return RespuestaPreparar(resultado="error_origen")

    cuenta = next(
        (
            c
            for c in cuentas
            if normalizar_numero(c.numero_cuenta) == normalizar_numero(origen_numero)
        ),
        None,
    )
    if cuenta is None:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="no_pertenece",
            num_items=0,
            timestamp=timestamp,
            capacidad=_CAPACIDAD,
        )
        return RespuestaPreparar(resultado="no_pertenece")

    # 5. Validar datos del pago. Importe>0 (2 decimales), moneda = la del origen, beneficiario no vacío.
    monto = _normalizar_importe(importe)
    beneficiario_limpio = (beneficiario or "").strip()
    if monto is None or not beneficiario_limpio or (moneda or "").upper() != cuenta.moneda.upper():
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="datos_invalidos",
            num_items=0,
            timestamp=timestamp,
            capacidad=_CAPACIDAD,
        )
        return RespuestaPreparar(resultado="datos_invalidos")

    # 6. [020] Registrar la reserva en el core ANTES de autorizar (fuente de verdad durable + validación
    # de fondos, sin hold). Comparte el payment_id con el intent (clave de idempotencia). Fondos
    # insuficientes ⇒ fondos_insuficientes SIN iniciar step-up (INV-020-4); caída ⇒ error_origen.
    payment_id = almacen.generador_id()
    beneficiario_hash = derivar_hash_beneficiario(beneficiario_limpio)
    try:
        reserva_ref = core.registrar(
            jwt_usuario=jwt_usuario,  # type: ignore[arg-type]
            payment_id=payment_id,
            origen=origen_numero,
            beneficiario=beneficiario_limpio,
            importe=monto,
            moneda=cuenta.moneda,
            concepto=sanear_concepto(concepto),
        )
    except FondosInsuficientes:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="fondos_insuficientes",
            num_items=0,
            timestamp=timestamp,
            capacidad=_CAPACIDAD,
        )
        return RespuestaPreparar(resultado="fondos_insuficientes")
    except CoreNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion=_OPERACION,
            resultado="error_origen",
            num_items=0,
            timestamp=timestamp,
            capacidad=_CAPACIDAD,
        )
        return RespuestaPreparar(resultado="error_origen")

    # 7. Enmascarar + sanear y crear el intent (gate/idempotencia por payment_id), ligado a la reserva.
    intent = almacen.crear(
        terna=contexto.particion,
        origen_numero=origen_numero,
        origen_masked=enmascarar(origen_numero),
        beneficiario=beneficiario_limpio,
        beneficiario_masked=enmascarar(beneficiario_limpio),
        importe=monto,
        moneda=cuenta.moneda,
        concepto=sanear_concepto(concepto),
        ahora=ahora,
        payment_id=payment_id,
        beneficiario_hash=beneficiario_hash,
        reserva_ref=reserva_ref,
    )

    # 8. Auditar (sin PII: ni importe, ni beneficiario, ni número; solo capacidad, resultado, referencia).
    auditoria.registrar(
        contexto=contexto,
        operacion=_OPERACION,
        resultado="pago_preparado",
        num_items=0,
        timestamp=timestamp,
        referencia=reserva_ref,
        capacidad=_CAPACIDAD,
    )

    # 9. Devolver el resumen enmascarado + el payment_id opaco.
    return RespuestaPreparar(
        resultado="pago_preparado",
        detalle=ResumenPago.desde_intent(intent),
        payment_id=intent.payment_id,
    )
