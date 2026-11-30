# Research — LLM Gateway y trazabilidad de punta a punta con Jaeger `[011]`

Resuelve las incógnitas técnicas de la spec (diferidas a plan en `/speckit-clarify`). Cada decisión
indica alternativas descartadas. Las citas de configuración provienen de la documentación de
agentgateway (standalone) y de la inspección del repo.

## D1 — El modelo sale por el gateway (LLM Gateway)

**Decisión**: agentgateway actúa como **AI Gateway**: soporta un backend LLM de proveedor
`anthropic` además de los targets MCP, en el **mismo contenedor**. El agente deja de llamar a
Anthropic y apunta a la ruta LLM del gateway.

Configuración del backend LLM (verbatim de la doc, a adaptar a la versión fijada):

```yaml
llm:
  models:
    - name: "anthropic/*"
      provider: anthropic
      params:
        apiKey: "$ANTHROPIC_API_KEY"   # SOLO en el gateway (FR-002)
      transformation:
        model: llmRequest.model.stripPrefix("anthropic/")
```

Lado del agente (`src/agent/app.py:42`), cambio mínimo:

```python
llm = ChatAnthropic(
    model=f"anthropic/{config.modelo_claude}",   # el gateway quita el prefijo
    base_url=config.llm_gateway_url,              # p.ej. http://agentgateway:3000
    api_key=config.gateway_app_token,             # token de aplicación (NO la clave del proveedor)
    timeout=None, stop=None,
)
```

- El cliente POSTea a `/v1/messages` (API nativa de Anthropic); `langchain-anthropic` ya usa esa
  ruta, por lo que basta con `base_url` apuntando al gateway.
- **Credencial del borde (FR-002/FR-003)**: el agente presenta el **token de aplicación** (el mismo
  concepto que en MCP, 002 FR-011), no la clave del proveedor. `langchain-anthropic` lo envía como
  cabecera `x-api-key`; la política de borde del gateway para la ruta LLM se configura para exigir esa
  credencial y **el gateway inyecta** la `ANTHROPIC_API_KEY` real hacia Anthropic. El agente nunca
  tiene la clave del proveedor → un intento directo a Anthropic no prospera (SC-002).

**Alternativas descartadas**:
- *Proxy HTTP opaco (forward proxy) para `api.anthropic.com`*: no entiende el protocolo LLM, no puede
  emitir spans con `gen_ai.usage.*_tokens` ni el modelo → incumpliría FR-005/FR-018.
- *Dejar la clave en el agente y solo enrutar por el gateway*: incumple FR-002 (la clave debe vivir
  solo en el gateway).

## D2 — Trazas nativas del gateway hacia Jaeger (sin código propio)

**Decisión**: activar el **tracing OTLP nativo** de agentgateway por configuración. Exporta spans de
**HTTP, MCP y LLM** siguiendo las *semantic conventions* de gen-ai.

```yaml
# Ubicación según versión: en versiones recientes bajo `frontendPolicies.tracing`;
# en otras bajo `config.tracing`. Se fija la versión y se usa la forma que valide el esquema.
frontendPolicies:
  tracing:
    host: jaeger:4317        # receptor OTLP gRPC de Jaeger
    randomSampling: true     # muestreo completo (always-on) — FR-020 / Q3
    # Continúa la traza entrante del agente (traceparent) — FR-007
    attributes:
      conversation.id: 'request.headers["x-conversation-id"]'   # FR-009 / Q2 (tag no sensible)
    remove:                                                       # FR-017 (sin secretos/PII)
      - client.address
      - network.protocol.version
```

- **Spans del modelo**: atributos permitidos `gen_ai.operation.name`, `gen_ai.request.model`,
  `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`,
  `gen_ai.provider.name` (todos **no sensibles**: modelo y tokens, nunca contenido).
- **Spans de herramienta**: span MCP por `call_tool` con nombre de herramienta, duración y estado.
- **Continuación/propagación (FR-007/FR-008)**: el gateway respeta el `traceparent` entrante y
  propaga el contexto a los targets MCP; sus spans quedan bajo la misma traza del turno.
- **Correlación por conversación (FR-009/Q2)**: `conversation.id` se deriva por CEL de la cabecera
  `x-conversation-id` que envía el agente. **Nunca** se usa el `sub` (FR-019).

**Verificación de privacidad (FR-018)**: antes de dar por buena la versión fijada, confirmar que **no
captura el contenido** de prompts/respuestas ni de resultados de herramientas por defecto; si algún
flag lo habilitara, dejarlo **desactivado**. Prueba `test_trazas_sin_pii` fija la lista blanca de
atributos permitidos.

**Alternativas descartadas**:
- *Instrumentar el gateway con código propio*: contradice FR-006 ("por configuración, sin código").
- *Muestreo probabilístico*: haría intermitentes los criterios de aceptación (FR-020).

## D3 — Propagación del contexto en el agente (sin exportar spans)

**Decisión**: el agente usa OTel **solo para propagar** contexto, **sin exportador** y **sin
conexión a Jaeger** (FR-007a). Dos piezas:

1. `src/agent/observabilidad.py`: `TracerProvider` con muestreo always-on **sin `SpanProcessor` de
   export** (o con uno nulo) y propagador W3C `tracecontext`. No abre red → compatible con FR-015/FR-016
   y con tests offline.
2. `opentelemetry-instrumentation-httpx`: inyecta `traceparent` automáticamente en **toda** llamada
   httpx saliente mientras haya un span activo. Cubre tanto el cliente del **MCP**
   (`streamable_http_client`, `src/agent/clients/*`) como el del **modelo** (el SDK de Anthropic usa
   httpx por debajo de `ChatAnthropic`).

Por turno (`src/agent/main.py`, en `invoke`):

```python
with tracer.start_as_current_span("turno"):   # raíz no exportada → define el trace id del turno
    resultado = agente.invoke({"messages": historial})
```

- **Una traza por turno (FR-008)**: cada turno abre un span raíz nuevo → nuevo `trace_id`; el modelo y
  las herramientas de ese turno comparten ese `trace_id`. El span raíz **no se exporta** (el agente no
  está instrumentado hacia Jaeger), pero el `trace_id` sí viaja en `traceparent`, así que los spans del
  gateway aparecen agrupados en una sola traza.
- **`conversacionId` como cabecera estática**: es constante por conversación, así que se fija una vez
  como `default_headers={"x-conversation-id": contexto.conversacion_id}` en el cliente del modelo y en
  el `httpx.AsyncClient` de los clientes MCP (junto al `Authorization: Bearer <app_token>` ya
  existente, `mcp_cuentas_http.py:83`). Dato **no sensible** (FR-019).

**Alternativas descartadas**:
- *Exportar spans desde el agente a Jaeger*: contradice la decisión de `/speckit-clarify` (Q1) y
  obligaría a dar al agente ruta de red a Jaeger (impacto en aislamiento).
- *Construir `traceparent` a mano por turno*: más frágil y habría que inyectarlo por separado en el SDK
  de Anthropic y en MCP; la instrumentación httpx lo resuelve de forma uniforme.

## D4 — Jaeger en Docker Compose y topología de red (aislamiento)

**Decisión**: añadir **Jaeger all-in-one** (`jaegertracing/jaeger`) con receptor **OTLP** y **UI**, en
una **red nueva `manubank-observabilidad`** compartida **solo** por `agentgateway` y `jaeger`.

- `agentgateway` se une a `manubank-observabilidad` (además de borde e interna) para exportar OTLP a
  `jaeger:4317`.
- El `agent` **no** entra en `manubank-observabilidad` (ni necesita; solo propaga cabeceras). Así, al
  añadir Jaeger **no** aparece ninguna ruta agente→MCP/vault/almacén (FR-013); el aislamiento
  borde/interna/vault se mantiene intacto.
- UI de Jaeger publicada al host (`16686:16686`) **solo para pruebas** → **SEC-006**.
- Jaeger guarda trazas **en memoria** (all-in-one): suficiente para validación local, sin persistencia.

**Alternativas descartadas**:
- *Jaeger en `manubank-borde`*: el agente podría alcanzarlo; aunque no da ruta a MCP/vault, ensucia la
  propiedad "el agente no toca Jaeger" (FR-007a). La red dedicada es más limpia y explícita.
- *Collector OTel intermedio*: innecesario en local; el all-in-one ya recibe OTLP directo.

## D5 — Fijar la versión de agentgateway

**Decisión**: dejar de usar `cr.agentgateway.dev/agentgateway:latest` y **fijar una versión** (tag
concreto) en `docker-compose.yml`. El esquema de `config.yaml` (ubicación de `tracing`, forma de `llm`,
coexistencia con el bloque `mcp:` simplificado) depende de la versión; fijarla hace reproducible la
validación del quickstart y evita que un cambio de `latest` rompa el entorno.

Riesgo principal: la **coexistencia** en un solo archivo del bloque simplificado `mcp:` (hoy en el
repo), el nuevo bloque `llm:` y el bloque de `tracing`. Los `mcp:`, `llm:` y `routes/gateways` son
claves de nivel superior válidas; si la versión fijada **no** admite `mcp:` simplificado junto a `llm:`,
el fallback es migrar a la forma `gateways:`/`routes:`/`backends:` (equivalente, documentada). Se
valida con un spike antes de cerrar la tarea de config (tarea T-SPIKE en `tasks.md`).

**Alternativas descartadas**: seguir con `latest` (no reproducible; frágil ante cambios de esquema).

## D6 — Fidelidad del span de error ante fallo de origen (FR-011/SC-007)

**Problema**: hoy, si cae el servicio de tokenización, el **handler del MCP captura** la excepción y
devuelve `error_origen` como **resultado normal** (HTTP/JSON-RPC 200). El gateway vería una llamada a
herramienta **exitosa** a nivel de transporte → su span **no** quedaría marcado con error, incumpliendo
FR-011/SC-007 ("el span correspondiente marcado con estado de error").

**Decisión (D-ERR, cambio mínimo y aditivo en los MCP)**: cuando el origen (vault/core) falla, el MCP
**señala el error a nivel de protocolo MCP** (resultado de tool con `isError`), **además** de incluir
el payload `error_origen`. Así:

- El gateway observa un `call_tool` con error → **marca el span como error** (FR-011, SC-007).
- El agente, que ya traduce fallos a `error_origen` (`mcp_cuentas_http.py:42-46`), sigue devolviendo
  `error_origen` al cliente (comportamiento funcional **sin cambios**). El cliente MCP se ajusta para
  mapear un resultado `isError` al mismo `error_origen` (no romper el contrato `{estado,mensaje,datos}`).

Alcance acotado: solo el caso "origen caído" (`error_origen`). Estados de negocio normales
(`sin_cuentas`, `sin_movimientos`, `no_pertenece`, `periodo_invalido`, `token_invalido`) **no** son
errores de transporte y **no** se marcan como span de error (son resultados `ok` a nivel de
herramienta). Esto mantiene la semántica: "error de span" = fallo del sistema, no estado de negocio.

**Alternativas descartadas**:
- *No tocar los MCP y aceptar que el span no refleje el error*: incumple FR-011/SC-007 de forma literal.
- *Instrumentar los MCP con OTel ahora*: fuera de alcance de este incremento (solo el gateway emite
  spans); D-ERR logra la marca de error vía el span **del gateway** sin instrumentar el MCP.

## D7 — Comportamiento con Jaeger apagado y sin regresiones (FR-015/FR-016)

**Decisión**:
- **Gateway**: si el host de tracing no resuelve/responde, agentgateway **no** debe fallar las
  peticiones; el export de trazas es best-effort. Se valida en el quickstart (E7) apagando Jaeger.
- **Agente**: el setup de observabilidad es **solo-propagación sin exportador** → nunca depende de
  Jaeger; aun "activo" no abre red. Se **gatea** por `MANUBANK_TRACING_ENABLED` (por defecto desactivado
  en tests) para poder correr el agente exactamente como hoy.
- **Tests (FR-016)**: las pruebas usan dobles (`McpClientFake`), no levantan gateway ni Jaeger; la
  instrumentación httpx no se activa en esos caminos (no hay httpx real). La eval estructural de
  "trazas sin PII" valida la **config** (lista blanca de atributos), no requiere red.

## D8 — Nuevas variables de configuración (`src/shared/config.py`, `.env.example`)

| Variable | Significado | Por defecto |
|----------|-------------|-------------|
| `MANUBANK_LLM_GATEWAY_URL` | `base_url` de la ruta LLM del gateway para `ChatAnthropic` | — (en Docker: `http://agentgateway:3000`) |
| `MANUBANK_MODELO_CLAUDE` | modelo base (se antepone `anthropic/` al llamar) | `claude-opus-4-8` (ya existe) |
| `MANUBANK_TRACING_ENABLED` | activa el setup de propagación en el agente | `false` (tests/CLI); `true` en Docker |
| `ANTHROPIC_API_KEY` | **se mueve al gateway**; el agente deja de leerla para el modelo | — (solo en el servicio `agentgateway`) |
| `MANUBANK_GATEWAY_APP_TOKEN` | token de aplicación (ya existe); ahora también autentica la ruta LLM | `token-de-prueba-agente` |

## Threat model (incremental sobre 002/008)

| Id | Amenaza | Mitigación en esta feature |
|----|---------|----------------------------|
| **T7-trazas** | Fuga de PII/secretos por atributos de span (número, `id_ref`, `sub`, glosa, token, cabeceras de auth) | `remove:` de defaults sensibles, **sin** captura de contenido, correlación por `conversacionId` (no `sub`); prueba `test_trazas_sin_pii` (FR-017/18/19). |
| **T-egress** | El agente mantiene una salida directa al proveedor del modelo (fuera de la frontera) | `base_url` al gateway + la clave del proveedor solo en el gateway; sin clave, no hay ruta directa (FR-002/003, SC-002). |
| **T-jaeger-net** | Añadir Jaeger abre ruta del agente a MCP/vault | Red `manubank-observabilidad` sin el agente; UI solo al host (FR-013). **SEC-006**. |
| **T-edge-llm** | La ruta LLM del gateway acepta tráfico sin credencial de borde | Política de borde (apiKey) también en la ruta LLM (clase SEC-002, no empeora). |
| **T-content** | agentgateway captura contenido de prompts/resultados por defecto | Verificación de versión + desactivar; si no es desactivable ⇒ **SEC-007** bloqueante. |

**No cerradas por esta feature**: SEC-004 (movimientos en claro), SEC-002/SEC-005 (tramos internos sin
token verificado). Sin cambios en su estado.

## Resumen de decisiones

- D1: `llm:` provider `anthropic` en el gateway; agente con `base_url`+prefijo `anthropic/`; clave solo
  en el gateway.
- D2: tracing OTLP nativo → Jaeger; always-on; `conversation.id` por CEL de cabecera; `remove:`
  sensibles; sin contenido.
- D3: agente solo-propagación (OTel sin exportador) + `instrumentation-httpx`; span por turno;
  `x-conversation-id` estático.
- D4: Jaeger all-in-one en red `manubank-observabilidad` (gateway+jaeger), agente fuera; UI al host.
- D5: fijar versión de agentgateway; validar coexistencia `mcp:`+`llm:`+`tracing` con spike.
- D6 (D-ERR): MCP señala `isError` ante fallo de origen → el gateway marca el span de error; agente
  sigue devolviendo `error_origen`.
- D7: nada falla con Jaeger apagado; tests sin red; gate `MANUBANK_TRACING_ENABLED`.
- D8: nuevas variables `MANUBANK_*`.
