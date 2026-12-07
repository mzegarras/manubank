"""Datos semilla del core [021] — espejo de `CoreCuentasFake._datos_demo/_movimientos_demo`.

Reproduce los clientes de prueba para que el quickstart y el demo funcionen al primer arranque
(data-model.md §6). Siembra **solo si la BD está vacía** (FR-022): `sembrar_si_vacia`.

- `cli-001`: ahorros `0011-2233-4455-1234` (PEN) + corriente `0011-2233-4455-9876` (USD), con
  movimientos en 2026-10/11/12 (incluye el par de cargos duplicados por `id_tx`).
- `cli-002`: sin cuentas (escenario `sin_cuentas`).
- `cli-003`: cuenta ajena `0022-2233-4455-5555` (PEN), para pertenencia cruzada.
"""

from __future__ import annotations

import sqlite3

from src.core_cuentas.db import esta_vacia

_AHORROS = "0011-2233-4455-1234"
_CORRIENTE = "0011-2233-4455-9876"
_AJENA = "0022-2233-4455-5555"

# (numero_cuenta, sub, tipo, moneda, saldo_disponible, estado)
_CUENTAS = [
    (_AHORROS, "cli-001", "ahorros", "PEN", "1530.75", "activa"),
    (_CORRIENTE, "cli-001", "corriente", "USD", "240.00", "activa"),
    (_AJENA, "cli-003", "ahorros", "PEN", "980.00", "activa"),
]

# (numero_cuenta, fecha_hora ISO, glosa, moneda, importe, saldo, id_tx)
_MOVIMIENTOS = [
    (_AHORROS, "2026-11-03T09:41:00", "Supermercado Metro Lima", "PEN", "-120.50", "1410.25", None),
    (
        _AHORROS,
        "2026-11-15T14:05:00",
        "Abono de haberes noviembre",
        "PEN",
        "1800.00",
        "3210.25",
        None,
    ),
    (
        _AHORROS,
        "2026-11-02T08:15:00",
        "Pago suscripcion gimnasio",
        "PEN",
        "-99.00",
        "1431.75",
        None,
    ),
    (_AHORROS, "2026-11-05T19:02:00", "Restaurante La Mar", "PEN", "-180.00", "1251.75", None),
    (_AHORROS, "2026-11-07T10:30:00", "Farmacia InkaFarma", "PEN", "-42.80", "1208.95", None),
    (_AHORROS, "2026-11-09T13:45:00", "Transferencia recibida", "PEN", "250.00", "1458.95", None),
    (_AHORROS, "2026-11-11T09:05:00", "Pago internet Movistar", "PEN", "-129.90", "1329.05", None),
    (_AHORROS, "2026-11-13T16:20:00", "Compra Falabella", "PEN", "-320.00", "1009.05", None),
    (
        _AHORROS,
        "2026-11-18T11:10:00",
        "Retiro cajero automatico",
        "PEN",
        "-200.00",
        "2810.25",
        None,
    ),
    (_AHORROS, "2026-11-20T20:00:00", "Cine y comida", "PEN", "-75.50", "2734.75", None),
    (_AHORROS, "2026-11-23T07:55:00", "Grifo Primax", "PEN", "-150.00", "2584.75", None),
    (_AHORROS, "2026-11-26T15:30:00", "Supermercado Wong", "PEN", "-210.40", "2374.35", None),
    # Mes previo (2026-10), para la consulta de meses previos.
    (
        _AHORROS,
        "2026-10-20T11:00:00",
        "Pago servicio de luz (octubre)",
        "PEN",
        "-85.30",
        "1530.75",
        None,
    ),
    # Mes actual de las pruebas de [013] (2026-12), con número de transacción (id_tx).
    (
        _AHORROS,
        "2026-12-01T08:30:00",
        "Abono de haberes diciembre",
        "PEN",
        "1800.00",
        "4174.35",
        "tx-cta-20261201-0001",
    ),
    # CARGO DUPLICADO: dos débitos idénticos salvo el id_tx (2 min de diferencia).
    (
        _AHORROS,
        "2026-12-02T09:15:00",
        "Pago suscripcion streaming",
        "PEN",
        "-39.90",
        "4134.45",
        "tx-cta-20261202-0004",
    ),
    (
        _AHORROS,
        "2026-12-02T09:17:00",
        "Pago suscripcion streaming",
        "PEN",
        "-39.90",
        "4094.55",
        "tx-cta-20261202-0005",
    ),
    # Mes actual (2026-12) en la cuenta CORRIENTE.
    (
        _CORRIENTE,
        "2026-12-01T12:00:00",
        "Transferencia a proveedor",
        "PEN",
        "-620.00",
        "1380.00",
        "tx-cte-20261201-0002",
    ),
    (
        _CORRIENTE,
        "2026-12-03T16:45:00",
        "Deposito en ventanilla",
        "PEN",
        "900.00",
        "2280.00",
        "tx-cte-20261203-0006",
    ),
    # cli-003: movimiento de SU cuenta (pertenencia cruzada).
    (_AJENA, "2026-11-07T10:00:00", "Compra en farmacia", "PEN", "-35.00", "945.00", None),
]


def sembrar(con: sqlite3.Connection) -> None:
    """Inserta los datos demo (sin comprobar si ya existen; usar `sembrar_si_vacia` en arranque)."""
    con.executemany(
        "INSERT INTO cuentas (numero_cuenta, sub, tipo, moneda, saldo_disponible, estado) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        _CUENTAS,
    )
    con.executemany(
        "INSERT INTO movimientos (numero_cuenta, fecha_hora, glosa, moneda, importe, saldo, id_tx) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        _MOVIMIENTOS,
    )
    con.commit()


def sembrar_si_vacia(con: sqlite3.Connection) -> bool:
    """Siembra solo si la BD no tiene cuentas (idempotente entre reinicios, FR-022). Devuelve si sembró."""
    if esta_vacia(con):
        sembrar(con)
        return True
    return False
