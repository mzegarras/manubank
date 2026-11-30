# Data Model: Selección de producto y validación de pertenencia en movimientos

**Feature**: 005-movimientos-pertenencia | **Date**: 2026-11-29

Modela solo los **deltas** respecto a `004` (consulta de movimientos). Las entidades base
(`ContextoDeSeguridad`, `Periodo`, `Movimiento*`, `ResumenMovimiento*`) no cambian de forma;
ver `specs/004-consulta-movimientos/data-model.md`. Esta feature añade un **selector de entrada**,
un **resultado nuevo** y una **vista de pertenencia** intermedia (interna del MCP).

## Entidad: SelectorDeProducto (nuevo parámetro de entrada)

Dato que el cliente aporta (vía el LLM) para acotar la consulta a un producto concreto.

| Campo | Tipo | Sensible | Notas |
|-------|------|----------|-------|
| numero | string \| None | **sí (en claro — SEC-004)** | Número de cuenta / tarjeta a consultar. **Opcional**. Es un **selector**, nunca identidad ni autorización |

- **Normalización** (D4): para comparar pertenencia se eliminan espacios y guiones de ambos lados
  (`normalizar_numero` en `src/shared/identificadores.py`). No hay coincidencias parciales.
- `None` ⇒ comportamiento de `004` (todos los productos propios del `sub`).
- El LLM traduce "mi cuenta 1234…" al valor `numero`; la identidad del cliente **no** viaja aquí:
  sigue en el JWT del contexto seguro.

## Entidad: ProductosDelUsuario (vista interna del MCP, para pertenencia)

Conjunto de productos del `sub`, resuelto **aguas arriba** con el JWT (`cuentas_del_usuario` /
`tarjetas_del_usuario`). **No sale del MCP**; solo se usa para decidir pertenencia.

| Campo | Tipo | Sensible | Notas |
|-------|------|----------|-------|
| numeros | set[string] | sí | Números (normalizados) de los productos del usuario autenticado |

- Regla de pertenencia: `normalizar_numero(numero) ∈ numeros` ⇒ pertenece; en otro caso ⇒
  `no_pertenece` (indistinguible entre ajeno e inexistente, D2).

## Entidad: RespuestaConsulta (envoltura de salida) — resultado ampliado

Igual que en `004`, con **un valor de `resultado` nuevo**:

| Campo | Tipo | Notas |
|-------|------|-------|
| resultado | enum | `ok` \| `sin_movimientos` \| **`no_pertenece`** \| `no_autenticado` \| `error_origen` \| `periodo_invalido` |
| periodo | {anio, mes} \| None | Periodo efectivamente consultado; `None` si `no_autenticado`. En `no_pertenece` el periodo ya está resuelto, puede incluirse |
| movimientos | ResumenMovimiento[] | Lista del mes; **vacía** salvo en `ok`. En `no_pertenece` es siempre vacía |

- **`no_pertenece`** (nuevo): el `numero` indicado no está entre los productos del usuario (ajeno o
  inexistente). No se devuelve ningún `ResumenMovimiento` ni atributo del recurso.
- **`sin_movimientos`** (existente): el producto **sí** es del usuario pero no tuvo actividad en el
  periodo. Es un estado **distinto** de `no_pertenece` (FR-004 vs FR-006).

## Entidad: RegistroAuditoria (auditoría neutra) — Resultado ampliado

`shared/auditoria.py`. Cambio **aditivo** y retro-compatible:

| Campo | Tipo | Notas |
|-------|------|-------|
| resultado | enum | Suma **`no_pertenece`** al `Literal` existente; el resto igual que `004` |
| num_items | int | `0` en `no_pertenece` |
| periodo | string \| None | `YYYY-MM` cuando ya se resolvió el periodo (incluye `no_pertenece`) |

- El registro de un intento denegado por pertenencia **nunca** incluye el `numero` ni dato alguno del
  recurso (FR-009): solo `operacion`, `resultado=no_pertenece`, `num_items=0`, `periodo` y la
  referencia hasheada del `sub`.

## Transiciones de estado de la consulta (con selector de producto)

```text
Petición del cliente (periodo opcional, numero opcional)
  → [contexto válido?] --no--> no_autenticado (pide login, cortés)
        │ sí
  → resolver periodo (por defecto mes actual desde `ahora`)
  → [periodo válido y no futuro?] --no--> periodo_invalido (sin tocar el core)
        │ sí
  → [se indicó numero?]
        │ no  → (comportamiento 004) MCP consulta movimientos de TODOS los productos del sub
        │ sí  → MCP resuelve los productos del sub con el JWT (pertenencia aguas arriba)
                  → [fallo origen] ----------------> error_origen
                  → [numero ∉ productos del sub] ---> no_pertenece (indistinguible; sin datos)
                  → [numero ∈ productos del sub] ---> MCP consulta movimientos SOLO de ese producto
  → [fallo origen en movimientos] -----------------> error_origen
  → [sin movimientos en el periodo] ---------------> sin_movimientos
  → [movimientos encontrados] ---------------------> ResumenMovimiento[] EN CLARO (SEC-004) → ok
  → siempre que haya contexto: escribir RegistroAuditoria (sin PII; operacion, resultado,
    num_items, periodo) — incluido el camino no_pertenece
```

## Reglas de validación

- `numero` (opcional): string; se compara **normalizado** (sin espacios ni guiones) contra los
  números de los productos del usuario. Sin coincidencias parciales. No presente ⇒ todos los
  productos propios (`004`).
- La pertenencia se decide **solo** por membresía en los productos del `sub` (resueltos con el JWT),
  **nunca** por el número recibido como dato de negocio (Principio III).
- `no_pertenece` ⇒ `movimientos = []`, `num_items = 0`; respuesta idéntica para "ajeno" e
  "inexistente".
- El resto de reglas de `004` (periodo, signo del importe, `fecha`/`hora`, solo lectura, auditoría
  sin PII) se mantienen sin cambios.
