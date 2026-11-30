# Data Model — Servicio de tokenización genérico de PII `[008]`

Fuente canónica de restricciones de campos para esta feature. Los contratos (`contracts/*.md`)
definen invariantes verificables (`INV-T*` del vault, `INV-*` del agente/MCP) que las pruebas
comprueban. Español en todo el modelo.

## 1. Entidades del vault (servicio interno)

### 1.1 SolicitudEmitir (request de `POST /v1/tokens`)

| Campo | Tipo | Restricción |
|-------|------|-------------|
| `items` | lista[ItemEmitir] | 1..50; lote **atómico** (todo o nada, FR-007) |

**ItemEmitir**

| Campo | Tipo | Restricción |
|-------|------|-------------|
| `ref` | str | ≤32; único dentro del lote (si se repite ⇒ 400). Correlaciona pedido↔respuesta |
| `tipo` | str | tipo de recurso PII; determina prefijo de `id_ref` y scope requerido (D5). Ej.: `cuenta`, `tarjeta` |
| `valor` | str | 1..64; el valor sensible a tokenizar. **Nunca** se devuelve al agente |

Identidad/partición: NO viaja en el body (FR-016). Sale del **JWT de usuario** (header
`X-User-Token`) → terna `sub`+`azp`+`conversacionId` (`shared/seguridad/contexto.py`). El token de
aplicación (scope) viaja en `Authorization: Bearer`.

### 1.2 RespuestaEmitir (response 200)

| Campo | Tipo | Restricción |
|-------|------|-------------|
| `conversacion_expira_en` | int | segundos hasta expirar la conversación (TTL deslizante, tope absoluto) |
| `items` | lista[ItemEmitido] | mismo orden del pedido |

**ItemEmitido**

| Campo | Tipo | Restricción |
|-------|------|-------------|
| `ref` | str | el del pedido |
| `id_ref` | str | `^{prefijo}_[A-Za-z0-9_-]{22,}$`; opaco, aleatorio (≥128 bits), con prefijo de tipo (FR-002) |
| `mostrar` | str | enmascarado, revela ≤ últimos 4 (FR-003); **no** se persiste (FR-004) |

### 1.3 SolicitudResolver / RespuestaResolver

- **SolicitudResolver**: `tokens: lista[str]` (1..50, los `id_ref` a resolver).
- **RespuestaResolver**: `conversacion_expira_en: int`, `items: lista[{token, valor}]`.
  - `valor` es el valor original, **uso interno del MCP**; NUNCA se devuelve al agente (FR-010).
  - Si cualquier token es inválido/expirado/ajeno ⇒ error único `TOKEN_NO_VALIDO`
    (indistinguible, FR-009). (Resolución por lote: ver INV-T del contrato para la política de
    atomicidad ante un token inválido.)

### 1.4 RelaciónPersistida (lo único que guarda el vault)

| Clave Redis | Valor | TTL |
|-------------|-------|-----|
| `tok:{p}:{id_ref}` | `tipo\x1fvalor` | 900 s fijo desde emisión (FR-011) |
| `idem:{p}:{tipo}:{sha256(valor)}` | `id_ref` | igual que la referencia (idempotencia, FR-006) |
| `conv:{p}` | instante de creación (ISO) | TTL conversación: deslizante + tope absoluto (D2b) |
| `convset:{p}` | SET de `id_ref` | TTL conversación |

`p = sha256(sub|azp|conversacionId)` — partición hasheada; **sin PII en claves** (Principio XI).
No se guarda: `mostrar`, titular, ni atributos adicionales (FR-019).

### 1.5 Error (response 4xx/429)

| Campo | Tipo | Restricción |
|-------|------|-------------|
| `codigo` | enum | `SOLICITUD_INVALIDA` \| `NO_AUTENTICADO` \| `SCOPE_INSUFICIENTE` \| `TOKEN_NO_VALIDO` \| `LIMITE_EXCEDIDO` |
| `mensaje` | str | genérico; sin valores ni causa detallada (FR-022) |
| `traza` | str? | id de traza para soporte (no sensible) |

### 1.6 Mapa de scopes por tipo (referencia de autorización, D5)

| Scope | Permite |
|-------|---------|
| `tokens:cuenta:emitir` / `:resolver` | tipo `cuenta` |
| `tokens:tarjeta:emitir` / `:resolver` | tipo `tarjeta` |
| `tokens:cliente:emitir` / `:resolver` | tipo `cliente` (futuro) |
| `conversaciones:revocar` | `DELETE /v1/conversations/{id}` |

## 2. Cambios en modelos de los MCP (integración)

### 2.1 `ResumenCuenta` (src/mcp_cuentas/models.py) — MODIFICADO

Antes (SEC-001): `numero_cuenta: str` en claro. Ahora:

| Campo | Tipo | Nota |
|-------|------|------|
| ~~`numero_cuenta`~~ | — | **ELIMINADO** de la vista expuesta |
| `id_ref` | str | referencia opaca del número de cuenta (del vault) |
| `mostrar` | str | número enmascarado (del vault), p. ej. `"*** 1234"` |
| `tipo` | TipoCuenta | sin cambios |
| `moneda` | str | sin cambios |
| `saldo_disponible` | Decimal | sin cambios (monto, no se tokeniza) |
| `estado` | EstadoCuenta | sin cambios |

`desde_cuenta(...)` deja de ser una copia directa: la **construcción se traslada al handler**, que
primero tokeniza (obteniendo `id_ref`+`mostrar`) y luego crea el `ResumenCuenta`. (Alternativa de
implementación: `desde_cuenta(cuenta, *, id_ref, mostrar)`.)

### 2.2 `ResumenTarjeta` (src/mcp_tarjetas/models.py) — MODIFICADO

Igual que cuentas: se reemplaza `numero_tarjeta` (PAN en claro) por `id_ref` + `mostrar`. Los flags
`compras_internet`/`compras_extranjero` (tri-estado `bool|None`) **no cambian** (no son PII) y
siguen normalizándose en la tool (Principio VII).

### 2.3 Modelos internos `Cuenta` / `Tarjeta` — SIN CAMBIOS

Mantienen `numero_cuenta`/`numero_tarjeta` en claro: son la vista **interna** del core y nunca
salen del MCP. El número en claro solo existe entre el core y el paso de tokenización.

## 3. Orden fijo del handler (MODIFICADO) — cuentas y tarjetas

```
1. validar JWT (contexto de seguridad)            ← sin cambios
2. consultar core CON el JWT (pertenencia arriba) ← sin cambios
3. TOKENIZAR el número de cada producto           ← NUEVO (lote atómico al vault)
     - fallo del vault ⇒ error_origen (NUNCA fallback en claro, FR-026)
4. construir ResumenCuenta/ResumenTarjeta[]        con id_ref + mostrar
5. auditar (sin PII)                               ← sin cambios (num_items)
6. devolver
```

Estados (sin cambios, Principio III): `ok | sin_cuentas|sin_tarjetas | no_autenticado | error_origen`.
No se añaden estados nuevos (FR-027).

## 4. Forma expuesta al agente (tras `shared/resultado.py`)

`datos.cuentas[i]` / `datos.tarjetas[i]` pasan a incluir `id_ref` y `mostrar` en vez de
`numero_cuenta`/`numero_tarjeta`. `estado`/`mensaje` intactos. `a_resultado` no requiere cambios
estructurales (copia la carga tal cual; los flags de tarjeta se siguen normalizando).

## 5. Configuración nueva (src/shared/config.py)

| Variable | Default | Uso |
|----------|---------|-----|
| `MANUBANK_TOKENIZACION_URL` | `http://localhost:9002` | URL del vault (cliente Http del MCP) |
| `MANUBANK_TOKENIZACION_FAKE` | `true` | usar `TokenizacionFake` en memoria (entorno de prueba) |
| `MANUBANK_TOKENIZACION_APP_TOKEN` | `None` | token de aplicación del MCP ante el vault (scope) |
| `MANUBANK_REDIS_URL` | `redis://localhost:6379/0` | almacén del vault (servicio real) |
| `MANUBANK_TOKEN_TTL_SEGUNDOS` | `900` | vigencia fija por referencia (FR-011) |
| `MANUBANK_CONVERSACION_TTL_SEGUNDOS` | `3600` | TTL deslizante de conversación (D2b) |
| `MANUBANK_CONVERSACION_TTL_ABS_SEGUNDOS` | `28800` | tope absoluto de conversación (D2b) |

## 6. Reglas de validación (resumen)

- `items`/`tokens`: 1..50; `ref` único por lote; `valor` 1..64 no vacío ⇒ si no, `SOLICITUD_INVALIDA`.
- `id_ref`: patrón con prefijo de tipo + ≥22 chars base64url; generado con CSPRNG; único (`SET NX`).
- `mostrar`: solo últimos ≤4 dígitos del valor normalizado (sin espacios/guiones); resto ocultado.
- Resolución: requiere `conv:{p}` vivo **y** `tok:{p}:{id_ref}` presente; cualquier fallo ⇒
  `TOKEN_NO_VALIDO` indistinguible.
- Cierre de conversación: idempotente (204 siempre), no revela existencia.
- Partición: toda operación se restringe a `p`; nunca se compara la terna al resolver (aislamiento
  estructural).
