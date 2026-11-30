# Contrato — Configuración de tracing y LLM del gateway `[011]`

Invariantes `INV-G*` verificables sobre `gateway/agentgateway/config.yaml` y el comportamiento
observable del gateway. Las pruebas de contrato (y el quickstart) las comprueban.

## Configuración esperada (forma; adaptar a la versión fijada — ver research D5)

```yaml
# yaml-language-server: $schema=https://agentgateway.dev/schema/config

# (ya existente) MCP: targets de cuentas y tarjetas
mcp:
  port: 3000
  policies:
    apiKey: { mode: strict, keys: [ { key: "$MANUBANK_GATEWAY_API_KEY" } ] }
    cors: { allowOrigins: ["*"], allowHeaders: ["*"], exposeHeaders: ["Mcp-Session-Id"] }
  targets:
    - name: mcp-cuentas  ; mcp: { host: http://mcp-cuentas:8000/mcp }
    - name: mcp-tarjetas ; mcp: { host: http://mcp-tarjetas:8000/mcp }

# NUEVO: backend LLM (Anthropic) — la clave del proveedor vive SOLO aquí
llm:
  models:
    - name: "anthropic/*"
      provider: anthropic
      params: { apiKey: "$ANTHROPIC_API_KEY" }
      transformation: { model: llmRequest.model.stripPrefix("anthropic/") }
  # Auth de borde para la ruta LLM: exige el token de aplicación del agente (clase SEC-002)

# NUEVO: tracing OTLP → Jaeger
frontendPolicies:        # o `config:` según versión fijada
  tracing:
    host: jaeger:4317
    randomSampling: true            # always-on (FR-020)
    attributes:
      conversation.id: 'request.headers["x-conversation-id"]'   # FR-009
    remove: [ client.address, network.protocol.version ]        # FR-017
```

## Invariantes

- **INV-G1 (LLM por el gateway)**: el gateway expone una ruta LLM que acepta la API de mensajes de
  Anthropic y enruta al proveedor; la `ANTHROPIC_API_KEY` solo se referencia en el bloque `llm` del
  gateway (nunca en el servicio `agent`). [FR-001/FR-002]
- **INV-G2 (edge auth LLM)**: la ruta LLM exige la credencial de aplicación del borde; una petición
  sin credencial válida es rechazada y no llega al proveedor. [FR-004, clase SEC-002]
- **INV-G3 (tracing por config)**: el export de trazas se activa por el bloque de configuración, sin
  código de instrumentación propio del proyecto. [FR-006]
- **INV-G4 (spans modelo+herramienta)**: por cada turno con una consulta, el gateway emite ≥1 span de
  modelo y ≥1 span de herramienta, con duración y estado. [FR-005]
- **INV-G5 (continuación de traza)**: si la petición entrante trae `traceparent`, el gateway
  **continúa** esa traza (mismo `trace_id`) y la propaga a los targets MCP; no abre una traza nueva.
  [FR-007/FR-008]
- **INV-G6 (correlación por conversación)**: los spans llevan `conversation.id` tomado de
  `x-conversation-id`; nunca el `sub`. [FR-009/FR-019]
- **INV-G7 (muestreo completo)**: muestreo always-on → cada turno produce traza. [FR-020]
- **INV-G8 (sin PII/secretos)**: ningún atributo de span contiene número, `id_ref`, `sub`, glosa,
  token ni cabecera de auth; no se captura contenido de mensajes/resultados. [FR-017/FR-018]
- **INV-G9 (span de error)**: cuando un `call_tool` falla (origen caído; D-ERR `isError`), el span de
  esa herramienta queda con estado **error**. [FR-011/SC-007]
- **INV-G10 (tokenización no publicada)**: el servicio de tokenización **no** es target del gateway ni
  es alcanzable a través de él. [FR-014 / Principio X]
- **INV-G11 (versión fijada)**: la imagen del gateway usa un tag fijo (no `latest`). [research D5]
