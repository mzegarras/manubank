# Data Model — 023 El MCP de cuentas usa el core real

Esta feature **no introduce entidades de datos nuevas**. Las entidades de negocio (Cuenta, Movimiento,
reserva/captura de pago) son propiedad del core real de `021` y no cambian. El "modelo" aquí es la
**configuración del modo de datos** del MCP y los **invariantes** que la feature fija.

## 1. Campos de configuración afectados (`src/shared/config.py`)

| Campo | Env var | Antes (default) | Después (default) | Significado |
|-------|---------|-----------------|-------------------|-------------|
| `core_fake` | `MANUBANK_CORE_FAKE` | `true` | **`false`** | Modo de datos del MCP de cuentas. `false` ⇒ core real por HTTP; `true` ⇒ doble en memoria (**solo pruebas**, opt-in explícito). |
| `core_cuentas_url` | `MANUBANK_CORE_CUENTAS_URL` | `http://localhost:9000` | **`http://localhost:9004`** | Dirección del core real; puerto alineado al del microservicio (`021`). En contenedores se fija a `http://core-cuentas:9004`. |

Reglas:
- `core_fake=false` (default) ⇒ `_construir_core()` devuelve `CoreCuentasHttp(core_cuentas_url, …)`.
- `core_fake=true` (opt-in de prueba) ⇒ `_construir_core()` devuelve `CoreCuentasFake()`.
- No existe estado intermedio ni fallback: el modo es **binario** (real XOR fake).

## 2. Entidades de negocio (sin cambios — fuente: core real de 021)

- **Cuenta (resumen)** → `ResumenCuenta`: referencia opaca (`id_ref`) + valor enmascarado (`masked`) +
  saldo. La fuente pasa a ser siempre el core real; la forma expuesta al LLM no cambia.
- **Movimiento** → `ResumenMovimientoCuenta`: fecha, hora, glosa saneada, moneda, importe (Decimal con
  signo), saldo, `id_movimiento`. Sin cambios.
- **Reserva / captura de pago**: ciclo de vida y durabilidad en el core (`021`/`020`). Sin cambios.

## 3. Invariantes verificables (ver `contracts/core-modo-datos.md`)

- **INV-023-1** — `cargar_config()` sin variables de entorno ⇒ `core_fake is False` (core real por
  defecto). Prueba de unidad.
- **INV-023-2** — No existe ruta de ejecución del producto de cuentas que, con el default, instancie
  `CoreCuentasFake`. (El fake solo se instancia con `MANUBANK_CORE_FAKE=true` explícito o inyectado en
  pruebas.)
- **INV-023-3** — Ante fallo del core real, el handler devuelve `error_origen`; **nunca** datos de
  demostración (sin fallback a fake).
- **INV-023-4** — El contrato que ve el LLM no cambia: schemas de tools, descripciones y system prompt
  idénticos; el core no es target del gateway.
- **INV-023-5** — La suite de pruebas pasa **sin red** ni servicios externos (dobles inyectados).

## 4. Estados de resultado (sin cambios)

Los estados de las tools de cuentas/movimientos/pago no cambian. Relevante aquí: un fallo del core real se
expresa como **`error_origen`** (genérico), coherente con el Principio III. No se añaden estados nuevos.
