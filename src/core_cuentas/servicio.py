"""Lógica de negocio del pago en el core [021] (data-model.md INV-C*).

Reserva/captura/cancelación con fondos **sin hold** (INV-C2), idempotencia por `payment_id`
(INV-C5/C6), captura con la **instrucción guardada** (INV-C7), revalidación de fondos en captura
(INV-C9) y **expiración perezosa** por TTL propio del core (INV-C8, research.md D3). Reloj inyectable
para pruebas deterministas (D9).

Excepciones (mapeadas a HTTP por el server, y de vuelta a excepciones por el cliente del MCP, D7):
- `FondosInsuficientes` → 409 → `FondosInsuficientes` en el cliente.
- `OperacionInvalida` (codigo 4xx ≠ 409) → `CoreNoDisponible` en el cliente.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from src.core_cuentas.cliente_oidc import (
    AutorizacionInvalida,
    AutorizacionNoDisponible,
    ClienteOIDC,
)
from src.core_cuentas.models import ReservaIn
from src.core_cuentas.repositorio import Repositorio

_log = logging.getLogger("manubank.core.stepup")


def _mask(valor: str) -> str:
    """Enmascara un identificador revelando ≤ últimos 4 ('*** 1234'); ≤4 ⇒ '***' (refuerza SEC-004)."""
    limpio = "".join(ch for ch in (valor or "") if ch.isalnum())
    return "*** " + limpio[-4:] if len(limpio) > 4 else "***"


def _s256(code_verifier: str) -> str:
    """PKCE `code_challenge` = base64url(sha256(code_verifier)) sin relleno (RFC 7636)."""
    dig = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(dig).decode("ascii").rstrip("=")


class FondosInsuficientes(Exception):
    """La cuenta origen no cubre el importe (al registrar o capturar). NO es fallo del core."""


class OperacionInvalida(Exception):
    """Reserva inexistente/ajena/cerrada/expirada, origen no perteneciente o token ausente.

    `codigo` es el status HTTP a devolver (nunca 409, reservado a fondos insuficientes)."""

    def __init__(self, mensaje: str, *, codigo: int = 404) -> None:
        super().__init__(mensaje)
        self.codigo = codigo


class Servicio:
    def __init__(
        self,
        repo: Repositorio,
        *,
        ahora: Callable[[], datetime] | None = None,
        ttl_seg: int = 600,
        cliente_oidc: ClienteOIDC | None = None,
        issuer_esperado: str | None = None,
        acr_exigido: str = "strong",
        auth_ttl_seg: int = 300,
        gen_state: Callable[[], str] | None = None,
        gen_code_verifier: Callable[[], str] | None = None,
    ) -> None:
        self._repo = repo
        self._ahora = ahora or (lambda: datetime.now(UTC))
        self._ttl = ttl_seg
        # [030] step-up por enlace (banco como cliente OAuth). Inyectables para pruebas deterministas.
        self._oidc = cliente_oidc
        self._issuer_esperado = issuer_esperado
        self._acr_exigido = acr_exigido
        self._auth_ttl = auth_ttl_seg
        self._gen_state = gen_state or (lambda: secrets.token_urlsafe(24))
        self._gen_verifier = gen_code_verifier or (lambda: secrets.token_urlsafe(48))

    def registrar(self, *, sub: str, datos: ReservaIn) -> str:
        """Registra la reserva validando pertenencia + fondos SIN hold (INV-C2). Idempotente (INV-C5)."""
        with self._repo.lock:
            existente = self._repo.obtener_reserva(datos.payment_id)
            if existente is not None:
                return existente["reserva_ref"]  # idempotencia: misma reserva_ref, una sola fila
            cuenta = self._repo.cuenta_de(sub=sub, origen=datos.origen)
            if cuenta is None:
                raise OperacionInvalida("origen no pertenece al usuario", codigo=404)
            if Decimal(cuenta["saldo_disponible"]) < datos.importe:
                raise FondosInsuficientes(datos.payment_id)
            ahora = self._ahora()
            expira = ahora + timedelta(seconds=self._ttl)
            return self._repo.insertar_reserva(
                payment_id=datos.payment_id,
                sub=sub,
                origen=datos.origen,
                beneficiario=datos.beneficiario,
                importe=datos.importe,
                moneda=datos.moneda,
                concepto=datos.concepto,
                creado_en=ahora.isoformat(),
                expira_en=expira.isoformat(),
            )

    def capturar(self, *, sub: str, payment_id: str) -> str:
        """Captura por `payment_id` con la instrucción guardada (INV-C7). Idempotente (INV-C6); revalida
        fondos (INV-C9); aplica expiración perezosa (INV-C8). [029] Sin token de step-up (retirado).
        """
        with self._repo.lock:
            reserva = self._repo.obtener_reserva(payment_id)
            if reserva is None or reserva["sub"] != sub:
                # Ajena o inexistente: indistinguible (anti-enumeración).
                raise OperacionInvalida("reserva no encontrada", codigo=404)
            if reserva["estado"] == "capturada":
                return reserva["folio"]  # idempotencia: mismo folio, sin re-debitar
            if reserva["estado"] in ("cerrada", "expirada"):
                raise OperacionInvalida("reserva no capturable", codigo=404)
            if self._vencida(reserva):
                self._repo.marcar_estado(payment_id, "expirada")  # expiración perezosa (INV-C8)
                raise OperacionInvalida("reserva expirada", codigo=404)
            importe = Decimal(reserva["importe"])  # instrucción GUARDADA (INV-C7)
            cuenta = self._repo.cuenta_de(sub=sub, origen=reserva["origen"])
            if cuenta is None or Decimal(cuenta["saldo_disponible"]) < importe:
                raise FondosInsuficientes(payment_id)  # revalidación sin hold (INV-C9)
            return self._repo.capturar_tx(
                payment_id=payment_id, origen=reserva["origen"], importe=importe
            )

    def cancelar(self, *, sub: str, payment_id: str) -> None:
        """Cierra una reserva `registrada` (terminal). No-op idempotente si ya terminal/inexistente/ajena
        (FR-020). Sin fondos retenidos ⇒ nada que devolver."""
        with self._repo.lock:
            reserva = self._repo.obtener_reserva(payment_id)
            if reserva is not None and reserva["sub"] == sub and reserva["estado"] == "registrada":
                self._repo.marcar_estado(payment_id, "cerrada")

    # ---- Step-up por enlace [030] (banco como cliente OAuth) ----------------

    def iniciar_autorizacion(self, *, payment_id: str) -> dict:
        """[030] Inicia la autorización fuerte de una reserva `registrada`: genera `state` + `code_verifier`,
        hace PAR y devuelve `{authorize_url, importe, moneda, beneficiario_masked}` para que el borde muestre
        la página y redirija. No toca el saldo y NO exige identidad del dueño: el `payment_id` es una
        **capacidad opaca** (iniciar no mueve dinero). La identidad (`sub`==dueño) se exige en la VUELTA.
        """
        if self._oidc is None:
            raise OperacionInvalida("step-up no configurado", codigo=503)
        with self._repo.lock:
            reserva = self._repo.obtener_reserva(payment_id)
            if reserva is None:
                raise OperacionInvalida("reserva no encontrada", codigo=404)
            if reserva["estado"] != "registrada" or self._vencida(reserva):
                raise OperacionInvalida("reserva no autorizable", codigo=409)
            state = self._gen_state()
            code_verifier = self._gen_verifier()
            auth_expira = (self._ahora() + timedelta(seconds=self._auth_ttl)).isoformat()
            self._repo.fijar_autorizacion(
                payment_id=payment_id,
                state=state,
                code_verifier=code_verifier,
                acr_exigido=self._acr_exigido,
                auth_expira_en=auth_expira,
            )
            authorize_url = self._oidc.iniciar(
                state=state, code_challenge=_s256(code_verifier), acr_values=self._acr_exigido
            )
            return {
                "authorize_url": authorize_url,
                "importe": reserva["importe"],
                "moneda": reserva["moneda"],
                "beneficiario_masked": _mask(reserva["beneficiario"]),
            }

    def procesar_vuelta(self, *, code: str, state: str, iss: str) -> str:
        """[030] Procesa la vuelta de la aprobación, fail-closed. Devuelve `aprobado|rechazado|expirado|
        error`. `aprobado` ⇒ la reserva quedó `capturada` (débito durable). Cualquier verificación fallida
        ⇒ `rechazado` + reserva `cerrada`. AS caído ⇒ `error` (reserva intacta, se puede reintentar).
        """
        if self._oidc is None:
            return "error"
        with self._repo.lock:
            reserva = self._repo.obtener_por_state(state)
            if reserva is None:
                return "rechazado"  # `state` desconocido: vuelta sin flujo (INV-030-2)
            payment_id = reserva["payment_id"]
            if int(reserva["state_usado"] or 0) == 1:
                return "rechazado"  # replay del `state`
            self._repo.marcar_state_usado(payment_id)
            if reserva["estado"] == "capturada":
                return "aprobado"  # idempotente: ya capturado
            if reserva["estado"] in ("cerrada", "expirada"):
                return "rechazado"
            # Vigencia de la solicitud de autorización.
            if (
                reserva["auth_expira_en"]
                and datetime.fromisoformat(reserva["auth_expira_en"]) <= self._ahora()
            ):
                self._repo.marcar_estado(payment_id, "expirada")
                return "expirado"
            # (b) emisor esperado (RFC 9207).
            if self._issuer_esperado and iss != self._issuer_esperado:
                _log.warning(
                    "vuelta rechazada: iss no coincide (recibido=%r esperado=%r)",
                    iss,
                    self._issuer_esperado,
                )
                self._repo.marcar_estado(payment_id, "cerrada")
                return "rechazado"
            # Canje + verificación offline del token.
            try:
                claims = self._oidc.canjear(code=code, code_verifier=reserva["code_verifier"] or "")
            except AutorizacionNoDisponible as exc:
                _log.warning("vuelta error: AS no disponible en el canje: %s", exc)
                return "error"  # transitorio: no cerrar, se puede reintentar con un enlace nuevo
            except AutorizacionInvalida as exc:
                _log.warning("vuelta rechazada: token inválido en el canje: %s", exc)
                self._repo.marcar_estado(payment_id, "cerrada")
                return "rechazado"
            # (c) identidad: el autorizador debe ser el dueño del pago (025).
            if claims.sub != reserva["sub"]:
                _log.warning(
                    "vuelta rechazada: el sub del autorizador NO es el dueño del pago "
                    "(coincide=%s)",
                    claims.sub == reserva["sub"],
                )
                self._repo.marcar_estado(payment_id, "cerrada")
                return "rechazado"
            # (d) nivel de autenticación (acr) suficiente. [030] Si `acr_exigido` está vacío, se omite
            # (el IdP del demo da un solo nivel, SEC-021); con un valor concreto se exige coincidencia.
            if reserva["acr_exigido"] and claims.acr != reserva["acr_exigido"]:
                _log.warning(
                    "vuelta rechazada: acr insuficiente (recibido=%r exigido=%r)",
                    claims.acr,
                    reserva["acr_exigido"],
                )
                self._repo.marcar_estado(payment_id, "cerrada")
                return "rechazado"
            # Binding + fondos + captura atómica.
            importe = Decimal(reserva["importe"])
            cuenta = self._repo.cuenta_de(sub=reserva["sub"], origen=reserva["origen"])
            if cuenta is None or Decimal(cuenta["saldo_disponible"]) < importe:
                _log.warning("vuelta rechazada: fondos insuficientes en la captura")
                self._repo.marcar_estado(payment_id, "cerrada")
                return "rechazado"
            self._repo.autorizar_y_capturar_tx(
                payment_id=payment_id,
                origen=reserva["origen"],
                importe=importe,
                autorizador_sub=claims.sub,
            )
            return "aprobado"

    def estado_reserva(self, *, sub: str, payment_id: str) -> dict | None:
        """[030] Estado de la reserva del dueño para el *polling* del MCP; ajena/inexistente ⇒ None
        (indistinguible). No expone importe/beneficiario/`state`."""
        with self._repo.lock:
            reserva = self._repo.obtener_reserva(payment_id)
            if reserva is None or reserva["sub"] != sub:
                return None
            return {"estado": reserva["estado"], "folio": reserva["folio"]}

    def _vencida(self, reserva) -> bool:
        return datetime.fromisoformat(reserva["expira_en"]) <= self._ahora()
