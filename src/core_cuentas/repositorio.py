"""Acceso a datos del core [021] — toda la lógica de pertenencia y de SQLite.

Reglas (data-model.md INV-C*): pertenencia por `sub` (INV-C1), comparación de números con
`normalizar_numero` (sin parciales, [005]), decimales con `decimal.Decimal`. El acceso se serializa con
un `RLock` (reentrante) porque FastAPI corre endpoints síncronos en threadpool y comparten una conexión;
el servicio envuelve los flujos compuestos (registrar/capturar) en `with repo.lock:` para que sean
atómicos (INV-C9), y los métodos vuelven a tomar el RLock sin bloquearse.
"""

from __future__ import annotations

import sqlite3
import threading
from decimal import Decimal

from src.core_cuentas.models import CuentaOut, MovimientoOut
from src.shared.identificadores import normalizar_numero


class Repositorio:
    def __init__(self, con: sqlite3.Connection, *, lock: threading.RLock | None = None) -> None:
        self._con = con
        self._lock = lock or threading.RLock()

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    @property
    def con(self) -> sqlite3.Connection:
        return self._con

    # ---- Consultas (US1/US2) -------------------------------------------------

    def cuentas_del_sub(self, sub: str, *, tipo: str | None = None) -> list[CuentaOut]:
        """Cuentas del titular `sub` (INV-C1); opcional filtro por `tipo` (data-model.md → Cuenta.tipo)."""
        sql = "SELECT numero_cuenta, tipo, moneda, saldo_disponible, estado FROM cuentas WHERE sub = ?"
        params: list[object] = [sub]
        if tipo is not None:
            sql += " AND tipo = ?"
            params.append(tipo)
        with self._lock:
            filas = self._con.execute(sql, params).fetchall()
        return [
            CuentaOut(
                numero_cuenta=f["numero_cuenta"],
                tipo=f["tipo"],
                moneda=f["moneda"],
                saldo_disponible=Decimal(f["saldo_disponible"]),
                estado=f["estado"],
            )
            for f in filas
        ]

    def movimientos_del_sub(
        self,
        sub: str,
        *,
        anio: int,
        mes: int,
        tipo: str | None = None,
        numero: str | None = None,
    ) -> list[MovimientoOut]:
        """Movimientos del mes calendario de las cuentas del `sub`. Acota por `tipo`/`numero` ya validado
        como propio: un `numero` ajeno/inexistente ⇒ lista vacía (INV-CR7, anti-enumeración)."""
        prefijo = f"{anio:04d}-{mes:02d}"
        sql = (
            "SELECT m.numero_cuenta, m.fecha_hora, m.glosa, m.moneda, m.importe, m.saldo, m.id_tx "
            "FROM movimientos m JOIN cuentas c ON c.numero_cuenta = m.numero_cuenta "
            "WHERE c.sub = ? AND substr(m.fecha_hora, 1, 7) = ?"
        )
        params: list[object] = [sub, prefijo]
        if tipo is not None:
            sql += " AND c.tipo = ?"
            params.append(tipo)
        with self._lock:
            filas = self._con.execute(sql, params).fetchall()
        movimientos = [
            MovimientoOut(
                numero_cuenta=f["numero_cuenta"],
                fecha_hora=f["fecha_hora"],
                glosa=f["glosa"],
                moneda=f["moneda"],
                importe=Decimal(f["importe"]),
                saldo=Decimal(f["saldo"]),
                id_tx=f["id_tx"],
            )
            for f in filas
        ]
        if numero:
            objetivo = normalizar_numero(numero)
            movimientos = [m for m in movimientos if normalizar_numero(m.numero_cuenta) == objetivo]
        return movimientos

    # ---- Cuentas / fondos (US3/US4) -----------------------------------------

    def cuenta_de(self, *, sub: str, origen: str) -> sqlite3.Row | None:
        """Cuenta `origen` del `sub` (pertenencia + lectura de saldo), comparación normalizada."""
        objetivo = normalizar_numero(origen)
        with self._lock:
            filas = self._con.execute(
                "SELECT numero_cuenta, moneda, saldo_disponible FROM cuentas WHERE sub = ?", (sub,)
            ).fetchall()
        return next((f for f in filas if normalizar_numero(f["numero_cuenta"]) == objetivo), None)

    # ---- Reservas (US3/US4) --------------------------------------------------

    def obtener_reserva(self, payment_id: str) -> sqlite3.Row | None:
        with self._lock:
            return self._con.execute(
                "SELECT * FROM reservas WHERE payment_id = ?", (payment_id,)
            ).fetchone()

    def _contar(self, condicion: str) -> int:
        return int(
            self._con.execute(f"SELECT COUNT(*) AS n FROM reservas WHERE {condicion}").fetchone()[
                "n"
            ]
        )

    def insertar_reserva(
        self,
        *,
        payment_id: str,
        sub: str,
        origen: str,
        beneficiario: str,
        importe: Decimal,
        moneda: str,
        concepto: str,
        creado_en: str,
        expira_en: str,
    ) -> str:
        """Inserta la reserva (RSV-NNNN) y la devuelve. La idempotencia la resuelve el servicio (comprueba
        existencia antes, bajo el mismo lock)."""
        with self._lock:
            reserva_ref = f"RSV-{self._contar('1=1') + 1:04d}"
            self._con.execute(
                "INSERT INTO reservas (payment_id, sub, origen, beneficiario, importe, moneda, "
                "concepto, estado, reserva_ref, folio, creado_en, expira_en) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'registrada', ?, NULL, ?, ?)",
                (
                    payment_id,
                    sub,
                    origen,
                    beneficiario,
                    str(importe),
                    moneda,
                    concepto,
                    reserva_ref,
                    creado_en,
                    expira_en,
                ),
            )
            self._con.commit()
        return reserva_ref

    def marcar_estado(self, payment_id: str, estado: str) -> None:
        with self._lock:
            self._con.execute(
                "UPDATE reservas SET estado = ? WHERE payment_id = ?", (estado, payment_id)
            )
            self._con.commit()

    # ---- Correlación OAuth del step-up [030] --------------------------------

    def fijar_autorizacion(
        self,
        *,
        payment_id: str,
        state: str,
        code_verifier: str,
        acr_exigido: str,
        auth_expira_en: str,
    ) -> None:
        """[030] Guarda la correlación (`state`/`code_verifier`/acr/vigencia) junto a la reserva, lado
        servidor; `code_verifier` NUNCA sale. Resetea `state_usado`."""
        with self._lock:
            self._con.execute(
                "UPDATE reservas SET state = ?, code_verifier = ?, state_usado = 0, "
                "acr_exigido = ?, auth_expira_en = ? WHERE payment_id = ?",
                (state, code_verifier, acr_exigido, auth_expira_en, payment_id),
            )
            self._con.commit()

    def obtener_por_state(self, state: str) -> sqlite3.Row | None:
        """[030] Resuelve la reserva por `state` (marca de correlación de un solo uso)."""
        with self._lock:
            return self._con.execute("SELECT * FROM reservas WHERE state = ?", (state,)).fetchone()

    def marcar_state_usado(self, payment_id: str) -> None:
        with self._lock:
            self._con.execute(
                "UPDATE reservas SET state_usado = 1 WHERE payment_id = ?", (payment_id,)
            )
            self._con.commit()

    def borrar_correlacion(self, payment_id: str) -> None:
        """[030] Borra `state`/`code_verifier` tras verificar (no se conservan, INV-030-4)."""
        with self._lock:
            self._con.execute(
                "UPDATE reservas SET state = NULL, code_verifier = NULL WHERE payment_id = ?",
                (payment_id,),
            )
            self._con.commit()

    def autorizar_y_capturar_tx(
        self, *, payment_id: str, origen: str, importe: Decimal, autorizador_sub: str
    ) -> str:
        """[030] Autoriza (fija `autorizador_sub`) + captura (debita, folio, `capturada`) en una sola
        transacción. El servicio ya verificó binding/identidad/acr/iss/un-solo-uso bajo el mismo lock.
        """
        with self._lock:
            try:
                folio = f"PAY-{self._contar('folio IS NOT NULL') + 1:04d}"
                fila = self._con.execute(
                    "SELECT saldo_disponible FROM cuentas WHERE numero_cuenta = ?", (origen,)
                ).fetchone()
                nuevo = Decimal(fila["saldo_disponible"]) - importe
                self._con.execute(
                    "UPDATE cuentas SET saldo_disponible = ? WHERE numero_cuenta = ?",
                    (str(nuevo), origen),
                )
                self._con.execute(
                    "UPDATE reservas SET estado = 'capturada', folio = ?, autorizador_sub = ?, "
                    "state = NULL, code_verifier = NULL WHERE payment_id = ?",
                    (folio, autorizador_sub, payment_id),
                )
                self._con.commit()
            except Exception:
                self._con.rollback()
                raise
        return folio

    def capturar_tx(self, *, payment_id: str, origen: str, importe: Decimal) -> str:
        """Debita el origen, marca la reserva `capturada` con folio (PAY-NNNN) y lo devuelve, en una
        transacción. El servicio ya validó expiración/fondos/idempotencia bajo el mismo lock (INV-C6/C9).
        """
        with self._lock:
            try:
                folio = f"PAY-{self._contar('folio IS NOT NULL') + 1:04d}"
                fila = self._con.execute(
                    "SELECT saldo_disponible FROM cuentas WHERE numero_cuenta = ?", (origen,)
                ).fetchone()
                nuevo = Decimal(fila["saldo_disponible"]) - importe
                self._con.execute(
                    "UPDATE cuentas SET saldo_disponible = ? WHERE numero_cuenta = ?",
                    (str(nuevo), origen),
                )
                self._con.execute(
                    "UPDATE reservas SET estado = 'capturada', folio = ? WHERE payment_id = ?",
                    (folio, payment_id),
                )
                self._con.commit()
            except Exception:
                self._con.rollback()
                raise
        return folio
