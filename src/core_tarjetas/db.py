"""Capa SQLite del core de tarjetas [031] (espejo de `core_cuentas/db.py`, sin `reservas`).

Conexión, esquema idempotente y utilidades. La BD es **durable** (archivo en volumen; FR-010):
`MANUBANK_CORE_DB_PATH` (default `/data/core_tarjetas.db`). Decimales se guardan como **texto** y se
operan con `decimal.Decimal` en código; los flags de control de uso como **INTEGER nullable** para
preservar el tri-estado (`1`=True, `0`=False, `NULL`=no disponible; data-model.md → Tarjeta.
compras_internet/compras_extranjero). La siembra (seed.py) solo corre si la BD está vacía (FR-011).
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = "/data/core_tarjetas.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS tarjetas (
  numero_tarjeta      TEXT PRIMARY KEY,
  sub                 TEXT NOT NULL,
  tipo                TEXT NOT NULL CHECK (tipo IN ('credito','debito')),
  marca               TEXT NOT NULL,
  moneda              TEXT NOT NULL,
  estado              TEXT NOT NULL,
  compras_internet    INTEGER,   -- tri-estado: 1/0/NULL (no se asume default)
  compras_extranjero  INTEGER    -- tri-estado: 1/0/NULL
);
CREATE INDEX IF NOT EXISTS ix_tarjetas_sub ON tarjetas(sub);

CREATE TABLE IF NOT EXISTS movimientos (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  numero_tarjeta TEXT NOT NULL REFERENCES tarjetas(numero_tarjeta),
  fecha_hora    TEXT NOT NULL,
  glosa         TEXT NOT NULL,
  moneda        TEXT NOT NULL,
  importe       TEXT NOT NULL,
  saldo         TEXT NOT NULL,
  id_tx         TEXT
);
CREATE INDEX IF NOT EXISTS ix_mov_tarjeta_fecha ON movimientos(numero_tarjeta, fecha_hora);
"""


def ruta_db() -> str:
    return os.getenv("MANUBANK_CORE_DB_PATH", DEFAULT_DB_PATH)


def conectar(path: str | None = None) -> sqlite3.Connection:
    """Abre (y crea el directorio de) la BD. `check_same_thread=False`: el acceso se serializa con un
    lock en el repositorio (FastAPI corre endpoints síncronos en threadpool)."""
    p = path or ruta_db()
    if p != ":memory:":
        Path(p).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def crear_esquema(con: sqlite3.Connection) -> None:
    con.executescript(ESQUEMA)
    con.commit()


def esta_vacia(con: sqlite3.Connection) -> bool:
    """True si no hay tarjetas sembradas (criterio de siembra idempotente, FR-011)."""
    fila = con.execute("SELECT COUNT(*) AS n FROM tarjetas").fetchone()
    return int(fila["n"]) == 0
