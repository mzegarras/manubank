"""Almacén de intents de pago del MCP de Cuentas (`[019]`, Principio VIII).

Estado **interno del MCP** (NO el vault): un pago en curso se materializa en un `IntentPago` ligado a
la terna `sub|azp|conversacionId`, con TTL. El `payment_id` es, a la vez:

- el **gate de confirmación verificable en código** (sin un intent aprobado no se ejecuta el pago), y
- la **clave de idempotencia** (`payment_id → folio`: un segundo `confirmar_pago` tras ejecutar
  devuelve el **mismo folio**, no un segundo cargo).

Propiedades (data-model §1.1): `payment_id` opaco con prefijo `pay_`, CSPRNG (no adivinable), vida
corta (TTL), ligado a la terna. El reloj y la fábrica de `payment_id` son **inyectables** para pruebas
deterministas. Como NO hay callback entrante (Device Grant por *polling*, research D5), lo toca solo el
proceso del MCP: en memoria es suficiente para el MVP (Redis queda como opción real, como el vault).

El `IntentPago` lleva el número real del origen y el beneficiario completo (uso interno); NUNCA se
exponen al agente (eso lo hace `ResumenPago`).
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal

from src.mcp_cuentas.models_pago import EstadoIntent

Terna = tuple[str, str, str]  # (sub, azp, conversacion_id)

TTL_POR_DEFECTO_SEGUNDOS = 600  # 10 min; menor que la vida de la conversación


def _payment_id() -> str:
    """Genera un `payment_id` opaco y no adivinable (CSPRNG)."""
    return "pay_" + secrets.token_urlsafe(24)


@dataclass
class IntentPago:
    """Pago en curso (data-model §1.1). Estado interno del MCP; no se expone tal cual."""

    payment_id: str
    terna: Terna
    origen_numero: str  # número real del origen (resuelto del id_ref); uso interno
    origen_masked: str
    beneficiario: str  # beneficiario completo (texto del cliente); uso interno
    beneficiario_masked: str
    importe: Decimal
    moneda: str
    concepto: str  # saneado
    creado_en: datetime
    beneficiario_hash: str = ""  # [020] SHA-256 del beneficiario normalizado; binding, NO mostrable
    reserva_ref: str | None = (
        None  # [020] referencia de la reserva en el core (se fija al registrar)
    )
    estado: EstadoIntent = EstadoIntent.pendiente
    device_code: str | None = None  # handle del Device Grant (uso interno); nunca a la salida
    token_transaccion: str | None = (
        None  # token del step-up aprobado (uso interno); nunca a la salida
    )
    folio: str | None = None  # se fija al ejecutar (idempotencia payment_id→folio)


@dataclass
class AlmacenIntentsEnMemoria:
    """Almacén en memoria de intents de pago (un proceso MCP).

    `ttl_segundos`, `generador_id` y el reloj (`ahora` por llamada) son inyectables.
    """

    ttl_segundos: int = TTL_POR_DEFECTO_SEGUNDOS
    generador_id: Callable[[], str] = _payment_id
    _intents: dict[str, IntentPago] = field(default_factory=dict)

    def crear(
        self,
        *,
        terna: Terna,
        origen_numero: str,
        origen_masked: str,
        beneficiario: str,
        beneficiario_masked: str,
        importe: Decimal,
        moneda: str,
        concepto: str,
        ahora: datetime,
        payment_id: str | None = None,
        beneficiario_hash: str = "",
        reserva_ref: str | None = None,
    ) -> IntentPago:
        """Crea un intent pendiente y devuelve el objeto (su `payment_id` es la referencia opaca).

        [020] `payment_id` puede pasarse ya generado (para compartir la clave con la reserva del core);
        si no, se genera aquí. `beneficiario_hash`/`reserva_ref` ligan el intent al binding y a la reserva.
        """
        payment_id = payment_id or self.generador_id()
        intent = IntentPago(
            payment_id=payment_id,
            terna=terna,
            origen_numero=origen_numero,
            origen_masked=origen_masked,
            beneficiario=beneficiario,
            beneficiario_masked=beneficiario_masked,
            importe=importe,
            moneda=moneda,
            concepto=concepto,
            creado_en=ahora,
            beneficiario_hash=beneficiario_hash,
            reserva_ref=reserva_ref,
        )
        self._intents[payment_id] = intent
        return intent

    def obtener(self, *, terna: Terna, payment_id: str | None) -> IntentPago | None:
        """Devuelve el intent si existe y es de la terna; si no, `None`.

        Un `payment_id` de otra terna o inexistente se trata como inexistente (indistinguible,
        anti-enumeración): el handler lo mapea a `no_pertenece` sin revelar la causa. La **expiración
        por TTL** la decide el handler (`vencido`), para distinguir "no existe" (ajeno ⇒ `no_pertenece`)
        de "tu intent caducó" (propio ⇒ `pago_expirado`), lo cual no es una fuga de enumeración.
        """
        if not payment_id:
            return None
        intent = self._intents.get(payment_id)
        if intent is None or intent.terna != terna:
            return None
        return intent

    def vencido(self, intent: IntentPago, *, ahora: datetime) -> bool:
        """True si el intent superó su TTL. Un intent ya `ejecutado` nunca se considera vencido
        (el replay idempotente debe seguir resolviendo al mismo folio)."""
        if intent.estado == EstadoIntent.ejecutado:
            return False
        return ahora - intent.creado_en > timedelta(seconds=self.ttl_segundos)
