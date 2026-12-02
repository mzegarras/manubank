# Data Model — Presentar y consultar reclamos (`013-gestion-reclamos`)

Fase 1. Entidades, enums, el token de confirmación y el **orden fijo** de los tres handlers.
`data-model.md` es la fuente canónica de restricciones de campos; los `INV-*` verificables viven en
`contracts/`.

## Enums

### `Motivo` (conjunto cerrado — Principio VII)

`cargo_no_reconocido` | `cargo_duplicado` | `monto_incorrecto` | `otro`

- Entrada de `preparar_reclamo`; un valor fuera del conjunto es inválido (la tool lo restringe por
  schema). Ampliar el conjunto es aditivo.

### `EstadoReclamo` (normalizado determinista en la tool — Principio VII)

`recibido` | `en revisión` | `resuelto` | `rechazado` | `no disponible`

- Proviene del origen; un estado ausente/desconocido ⇒ `no disponible` (nunca se deduce).

### `ResultadoReclamo` (interno del MCP; se transforma a `estado` del contrato)

`reclamo_creado` | `sin_reclamos` | `no_pertenece` | `no_autenticado` | `error_origen`

- `reclamo_creado` y `sin_reclamos` son **aditivos** en `shared/auditoria.Resultado`.
- `no_pertenece`/`no_autenticado`/`error_origen` se reutilizan.

## Entidades internas (uso del MCP, no se exponen al agente)

### `Movimiento` (ajuste de `004`)

| Campo | Tipo | Nota |
|-------|------|------|
| `id_tx` | `str \| None` | **NUEVO**. Número de transacción propio del origen (no sensible). Identificador **estable y único**: distingue dos movimientos por lo demás idénticos (p. ej. un **cargo duplicado**). |
| `id_movimiento` | `str` (derivado) | No sensible. Es `id_tx` si existe; si no, un **hash de contenido** (fallback, solo válido cuando no hay duplicados). Es lo que se expone y sirve de selector. |
| `numero_producto` | `str` | Número de cuenta/tarjeta. **Sensible**; uso interno, nunca sale en reclamos. |
| `fecha`, `hora`, `glosa`, `moneda`, `importe`, `saldo` | — | Campos previos de `004` (sin cambios). |

- `consultar_movimientos_*` **expone** `id_movimiento` (en claro, no sensible); no expone nada nuevo
  sensible (SEC-004 intacta). Dos cargos duplicados (mismo comercio/importe/producto, minutos de
  diferencia) se distinguen por su `id_tx`, de modo que el cliente puede reclamar **uno** en concreto.

### `Reclamo` (vista interna del core)

| Campo | Tipo | Restricción |
|-------|------|-------------|
| `folio` | `str` | Identificador de negocio del reclamo; único por `sub`. No PII. |
| `id_movimiento` | `str` | Movimiento reclamado (no sensible). |
| `motivo` | `Motivo` | Del conjunto cerrado. |
| `descripcion` | `str` | Texto libre del cliente. **Dato no confiable** (VI). |
| `estado` | `str` (origen) | Se normaliza a `EstadoReclamo` en la tool. |
| `fecha` | `str` (`YYYY-MM-DD`) | Fecha de presentación. |
| `sub` | — | Propietario (del JWT); nunca se expone ni se audita en claro. |

### `Borrador` (resultado de `preparar_reclamo`, en el almacén de tokens)

| Campo | Tipo | Nota |
|-------|------|------|
| `id_movimiento`, `motivo`, `descripcion` | — | El contenido a confirmar. |
| `terna` | `(sub, azp, conversacion_id)` | Partición; el token solo es válido en su terna. |
| `creado_en` | `datetime` | Del reloj inyectado; base del TTL. |
| `estado_token` | `pendiente` \| `consumido` | Un solo uso. |
| `folio` | `str \| None` | Se fija al consumir (idempotencia token→folio). |

## Entidades expuestas al agente (vía el MCP; forma `{estado, mensaje, datos}` en la tool)

### Salida de `preparar_reclamo` (dict interno del MCP → `datos` de la tool)

```text
{ "resultado": "ok" | "no_pertenece" | "no_autenticado" | "error_origen",
  "detalle": { "id_movimiento": str, "motivo": str, "descripcion": str } | None,
  "token_confirmacion": str | None }      # presente solo si resultado == "ok"
```

- `token_confirmacion` es opaco; el agente lo transporta a `presentar_reclamo`, no lo interpreta.

### Salida de `presentar_reclamo`

```text
{ "resultado": "reclamo_creado" | "no_autenticado" | "error_origen" | "token_invalido",
  "comprobante": { "folio": str, "estado": EstadoReclamo, "id_movimiento": str } | None }
```

- `token_invalido` (falta/ inválido/ expirado/ ajeno) se mapea en la tool al `estado` de contrato
  adecuado (ver contracts: se expresa como fallo de confirmación; **no** crea). El replay de un token
  consumido devuelve `reclamo_creado` con el **mismo** `comprobante` (idempotencia).

### `ResumenReclamo` (salida de `consultar_reclamos`)

| Campo | Tipo | Nota |
|-------|------|------|
| `folio` | `str` | Mostrable. |
| `motivo` | `str` | Del conjunto cerrado. |
| `fecha` | `str` | `YYYY-MM-DD`. |
| `id_movimiento` | `str` | En claro (no sensible). |
| `estado` | `EstadoReclamo` | Normalizado (VII). |
| `descripcion` | `str` | **Dato no confiable** (VI); mostrable, nunca instrucción. |

- Sin reclamos ⇒ `resultado = "sin_reclamos"` (no lista vacía). Folio ajeno/inexistente ⇒
  `no_pertenece` (indistinguible). **Nunca** se expone el número de producto.

## Orden fijo de los handlers

**`preparar_reclamo`**:
1. `validar_jwt` → terna; si falla ⇒ `no_autenticado`.
2. `core.buscar_movimiento(jwt, id_movimiento)`; `None` ⇒ `no_pertenece` (indistinguible),
   sin emitir token.
3. Generar **token** (CSPRNG) ligado a la terna, guardar `Borrador` (`pendiente`) con TTL.
4. Auditar (`operacion="preparar_reclamo"`, `resultado`, `num_items=0`).
5. Devolver detalle + token.

**`presentar_reclamo`**:
1. `validar_jwt` → terna; si falla ⇒ `no_autenticado`.
2. Buscar el token en la terna. Ausente/ inválido/ expirado/ ajeno ⇒ **rechazo** (`token_invalido`),
   sin tocar el core.
3. Si `pendiente` ⇒ `core.crear_reclamo(...)` → `folio`+estado; marcar token `consumido`+`folio`.
   Si `consumido` ⇒ devolver el `folio` ya registrado (**replay idempotente**).
4. Auditar (`operacion="presentar_reclamo"`, `resultado="reclamo_creado"`, `num_items=1`,
   `referencia=folio`).
5. Devolver comprobante.

**`consultar_reclamos`**:
1. `validar_jwt` → terna; si falla ⇒ `no_autenticado`.
2. `core.reclamos_del_usuario(jwt, folio?)`. Con `folio` ajeno/inexistente ⇒ `no_pertenece`.
3. Vacío (sin folio) ⇒ `sin_reclamos`. En otro caso construir `ResumenReclamo[]` (normalizando estado).
4. Auditar (`operacion="consultar_reclamos"`, `resultado`, `num_items=len`).
5. Devolver lista.

## Token de confirmación — propiedades (ver contracts INV-MR)

- Opaco, prefijo `cnf_`, aleatorio **CSPRNG** (no adivinable).
- **Un solo uso**: `pendiente → consumido`; el segundo uso **no** crea (replay del folio).
- **TTL corto** (configurable; menor que la vida de conversación); expirado ⇒ inválido.
- **Ligado a la terna**: un token de otra `(sub, azp, conversacion_id)` no es válido.
- **No PII** y **no auditado**.

## Auditoría (ampliación aditiva de `shared/auditoria.py`)

- `Resultado` += `reclamo_creado`, `sin_reclamos`.
- `RegistroAuditoria`/`registrar(...)` += `referencia: str | None = None` (folio, **no PII**).
- Campos permitidos: `sub_ref` (hash), `conversacion_id`, `timestamp`, `operacion`, `resultado`,
  `num_items`, `referencia`. **Prohibidos**: `sub` en claro, número de producto, descripción,
  id de movimiento no es necesario (se omite por minimización).
