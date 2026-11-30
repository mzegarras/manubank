# Data Model: Consulta de Movimientos (cuentas y tarjetas)

**Feature**: 004-consulta-movimientos | **Date**: 2026-11-29

Modela solo lo que esta feature necesita. Marca qué campos son **sensibles** (viven dentro del MCP)
y cuáles son **expuestos** (pueden llegar al contexto del LLM). Regla transversal: ningún campo
sensible en claro debería cruzar del MCP hacia el agente (hoy **suspendida** por SEC-004 para la
referencia del producto y la glosa).

## Entidad: ContextoDeSeguridad (reutilizada de `shared/seguridad`)

Identidad firmada de la conversación (terna `sub` / `azp` / `conversacionId`). Idéntica a 001/003;
se valida antes de cualquier consulta (FR-008). Ver `specs/001-consulta-cuentas/data-model.md`.

## Entidad: Periodo (valor de consulta)

Mes calendario sobre el que se piden movimientos.

| Campo | Tipo | Sensible | Notas |
|-------|------|----------|-------|
| anio | int | no | Año (p. ej. 2026) |
| mes | int | no | 1–12 |

- Si el cliente no indica periodo, el handler resuelve el **mes actual** desde el reloj inyectado
  (`ahora`). Validación: `1 ≤ mes ≤ 12` y periodo **no futuro** respecto a `ahora`; en otro caso
  ⇒ `periodo_invalido`.
- El LLM traduce "este mes" / "octubre" / "el mes pasado" a `anio`/`mes`; la tool **no** parsea texto.

## Entidad: Movimiento (vista interna del MCP)

Representación que el MCP recibe del core. **No sale del MCP tal cual.** Se define por módulo:
`MovimientoCuenta` en `src/mcp_cuentas/models.py` (referencia `numero_cuenta`) y `MovimientoTarjeta`
en `src/mcp_tarjetas/models.py` (referencia `numero_tarjeta`). Misma forma salvo el nombre de la
referencia del producto.

| Campo | Tipo | Sensible | Notas |
|-------|------|----------|-------|
| numero_cuenta / numero_tarjeta | string | sí | Referencia del producto. Nunca debería exponerse al LLM |
| fecha_hora | datetime | glosa aparte, este no | Momento del movimiento (se expone separado en fecha + hora) |
| glosa | string | **sí (sensible — SEC-004)** | Texto libre del origen: comercio/concepto. PII + posible vector de inyección (TM9) |
| moneda | string | no | ISO 4217, p. ej. `PEN`, `USD` |
| importe | Decimal | no (monto; sensible por asociación) | Con signo: negativo = cargo/débito, positivo = abono/crédito |
| saldo | Decimal | no (monto; sensible por asociación) | Saldo resultante tras el movimiento |

## Entidad: ResumenMovimiento (vista expuesta → agente/LLM)

Lo único que la tool devuelve. Derivada de `Movimiento*` por el MCP: `ResumenMovimientoCuenta`
y `ResumenMovimientoTarjeta`.

> ⚠️ **Iteración actual (gap SEC-004)**: por decisión del usuario, esta vista viaja **en claro**,
> incluidas la **referencia del producto** (número de cuenta/tarjeta) y la **glosa**. No hay token
> opaco ni enmascarado. Incumple el Principio II / FR-009 (brecha SEC-004).

| Campo | Tipo | Sensible | Origen |
|-------|------|----------|--------|
| numero_cuenta / numero_tarjeta | string | **sí (expuesto — SEC-004)** | Copia directa del core, EN CLARO |
| fecha | string (YYYY-MM-DD) | no | Derivado de `fecha_hora` |
| hora | string (HH:MM) | no | Derivado de `fecha_hora` |
| glosa | string | **sí (expuesto — SEC-004)** | Copia directa del core, EN CLARO |
| moneda | string | no | Copia directa |
| importe | Decimal | no | Copia directa (signo = cargo/abono) |
| saldo | Decimal | no | Copia directa (saldo resultante) |

**Invariante de seguridad (OBJETIVO tras remediar, NO vigente ahora)**: `ResumenMovimiento` no
debería contener la referencia del producto completa, ni `sub`, ni la glosa en claro sin sanear;
se sustituirían por `referencia` (token opaco), `numero_enmascarado` (`****1234`) y glosa saneada.
Hoy esta invariante está **suspendida** por SEC-004; se restaura al integrar la tokenización.

## Entidad: RespuestaConsulta (envoltura de salida)

| Campo | Tipo | Notas |
|-------|------|-------|
| resultado | enum | `ok` \| `sin_movimientos` \| `no_autenticado` \| `error_origen` \| `periodo_invalido` |
| periodo | {anio, mes} \| None | Periodo efectivamente consultado (no sensible); `None` si `periodo_invalido`/`no_autenticado` |
| movimientos | ResumenMovimiento[] | Lista del mes; vacía salvo en `ok` |

## Entidad: RegistroAuditoria (auditoría neutra de capacidad — `shared/auditoria.py`)

Traza de cada consulta. Sin PII en claro (FR-014). Generalizada (003 D3) y ampliada (004 D6).

| Campo | Tipo | Notas |
|-------|------|-------|
| sub_ref | string | Referencia NO reversible del `sub` (hash), nunca el `sub` en claro |
| conversacion_id | string | No sensible |
| timestamp | datetime | Momento de la consulta (inyectado, ISO-8601) |
| operacion | string | `consultar_movimientos_cuenta` \| `consultar_movimientos_tarjeta` (o las de 001/003) |
| resultado | enum | `ok` \| `sin_cuentas` \| `sin_tarjetas` \| `sin_movimientos` \| `no_autenticado` \| `error_origen` \| `periodo_invalido` |
| num_items | int | Conteo de movimientos devueltos, no los datos |
| periodo | string \| None | **[NUEVO 004]** `YYYY-MM` del periodo consultado; `None` en 001/003 y cuando no aplica |

> Cambios en `shared/auditoria.py` (retro-compatibles): el `Literal Resultado` suma
> `sin_movimientos` y `periodo_invalido`; se añade el campo **opcional** `periodo` (default `None`)
> a `RegistroAuditoria` y a `registrar(...)`. Los sitios de llamada de 001/003 no cambian.

## Transiciones de estado de la consulta

```text
Petición del cliente (con o sin periodo)
  → [contexto válido?] --no--> resultado = no_autenticado (pide login, cortés)
        │ sí
  → resolver periodo (por defecto mes actual desde `ahora`)
  → [periodo válido y no futuro?] --no--> resultado = periodo_invalido (acota/aclara, cortés)
        │ sí
  → MCP consulta core con JWT (solo productos del sub, filtro opcional `tipo`)
        → [fallo origen] ------------------> resultado = error_origen (reintentar, cortés)
        → [sin movimientos en el periodo] --> resultado = sin_movimientos (mensaje cortés)
        → [movimientos encontrados] -------> ResumenMovimiento[] EN CLARO (SEC-004) → ok
  → siempre que haya contexto: escribir RegistroAuditoria (sin PII; operacion, num_items, periodo)
```

## Reglas de validación

- `tipo` (filtro opcional): cuentas ∈ {`ahorros`, `corriente`}; tarjetas ∈ {`credito`, `debito`}.
  Cualquier otro filtro (número, nombre, id) **no existe** como parámetro (TM2, Principio III).
- `anio`/`mes`: ambos presentes o ambos ausentes; `1 ≤ mes ≤ 12`; periodo no futuro respecto a
  `ahora`. Incumplir ⇒ `periodo_invalido` sin consultar el core.
- `importe`: Decimal con signo (negativo = cargo/débito, positivo = abono/crédito). El agente lo
  redacta en lenguaje natural (FR-016); la tool no transforma el signo.
- `fecha`/`hora`: derivados de `fecha_hora`; formato estable (`YYYY-MM-DD`, `HH:MM`).
- Distinguir "el cliente no tiene ese producto" de "no hubo actividad en el periodo" queda **fuera
  de alcance**: ambos casos se reportan como `sin_movimientos` (las tools de 001/003 ya permiten
  descubrir los productos).
