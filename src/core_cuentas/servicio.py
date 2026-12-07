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

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from src.core_cuentas.models import ReservaIn
from src.core_cuentas.repositorio import Repositorio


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
    ) -> None:
        self._repo = repo
        self._ahora = ahora or (lambda: datetime.now(UTC))
        self._ttl = ttl_seg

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

    def capturar(self, *, sub: str, payment_id: str, token_transaccion: str) -> str:
        """Captura por `payment_id` con la instrucción guardada (INV-C7). Idempotente (INV-C6); revalida
        fondos (INV-C9); aplica expiración perezosa (INV-C8); exige token no vacío (INV-C10)."""
        if not token_transaccion:
            raise OperacionInvalida("falta el token de transacción", codigo=400)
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

    def _vencida(self, reserva) -> bool:
        return datetime.fromisoformat(reserva["expira_en"]) <= self._ahora()
