# Data Model — `[011]` Trazabilidad y LLM Gateway

Esta feature no introduce entidades persistentes de negocio. Su "modelo de datos" es el **contrato de
telemetría**: qué spans existen, qué atributos llevan (y cuáles **nunca**), y qué cabeceras de
correlación viajan entre componentes. Es la fuente canónica de restricciones de campos para las pruebas.

## Entidad: Traza del turno

Conjunto de spans de un único turno de conversación.

| Campo | Tipo | Regla |
|-------|------|-------|
| `trace_id` | opaco (W3C) | Nuevo por turno. Lo origina el span raíz "turno" del agente (no exportado) y viaja en `traceparent`. |
| spans | lista | Todos comparten `trace_id`. Incluye, en este incremento, los spans que emite el **gateway** (modelo + herramientas). |
| correlación | atributo | `conversation.id` presente en los spans del gateway (ver abajo). |

Reglas:
- **Una traza por turno** (FR-008): un turno ⇒ un `trace_id`. Turnos distintos de la misma
  conversación ⇒ trazas distintas, correlacionadas por `conversation.id` (FR-009).
- El span raíz del agente **no se exporta** (FR-007a); puede no aparecer en Jaeger, pero su `trace_id`
  agrupa los spans del gateway.

## Entidad: Span de llamada al modelo (emite el gateway)

| Atributo | ¿Permitido? | Notas |
|----------|-------------|-------|
| `gen_ai.operation.name` | ✅ | p.ej. `chat`. |
| `gen_ai.provider.name` | ✅ | `anthropic`. |
| `gen_ai.request.model` / `gen_ai.response.model` | ✅ | nombre del modelo (no sensible). |
| `gen_ai.usage.input_tokens` / `gen_ai.usage.output_tokens` | ✅ | tokens consumidos (FR-018). |
| duración / estado | ✅ | tiempos y éxito/error del span. |
| `conversation.id` | ✅ | del header `x-conversation-id` (no sensible, FR-009/FR-019). |
| **contenido** de prompt/respuesta (texto de mensajes) | ❌ | **Nunca** (FR-018). Verificar que la versión no lo capture por defecto. |
| `x-api-key` / `Authorization` / tokens | ❌ | **Nunca** (FR-017). `remove:` de defaults si aplica. |

## Entidad: Span de llamada a herramienta (emite el gateway)

| Atributo | ¿Permitido? | Notas |
|----------|-------------|-------|
| nombre de la herramienta | ✅ | p.ej. `consultar_cuentas` (o el nombre prefijado por el gateway). |
| duración / estado | ✅ | **error** cuando el `call_tool` falla (ver D-ERR: `isError` ante fallo de origen → FR-011/SC-007). |
| `conversation.id` | ✅ | correlación (FR-009). |
| **resultado** de la herramienta (cuentas, movimientos, glosa, importes, `id_ref`) | ❌ | **Nunca** se captura el contenido (FR-017/FR-018). |
| número de producto / `id_ref` / `sub` / glosa | ❌ | **Nunca** (FR-017). |

## Entidad: Contexto de traza propagado (cabeceras)

Cabeceras que el **agente** envía en **ambos** egress (ruta LLM y rutas MCP), y que el gateway consume.

| Cabecera | Origen | Sensibilidad | Uso |
|----------|--------|--------------|-----|
| `traceparent` (W3C) | inyectada por `opentelemetry-instrumentation-httpx` bajo el span del turno | no sensible | continuación de traza (FR-007/FR-008). |
| `x-conversation-id` | `ContextoDeSeguridad.conversacion_id` (claim `conversacionId`) | **no sensible** | → atributo `conversation.id` del span por CEL (FR-009/Q2). |
| `Authorization: Bearer <app_token>` (MCP) / `x-api-key: <app_token>` (LLM) | token de aplicación del borde | **secreto** | auth de borde; **no** debe aparecer en trazas (FR-017). |

Reglas:
- `x-conversation-id` usa el **`conversacionId`**, nunca el `sub` (FR-019; coherente con `auditoria.py`
  que hashea el `sub`).
- El `jwt_usuario` sigue viajando como **argumento de tool** hacia el MCP (sin cambios); **no** se
  añade a cabeceras de traza ni a atributos de span.

## Transiciones / estados de span relevantes

| Situación | Estado del span de herramienta | Respuesta al cliente |
|-----------|-------------------------------|----------------------|
| Consulta exitosa | ok | `ok` / `sin_*` (negocio) |
| Estado de negocio (`sin_cuentas`, `no_pertenece`, `periodo_invalido`, `token_invalido`, …) | ok (no es fallo de sistema) | el estado correspondiente |
| **Fallo de origen** (vault/core caído) | **error** (D-ERR, `isError`) | `error_origen` (sin cambios) |
| Gateway no puede exportar a Jaeger | — (no afecta al turno) | igual que con Jaeger activo (FR-015) |

## Invariantes (verificables)

- **INV-DATA-1**: ningún atributo de span contiene número de cuenta/tarjeta, `id_ref`, `sub`, glosa,
  token ni cabecera de autenticación (FR-017).
- **INV-DATA-2**: ningún span contiene el **contenido** de mensajes del modelo ni de resultados de
  herramienta; solo metadatos (FR-018).
- **INV-DATA-3**: la correlación por conversación usa `conversation.id` = `conversacionId`, nunca el
  `sub` (FR-019).
- **INV-DATA-4**: un turno ⇒ un `trace_id`; los spans del gateway de ese turno comparten ese `trace_id`
  (FR-008).
- **INV-DATA-5**: el span de herramienta queda en **error** cuando y solo cuando el origen falla
  (`error_origen`), no ante estados de negocio (FR-011).
