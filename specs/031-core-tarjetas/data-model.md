# Data Model — Core de Tarjetas [031]

Fuente canónica de entidades, esquema SQLite e invariantes verificables (`INV-CT*`). Espejo recortado
de `021` (sin reservas/pagos). Los decimales se guardan como **texto** y se operan con
`decimal.Decimal`; los flags tri-estado como `INTEGER` nullable.

## 1. Entidades

### 1.1 Tarjeta (tabla `tarjetas`)

| Campo | Tipo (SQLite) | Notas |
|-------|---------------|-------|
| `numero_tarjeta` | `TEXT PRIMARY KEY` | PAN completo (SENSIBLE; nunca sale del MCP en claro). |
| `sub` | `TEXT NOT NULL` | titular (del token); índice `ix_tarjetas_sub`. |
| `tipo` | `TEXT NOT NULL CHECK (tipo IN ('credito','debito'))` | |
| `marca` | `TEXT NOT NULL` | `visa`, `mastercard`, `amex`, … |
| `moneda` | `TEXT NOT NULL` | ISO 4217 (`PEN`, `USD`). |
| `estado` | `TEXT NOT NULL` | `activa`/`bloqueada`/`vencida`/`cancelada`. |
| `compras_internet` | `INTEGER` (nullable) | tri-estado: `1`=True, `0`=False, `NULL`=no disponible. |
| `compras_extranjero` | `INTEGER` (nullable) | tri-estado (idem). |

### 1.2 Movimiento de tarjeta (tabla `movimientos`)

| Campo | Tipo (SQLite) | Notas |
|-------|---------------|-------|
| `id` | `INTEGER PRIMARY KEY AUTOINCREMENT` | interno. |
| `numero_tarjeta` | `TEXT NOT NULL REFERENCES tarjetas(numero_tarjeta)` | |
| `fecha_hora` | `TEXT NOT NULL` | ISO 8601; el mes se filtra por `substr(fecha_hora,1,7)`. |
| `glosa` | `TEXT NOT NULL` | texto crudo del origen (el saneo es del MCP, `016`). |
| `moneda` | `TEXT NOT NULL` | ISO 4217. |
| `importe` | `TEXT NOT NULL` | con signo: negativo=consumo, positivo=abono/pago. |
| `saldo` | `TEXT NOT NULL` | saldo resultante. |
| `id_tx` | `TEXT` (nullable) | nº de transacción del origen; distingue duplicados (`013`). |

Índice `ix_mov_tarjeta_fecha` sobre `(numero_tarjeta, fecha_hora)`.

### 1.3 Modelos de salida (`src/core_tarjetas/models.py`)

Producen **exactamente** el JSON que el cliente del MCP valida (`Tarjeta` / `MovimientoTarjeta` de
`src/mcp_tarjetas/models.py`):

- **`TarjetaOut`**: `numero_tarjeta: str`, `tipo: str`, `marca: str`, `moneda: str`, `estado: str`,
  `compras_internet: bool | None`, `compras_extranjero: bool | None`. Sin serializadores especiales
  (los bool/None viajan como JSON `true`/`false`/`null`).
- **`MovimientoTarjetaOut`**: `numero_tarjeta: str`, `fecha_hora: datetime` (serializa ISO),
  `glosa: str`, `moneda: str`, `importe: Decimal` (serializa texto), `saldo: Decimal` (texto),
  `id_tx: str | None = None`.

## 2. Esquema (resumen DDL)

```sql
CREATE TABLE IF NOT EXISTS tarjetas (
  numero_tarjeta      TEXT PRIMARY KEY,
  sub                 TEXT NOT NULL,
  tipo                TEXT NOT NULL CHECK (tipo IN ('credito','debito')),
  marca               TEXT NOT NULL,
  moneda              TEXT NOT NULL,
  estado              TEXT NOT NULL,
  compras_internet    INTEGER,       -- tri-estado: 1/0/NULL
  compras_extranjero  INTEGER        -- tri-estado: 1/0/NULL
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
```

BD durable (`MANUBANK_CORE_DB_PATH`, default `/data/core_tarjetas.db`); `check_same_thread=False` +
`RLock` en el repositorio (endpoints síncronos en threadpool de FastAPI). Sin tabla `reservas`
(read-only).

## 3. Invariantes verificables (INV-CT*)

- **INV-CT1 (pertenencia)**: toda consulta filtra por `sub` del token; jamás por un número recibido como
  argumento. (FR-001)
- **INV-CT2 (resource server)**: con `MANUBANK_APP_TOKEN_AUDIENCE=manubank-core-tarjetas`, se verifica
  `aud` propia + scope **antes** de tocar la BD; token ausente/ilegible/firma/exp/`aud` ajena ⇒ **401**;
  scope insuficiente ⇒ **403**. Fail-closed. (FR-002)
- **INV-CT3 (sin tarjetas)**: `sub` sin tarjetas ⇒ `200 []` (no error). (FR-006)
- **INV-CT4 (tri-estado)**: un flag `NULL` en BD se devuelve como `null` (no `false`); el core no asume
  default. (FR-005)
- **INV-CT5 (filtro por tipo)**: `tipo=credito|debito` acota tarjetas y movimientos (cruzando con la
  tarjeta dueña). (FR-004/FR-008)
- **INV-CT6 (periodo vacío)**: mes sin movimientos ⇒ `200 []`. (FR-009)
- **INV-CT7 (selector `numero`)**: `numero` normalizado (sin parciales, `005`); ajeno/inexistente ⇒
  `200 []` indistinguible de "sin movimientos de esa tarjeta". (FR-003/FR-008)
- **INV-CT8 (duplicados)**: dos movimientos iguales en glosa/importe/tarjeta con `id_tx` distinto se
  devuelven ambos (distinguibles). (US2)
- **INV-CT9 (glosa cruda)**: el core devuelve la glosa sin sanear; el saneo es del MCP (`016`). (FR-020)
- **INV-CT10 (durabilidad + siembra)**: la BD persiste entre reinicios; `sembrar_si_vacia` solo siembra
  si no hay tarjetas. (FR-010/FR-011)
- **INV-CT11 (auditoría sin PII)**: cada operación se audita con identidad hasheada, `num_items`,
  `periodo` (consultas) y `capacidad` (scope); nunca número de tarjeta, glosa ni montos. (FR-021)

## 4. Datos semilla (`src/core_tarjetas/seed.py`)

Espejo de `CoreTarjetasFake._datos_demo()` / `_movimientos_demo()` (números, flags y movimientos
idénticos) para que el quickstart, el demo y los evals de comportamiento funcionen al primer arranque:

- **cli-001**: crédito `4111-1111-1111-4321` (PEN, internet=1/extranjero=0) + débito
  `5500-0000-0000-6789` (USD, internet=0/extranjero=**NULL** → "no disponible"). Movimientos en
  2026-10/11/12, incluyendo el **par de cargos duplicados** por `id_tx` (`tx-20261202-0007/0008`) sobre
  el crédito.
- **cli-002**: sin tarjetas (escenario `sin_tarjetas`).
- **cli-003**: crédito ajeno `4222-2222-2222-7777` (PEN) con su propio movimiento (pertenencia cruzada).

Siembra **solo si la BD está vacía** (idempotente entre reinicios, FR-011).

## 5. Configuración (reutiliza `src/shared/config.py`)

| Variable | Uso | Default |
|----------|-----|---------|
| `MANUBANK_CORE_TARJETAS_URL` | URL del core que usa `mcp-tarjetas` | `http://localhost:9001` |
| `MANUBANK_CORE_HOST` / `MANUBANK_CORE_PORT` | bind del servidor (por contenedor) | `0.0.0.0` / `9001` |
| `MANUBANK_CORE_DB_PATH` | ruta BD durable | `/data/core_tarjetas.db` |
| `MANUBANK_CORE_SEED` | sembrar si vacía | `true` |
| `MANUBANK_CORE_FAKE` | **ya no selecciona fake en `mcp-tarjetas`** (D6); el server siempre usa HTTP | `false` |
| `MANUBANK_CORE_OBO` | activa el canje delegado MCP→core en el cliente | `false` |
| `MANUBANK_APP_TOKEN_AUDIENCE` (en `core-tarjetas`) | exige `aud=manubank-core-tarjetas` + scope | (sin setear ⇒ relajado) |
| `MANUBANK_OIDC_ISSUER` / client-credentials | verificación OIDC (JWKS) | del realm |

## 6. Identidad / scopes (realm Keycloak)

- Cliente scope `aud-core-tarjetas` (audience-mapper → `manubank-core-tarjetas`).
- Scopes de capacidad: `core:tarjetas:leer`, `core:tarjetas:movimientos:leer`.
- Añadidos a `optionalClientScopes` de `mcp-tarjetas` (ya tiene `standard.token.exchange.enabled`).
- Cliente resource-server `manubank-core-tarjetas` (espejo de `manubank-core`).
