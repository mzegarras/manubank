"""Capa SQLite del core [021].

Conexión, esquema idempotente y utilidades. La BD es **durable** (archivo en volumen; FR-021):
`MANUBANK_CORE_DB_PATH` (default `/data/core_cuentas.db`). Decimales se guardan como **texto** y se
operan con `decimal.Decimal` en código. La siembra (seed.py) solo corre si la BD está vacía (FR-022).
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = "/data/core_cuentas.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS cuentas (
  numero_cuenta     TEXT PRIMARY KEY,
  sub               TEXT NOT NULL,
  tipo              TEXT NOT NULL CHECK (tipo IN ('ahorros','corriente')),
  moneda            TEXT NOT NULL,
  saldo_disponible  TEXT NOT NULL,
  estado            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_cuentas_sub ON cuentas(sub);

CREATE TABLE IF NOT EXISTS movimientos (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  numero_cuenta TEXT NOT NULL REFERENCES cuentas(numero_cuenta),
  fecha_hora    TEXT NOT NULL,
  glosa         TEXT NOT NULL,
  moneda        TEXT NOT NULL,
  importe       TEXT NOT NULL,
  saldo         TEXT NOT NULL,
  id_tx         TEXT
);
CREATE INDEX IF NOT EXISTS ix_mov_cuenta_fecha ON movimientos(numero_cuenta, fecha_hora);

CREATE TABLE IF NOT EXISTS reservas (
  payment_id    TEXT PRIMARY KEY,
  sub           TEXT NOT NULL,
  origen        TEXT NOT NULL,
  beneficiario  TEXT NOT NULL,
  importe       TEXT NOT NULL,
  moneda        TEXT NOT NULL,
  concepto      TEXT NOT NULL,
  estado        TEXT NOT NULL DEFAULT 'registrada',
  reserva_ref   TEXT NOT NULL,
  folio         TEXT,
  creado_en     TEXT NOT NULL,
  expira_en     TEXT NOT NULL,
  -- [030] correlación OAuth del step-up por enlace (binding del lado del banco)
  state           TEXT,
  code_verifier   TEXT,
  state_usado     INTEGER NOT NULL DEFAULT 0,
  acr_exigido     TEXT,
  autorizador_sub TEXT,
  auth_expira_en  TEXT
);
"""

# [030] Columnas de correlación OAuth añadidas a `reservas` (migración idempotente para BD durable previa).
_COLUMNAS_030 = (
    ("state", "TEXT"),
    ("code_verifier", "TEXT"),
    ("state_usado", "INTEGER NOT NULL DEFAULT 0"),
    ("acr_exigido", "TEXT"),
    ("autorizador_sub", "TEXT"),
    ("auth_expira_en", "TEXT"),
)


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
    _migrar_reservas_030(con)
    con.commit()


def _migrar_reservas_030(con: sqlite3.Connection) -> None:
    """Añade las columnas `[030]` a una tabla `reservas` preexistente (BD durable), idempotente."""
    existentes = {f["name"] for f in con.execute("PRAGMA table_info(reservas)").fetchall()}
    for nombre, tipo in _COLUMNAS_030:
        if nombre not in existentes:
            con.execute(f"ALTER TABLE reservas ADD COLUMN {nombre} {tipo}")


def esta_vacia(con: sqlite3.Connection) -> bool:
    """True si no hay cuentas sembradas (criterio de siembra idempotente, FR-022)."""
    fila = con.execute("SELECT COUNT(*) AS n FROM cuentas").fetchone()
    return int(fila["n"]) == 0
