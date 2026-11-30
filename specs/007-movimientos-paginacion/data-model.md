# Data Model — Paginación y confirmación de periodo (`007`)

Fuente canónica de restricciones de campos para esta feature. Solo se documenta **lo nuevo o
modificado** respecto a `004`/`005`; los campos del movimiento (fecha, hora, glosa, moneda, importe,
saldo) no cambian y viven en `004`/`005` + `src/mcp_*/models.py`.

## Constante y helper (nuevo) — `src/shared/paginacion.py`

- **`TAMANO_PAGINA`**: `int`, valor **10**. Tamaño de la primera página / de cada continuación.
  Determinista; no configurable en esta iteración (ver Assumptions de la spec).
- **`paginar(items, desde, tamano)`** → `(pagina, total, hay_mas)`:
  - `items`: lista ya **ordenada por recencia** (el llamador garantiza el orden; ver `RespuestaConsulta`).
  - `desde`: `int`. Si `desde < 0` ⇒ se trata como `0` (clamp, D5).
  - `total = len(items)` (`int ≥ 0`).
  - `pagina = items[desde : desde + tamano]` (puede ser vacía si `desde ≥ total`).
  - `hay_mas = desde + len(pagina) < total` (`bool`).
  - Pura y determinista: mismas entradas ⇒ mismas salidas (INV-MPG1/INV-PG2).

## `RespuestaConsulta` (modificado) — handlers de cuentas y tarjetas

Dataclass interna del handler (`src/mcp_cuentas/handlers/consultar_movimientos.py` y espejo de
tarjetas). Se **añaden** campos; los existentes (`resultado`, `periodo`, `movimientos`) se conservan.

| Campo | Tipo | Regla |
|------|------|------|
| `resultado` | `auditoria.Resultado` | Sin cambios. `ok` si `total > 0`; `sin_movimientos` si `total == 0`. **No** se añade estado nuevo. |
| `periodo` | `Periodo \| None` | Sin cambios (anio/mes resueltos). |
| `movimientos` | `list[ResumenMovimiento*]` | Ahora es **la página** (`≤ TAMANO_PAGINA`), ya ordenada por recencia desc. |
| `total` | `int` (≥0) | **NUEVO**. Nº total de movimientos del periodo (antes de paginar). |
| `desde` | `int` (≥0) | **NUEVO**. Desplazamiento aplicado (tras clamp). |
| `hay_mas` | `bool` | **NUEVO**. `True` si quedan movimientos por mostrar tras esta página. |
| `periodo_asumido` | `bool` | **NUEVO**. `True` sii la llamada no indicó `anio` ni `mes` (mes actual asumido, D6). |

Orden de construcción en el handler (amplía el orden fijo de `005`, pasos 4–7):
1–3. (sin cambios) validar JWT → resolver/validar periodo → [005] validar pertenencia si hay `numero`.
4. consultar el core (con el JWT; acotado si hay `numero`).
5. **ordenar** los movimientos por `fecha_hora` desc (estable); `total = len`; `pagina, _, hay_mas =
   paginar(ordenados, desde, TAMANO_PAGINA)`; construir `ResumenMovimiento*[]` **solo de la página**
   (SEC-004: en claro). `periodo_asumido = (anio is None and mes is None)`.
6. **auditar** sin PII: `num_items = total`, `periodo = YYYY-MM` (D8).
7. devolver `RespuestaConsulta` con los campos nuevos.

## Dict de salida del MCP (modificado) — `src/mcp_*/server.py`

El `*_tool` del MCP serializa `RespuestaConsulta` al dict de cable. Se **añaden** claves no sensibles;
`resultado`, `periodo`, `movimientos` se conservan:

```jsonc
{
  "resultado": "ok",                 // o sin_movimientos | periodo_invalido | no_pertenece | no_autenticado | error_origen
  "periodo": {"anio": 2026, "mes": 11},
  "movimientos": [ /* página, ≤10, en claro (SEC-004) */ ],
  "total": 25,                        // NUEVO
  "hay_mas": true,                    // NUEVO
  "periodo_asumido": true             // NUEVO
}
```

(`desde` es interno al handler; no es necesario exponerlo en el dict salvo para depuración.)

## `datos` que ve el LLM (modificado) — vía `src/shared/resultado.py`

`a_resultado("movimientos", dict_mcp)` ya copia **todas** las claves de carga (salvo `resultado`) a
`datos`, así que los campos nuevos fluyen sin cambios de código en `resultado.py`. El LLM recibe:

- `datos.movimientos`: la página (**≤ 10**), con los campos de `004` (en claro, SEC-004).
- `datos.total`, `datos.hay_mas`: no sensibles; base para "ofrecer el resto" (FR-001/FR-002).
- `datos.periodo` (`{anio, mes}`) y `datos.periodo_asumido`: base para confirmar el periodo (FR-007/FR-008).

## Entrada de las tools (modificado) — `src/agent/tools/consultar_movimientos_*.py`

Se **añade** un parámetro al schema (`EntradaConsultarMovimientos*`) y al `Protocol`/`_run`:

| Parámetro | Tipo | Defecto | Regla |
|-----------|------|---------|------|
| `desde` | `int` | `0` | Nº de movimientos ya mostrados del mismo periodo; para ver el resto, el agente lo fija (p. ej. `10`). **No** es identidad (Principio IV). No negativo (el MCP hace clamp). |

Los parámetros existentes (`anio`, `mes`, `tipo`, `numero`) no cambian.

## Auditoría — sin cambios de esquema

`src/shared/auditoria.py` no cambia: `num_items` (ahora = `total` del periodo), `periodo` (YYYY-MM) y
`Resultado` ya cubren esta feature (no hay estado nuevo). La continuación (`desde>0`) emite su propio
registro (D8). Nunca se registra `desde`, número ni glosa (Principio XI).
