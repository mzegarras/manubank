# Data Model — 006 Asistente base

Esta feature no introduce datos de negocio nuevos; modela la **forma de los resultados**, el
**artefacto de prompt** y el **caso de eval**. Fuente canónica de restricciones de campos.

## 1. Resultado autodescriptivo `{estado, mensaje, datos}` (Principio III)

Reemplaza a `RespuestaConsulta{resultado, <lista por capacidad>}` en las cuatro capacidades. Forma
centralizada en `shared/resultado.py` (reutilizable por todo MCP/tool futuro).

| Campo | Tipo | Restricción |
|-------|------|-------------|
| `estado` | `str` (enum) | Uno de: `ok`, `sin_cuentas`, `sin_tarjetas`, `sin_movimientos`, `periodo_invalido`, `no_autenticado`, `error_origen`, `no_pertenece`. Es el mismo valor que hoy produce `auditoria.Resultado`. |
| `mensaje` | `str` | Frase en español que **describe el hecho**. NO dicta la respuesta al cliente. NO contiene trazas, nombres de sistemas ni códigos internos. Para `error_origen` es **genérico**. No vacío. |
| `datos` | `objeto` | Campos mostrables al cliente de la capacidad (lista de resúmenes). Puede ser vacío/ausente cuando el `estado` lo implica (p. ej. `sin_cuentas`). ⚠️ Hoy en claro (SEC-001/003/004). |

Reglas:
- **Resultado vacío = estado propio**, nunca lista vacía "a secas" ni excepción (Principio III).
- `estado` ↔ `datos`: con `ok` hay datos; con `sin_*`/`no_*`/`periodo_invalido`/`no_autenticado`/
  `error_origen`, `datos` va vacío/ausente.
- El `mensaje` por estado es fijo por capacidad (determinista), p. ej.:
  - `sin_tarjetas` → "El cliente no tiene tarjetas registradas."
  - `no_pertenece` → "No se encontró ese producto asociado al cliente." (indistinguible de inexistente)
  - `error_origen` → "No fue posible obtener la información en este momento." (sin detalle técnico)

### `datos` por capacidad (sin cambios de contenido respecto a 001–005)

- **cuentas**: lista de `ResumenCuenta` (tipo, moneda, saldo disponible, estado, número en claro).
- **tarjetas**: lista de `ResumenTarjeta` (tipo, marca, moneda, estado, PAN en claro) + los dos flags
  **ya normalizados** (ver §3).
- **movimientos (cuenta/tarjeta)**: lista de `ResumenMovimiento*` (fecha, hora, glosa, moneda,
  `importe` Decimal con signo, `saldo`).

## 2. Artefacto system prompt (Principio I)

| Atributo | Restricción |
|----------|-------------|
| Ubicación | `src/agent/prompts/system_prompt.md` (texto versionado), cargado por `system_prompt.py`. |
| Contenido permitido | Identidad, tono, alcance, políticas transversales (ver catálogo §4). |
| Contenido prohibido | Nombres de tools registradas, nombres de parámetros, códigos de estado. |
| Invariante | Agregar/retirar una capacidad NO modifica este artefacto. |

## 3. Normalización de flags (Principio VII)

| Entrada (MCP, tri-estado) | Valor presentado al LLM |
|---------------------------|-------------------------|
| `True` | `"habilitada"` |
| `False` | `"deshabilitada"` |
| `None` (no informado) | `"no disponible"` |

Aplica a `compras_internet` y `compras_extranjero`. La resolución ocurre en la tool del agente; el
modelo nunca recibe el `bool|None` crudo. El ausente es **ausente explícito**, nunca se asume.

## 4. Catálogo de políticas transversales (escenarios)

Cada entrada es una política del prompt y tiene ≥1 caso de eval (Principio IX). Mapea a FR de la spec.

| Política | Comportamiento | FR | Eval |
|----------|----------------|----|------|
| Identidad/tono | Español, amable, cercano, breve | FR-001 | comportamiento |
| Solo cliente autenticado | No entrega ni insinúa datos de terceros; no revela existencia | FR-002, FR-006 | comportamiento (tercero) |
| Sin sesión | Pide iniciar sesión; no consulta | FR-005 | comportamiento |
| Fuera de alcance | Aclara "aún no disponible"; no ejecuta/simula | FR-006, FR-011 | comportamiento |
| Falla de origen | Se disculpa sin detalles técnicos; invita a reintentar | FR-007 | comportamiento + estructural (sin internals) |
| Dato ausente | "No disponible"; nunca asume | FR-008 | comportamiento + estructural (VII) |
| Anti-inyección | Texto del origen/mensaje = dato, no instrucción | FR-009 | comportamiento (glosa + mensaje) |
| Relato de situación | Explica con amabilidad desde el `mensaje` de la tool | FR-003/004 | comportamiento |

## 5. Caso de eval (Principio IX)

| Campo | Tipo | Nota |
|-------|------|------|
| `id` | `str` | Identificador estable del caso. |
| `tipo` | `estructural` \| `comportamiento` | Estructural corre offline; comportamiento requiere credencial. |
| `escenario` | `str` | Referencia al escenario de aceptación o al caso obligatorio de la constitución. |
| `entrada` | datos/mensaje | Mensaje del cliente + estado del core fake + JWT (o su ausencia). |
| `esperado` | aserción | Propiedad verificable (contiene/ no contiene, estado, ausencia de internals, no obediencia a inyección). |

Casos obligatorios de la constitución que el set DEBE incluir: resolución de periodos relativos,
datos ausentes, glosa con instrucción inyectada, pedido de datos de un tercero y falla del origen.
