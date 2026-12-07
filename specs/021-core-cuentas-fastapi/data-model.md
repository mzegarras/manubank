# Data Model — 021 Core de Cuentas

Fuente canónica de entidades, esquema SQLite e invariantes verificables (`INV-C*`) de la **lógica de
negocio del core**. Los nombres de campo de salida son **espejo** de `Cuenta`/`MovimientoCuenta` del MCP
(D8) para garantizar el drop-in (FR-025).

## 1. Entidades

### 1.1 Cliente
Titular de cuentas, identificado por el `sub` del token verificado. No se almacena PII adicional.

| Campo | Tipo | Notas |
|-------|------|-------|
| `sub` | str | Identidad del titular (del token OBO); clave de partición de pertenencia. |

### 1.2 Cuenta
| Campo | Tipo | Restricciones |
|-------|------|---------------|
| `numero_cuenta` | str | **PK**. Número completo (sensible; nunca sale del MCP hacia el LLM). |
| `sub` | str | Titular (FK lógica a Cliente). Pertenencia se filtra por aquí. |
| `tipo` | enum | `ahorros` \| `corriente`. |
| `moneda` | str | ISO 4217 (`PEN`, `USD`). |
| `saldo_disponible` | Decimal | ≥ 0. Serializado como string. **Debitado** solo por captura (D4). |
| `estado` | enum | `activa` \| `bloqueada` \| `inactiva` \| `cerrada`. |

### 1.3 Movimiento
| Campo | Tipo | Restricciones |
|-------|------|---------------|
| `id` | int | **PK** autoincremental (interno). |
| `numero_cuenta` | str | FK a Cuenta. |
| `fecha_hora` | datetime | Momento del movimiento (ISO 8601). |
| `glosa` | str | Texto libre del origen (**crudo**; el saneo es del MCP, [016]). |
| `moneda` | str | ISO 4217. |
| `importe` | Decimal | **Con signo**: negativo=cargo, positivo=abono. |
| `saldo` | Decimal | Saldo resultante tras el movimiento. |
| `id_tx` | str \| null | Nº de transacción del origen (no sensible); distingue duplicados ([013]). |

### 1.4 Reserva (Intención de pago)
| Campo | Tipo | Restricciones |
|-------|------|---------------|
| `payment_id` | str | **PK**. Lo provee el MCP; **clave de idempotencia** (INV-C5/C6). |
| `sub` | str | Titular que la creó (partición). |
| `origen` | str | Número de cuenta origen (debe pertenecer a `sub`). |
| `beneficiario` | str | Beneficiario (instrucción guardada). |
| `importe` | Decimal | > 0. |
| `moneda` | str | ISO 4217. |
| `concepto` | str | Concepto (instrucción guardada). |
| `estado` | enum | `registrada` → `capturada` \| `cerrada` \| `expirada`. |
| `reserva_ref` | str | Referencia devuelta al registrar (`RSV-NNNN`). |
| `folio` | str \| null | Comprobante del pago al capturar (`PAY-NNNN`). |
| `creado_en` | datetime | Instante de creación (reloj del core). |
| `expira_en` | datetime | `creado_en + TTL` (D3). |

### 1.5 Pago ejecutado
No es tabla propia: es la reserva en estado `capturada` con `folio` != null (más el débito aplicado a la
cuenta origen y, opcionalmente, un movimiento de cargo insertado).

## 2. Esquema SQLite (orientativo)

```sql
CREATE TABLE IF NOT EXISTS cuentas (
  numero_cuenta     TEXT PRIMARY KEY,
  sub               TEXT NOT NULL,
  tipo              TEXT NOT NULL CHECK (tipo IN ('ahorros','corriente')),
  moneda            TEXT NOT NULL,
  saldo_disponible  TEXT NOT NULL,                 -- Decimal como texto
  estado            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_cuentas_sub ON cuentas(sub);

CREATE TABLE IF NOT EXISTS movimientos (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  numero_cuenta TEXT NOT NULL REFERENCES cuentas(numero_cuenta),
  fecha_hora    TEXT NOT NULL,                     -- ISO 8601
  glosa         TEXT NOT NULL,
  moneda        TEXT NOT NULL,
  importe       TEXT NOT NULL,                     -- Decimal con signo
  saldo         TEXT NOT NULL,
  id_tx         TEXT
);
CREATE INDEX IF NOT EXISTS ix_mov_cuenta_fecha ON movimientos(numero_cuenta, fecha_hora);

CREATE TABLE IF NOT EXISTS reservas (
  payment_id    TEXT PRIMARY KEY,                  -- idempotencia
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
  expira_en     TEXT NOT NULL
);
```

Decimales se guardan como texto y se operan con `decimal.Decimal` en código (evita binario flotante).

## 3. Transiciones de estado de la Reserva

```
            registrar
   (none) ───────────────▶ registrada
                               │
         capturar (fondos ok,  │  capturar (vencida) ───▶ expirada  (terminal, no capturable)
         no vencida)           │  cancelar ────────────▶ cerrada    (terminal)
                               ▼
                           capturada (folio != null, saldo debitado) [terminal]
```

- `capturada`, `cerrada`, `expirada` son **terminales**.
- Recapturar una `capturada` ⇒ mismo `folio` (idempotente), sin re-debitar (INV-C6).
- Capturar una `cerrada`/`expirada`/inexistente ⇒ error (no ejecuta) ⇒ cliente lo ve como
  `CoreNoDisponible` (D7).

## 4. Invariantes verificables (INV-C*)

- **INV-C1 (pertenencia)**: toda consulta y toda operación filtra por el `sub` del token; una cuenta cuyo
  `sub` ≠ el del token es **invisible** (no se distingue de inexistente).
- **INV-C2 (saldo intacto al registrar)**: `registrar` NO modifica `saldo_disponible` de ninguna cuenta
  (SC-003). Valida `saldo_disponible ≥ importe` **sin** hold.
- **INV-C3 (fondos insuficientes = estado propio)**: `saldo_disponible < importe` al registrar o capturar
  ⇒ **409** (no es `error_origen`).
- **INV-C4 (sin movimiento de dinero al preparar)**: registrar no inserta movimientos ni cambia saldos.
- **INV-C5 (idempotencia de registro)**: registrar dos veces con el mismo `payment_id` ⇒ misma
  `reserva_ref`, una sola fila.
- **INV-C6 (idempotencia de captura)**: capturar dos veces con el mismo `payment_id` ⇒ mismo `folio`, un
  solo débito (`saldo` cambia una sola vez).
- **INV-C7 (instrucción guardada)**: la captura ejecuta con `origen/beneficiario/importe/moneda/concepto`
  de la **reserva**; cualquier dato reenviado por el llamante al capturar se ignora (SC-005).
- **INV-C8 (TTL del core)**: capturar una reserva `registrada` con `expira_en ≤ ahora()` ⇒ transición a
  `expirada`, **no** captura.
- **INV-C9 (revalidación en captura)**: la captura revalida fondos dentro de la transacción; si ya no
  alcanzan ⇒ 409 y **no** debita (carrera sin hold, D4).
- **INV-C10 (token de transacción requerido)**: capturar sin `X-Transaction-Token` (vacío/ausente) ⇒
  rechazo, no captura (FR-014).
- **INV-C11 (sin PII en auditoría)**: ningún registro de auditoría contiene número de cuenta, glosa,
  monto ni `sub` en claro; `sub` va hasheado (XI).
- **INV-C12 (durabilidad)**: tras reiniciar el proceso, las filas persisten; la siembra no se repite si
  hay datos (FR-021/FR-022).

## 5. Configuración (env del core)

| Variable | Default | Uso |
|----------|---------|-----|
| `MANUBANK_CORE_DB_PATH` | `/data/core_cuentas.db` | Ruta del archivo SQLite (volumen durable). |
| `MANUBANK_CORE_SEED` | `true` | Sembrar datos demo si la BD está vacía. |
| `MANUBANK_CORE_RESERVA_TTL_SEGUNDOS` | `600` | TTL de la reserva (D3), coherente con el intent TTL del MCP. |
| `MANUBANK_CORE_HOST` / `MANUBANK_CORE_PORT` | `0.0.0.0` / `9004` | Bind del servicio. |
| `MANUBANK_APP_TOKEN_AUDIENCE` | — (`manubank-core` en real) | Gate OBO: exige `aud`+scope (D5). |
| `MANUBANK_OIDC_ISSUER` / `MANUBANK_AUTH_FAKE` | — | Verificación de identidad (reusa `cargar_config`). |

## 6. Datos semilla (espejo del fake)

Equivalentes a `_datos_demo()` / `_movimientos_demo()` de `CoreCuentasFake`:
- `cli-001`: cuenta ahorros `0011-2233-4455-1234` (PEN) + corriente `0011-2233-4455-9876` (USD/PEN según
  fake) con movimientos en 2026-10/11/12 (incluye el par de cargos duplicados por `id_tx`).
- `cli-002`: **sin** cuentas (escenario `sin_cuentas`).
- `cli-003`: cuenta ajena `0022-2233-4455-5555` (PEN) para pertenencia cruzada.

La siembra reproduce estos clientes para que el quickstart y el demo funcionen al primer arranque.
