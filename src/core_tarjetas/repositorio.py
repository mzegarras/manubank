"""Acceso a datos del core de tarjetas [031] — toda la lógica de pertenencia y de SQLite.

Reglas (data-model.md INV-CT*): pertenencia por `sub` (INV-CT1), comparación de números con
`normalizar_numero` (sin parciales, [005]), decimales con `decimal.Decimal`, flags tri-estado
`bool | None`. El acceso se serializa con un `RLock` (reentrante) porque FastAPI corre endpoints
síncronos en threadpool y comparten una conexión. Read-only: no hay escritura.
"""

from __future__ import annotations

import sqlite3
import threading
from decimal import Decimal

from src.core_tarjetas.models import MovimientoTarjetaOut, TarjetaOut
from src.shared.identificadores import normalizar_numero


def _tri_estado(v: int | None) -> bool | None:
    """Mapea el INTEGER nullable de SQLite al tri-estado del flag (INV-CT4): None se preserva como
    'no disponible'; nunca se asume un default."""
    return None if v is None else bool(v)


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

    def tarjetas_del_sub(self, sub: str, *, tipo: str | None = None) -> list[TarjetaOut]:
        """Tarjetas del titular `sub` (INV-CT1); opcional filtro por `tipo` (data-model.md →
        Tarjeta.tipo). Flags tri-estado preservados (INV-CT4)."""
        sql = (
            "SELECT numero_tarjeta, tipo, marca, moneda, estado, compras_internet, "
            "compras_extranjero FROM tarjetas WHERE sub = ?"
        )
        params: list[object] = [sub]
        if tipo is not None:
            sql += " AND tipo = ?"
            params.append(tipo)
        with self._lock:
            filas = self._con.execute(sql, params).fetchall()
        return [
            TarjetaOut(
                numero_tarjeta=f["numero_tarjeta"],
                tipo=f["tipo"],
                marca=f["marca"],
                moneda=f["moneda"],
                estado=f["estado"],
                compras_internet=_tri_estado(f["compras_internet"]),
                compras_extranjero=_tri_estado(f["compras_extranjero"]),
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
    ) -> list[MovimientoTarjetaOut]:
        """Movimientos del mes calendario de las tarjetas del `sub`. Acota por `tipo`/`numero` ya
        validado como propio: un `numero` ajeno/inexistente ⇒ lista vacía (INV-CT7, anti-enumeración).
        """
        prefijo = f"{anio:04d}-{mes:02d}"
        sql = (
            "SELECT m.numero_tarjeta, m.fecha_hora, m.glosa, m.moneda, m.importe, m.saldo, m.id_tx "
            "FROM movimientos m JOIN tarjetas t ON t.numero_tarjeta = m.numero_tarjeta "
            "WHERE t.sub = ? AND substr(m.fecha_hora, 1, 7) = ?"
        )
        params: list[object] = [sub, prefijo]
        if tipo is not None:
            sql += " AND t.tipo = ?"
            params.append(tipo)
        with self._lock:
            filas = self._con.execute(sql, params).fetchall()
        movimientos = [
            MovimientoTarjetaOut(
                numero_tarjeta=f["numero_tarjeta"],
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
            movimientos = [
                m for m in movimientos if normalizar_numero(m.numero_tarjeta) == objetivo
            ]
        return movimientos
