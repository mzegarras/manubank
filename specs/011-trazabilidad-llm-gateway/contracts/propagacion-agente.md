# Contrato — Propagación de contexto y LLM Gateway en el agente `[011]`

Invariantes `INV-A*` verificables sobre el agente (`src/agent/`). Las pruebas de contrato
(`tests/contract/test_agent_tracing_headers.py`, `test_agent_llm_gateway.py`) y unitarias
(`tests/unit/test_observabilidad.py`) las comprueban con dobles, **sin red ni Jaeger**.

## Invariantes

- **INV-A1 (único egress = gateway)**: el agente dirige **tanto** el tráfico del modelo **como** el de
  herramientas al gateway. `ChatAnthropic` se construye con `base_url` = ruta LLM del gateway y modelo
  `anthropic/<modelo>`; los clientes MCP siguen apuntando al gateway. El agente no conoce la dirección
  de Anthropic ni la de ningún MCP interno. [FR-001]
- **INV-A2 (sin la clave del proveedor)**: el servicio `agent` **no** recibe `ANTHROPIC_API_KEY`; a
  `ChatAnthropic` se le pasa el **token de aplicación** como credencial de borde, no la clave del
  proveedor. [FR-002/FR-003]
- **INV-A3 (propagación sin exportar)**: el agente inicializa OTel en modo **solo-propagación** (sin
  `SpanProcessor` de export; sin conexión a Jaeger). Activarlo **no** abre ninguna conexión de red
  desde el agente. [FR-007a/FR-013/FR-015]
- **INV-A4 (span por turno)**: cada invocación de turno se ejecuta dentro de un span raíz "turno", de
  modo que las llamadas al modelo y a herramientas de ese turno comparten un `trace_id`. [FR-008]
- **INV-A5 (`traceparent` en ambos egress)**: las peticiones salientes del agente —al modelo (SDK de
  Anthropic sobre httpx) y a las herramientas (cliente MCP httpx)— incluyen la cabecera `traceparent`
  inyectada por `opentelemetry-instrumentation-httpx`. [FR-007]
- **INV-A6 (`x-conversation-id` no sensible)**: ambos egress envían `x-conversation-id` =
  `ContextoDeSeguridad.conversacion_id` (claim `conversacionId`), **nunca** el `sub`. [FR-009/FR-019]
- **INV-A7 (identidad no parametrizada)**: el `conversacionId` viaja como cabecera de correlación, no
  como argumento del LLM; el `jwt_usuario` sigue ligándose a la tool desde el contexto (sin cambios).
  [Principio IV]
- **INV-A8 (degradación)**: con `MANUBANK_TRACING_ENABLED=false` (por defecto en tests/CLI) el agente
  se comporta exactamente como antes de la feature. Con Jaeger apagado y tracing activo, las consultas
  no fallan. [FR-015]
- **INV-A9 (error_origen preservado)**: ante un resultado de tool con `isError` (D-ERR, fallo de
  origen), el cliente MCP del agente lo mapea a `error_origen` manteniendo la forma
  `{estado,mensaje,datos}`. [FR-011 / Principio III]
- **INV-A10 (tests sin red)**: la suite existente corre sin red y sin Jaeger; la instrumentación httpx
  no se ejerce en los caminos con dobles. [FR-016]

## Puntos de cambio (referencia)

| Invariante | Archivo | Punto |
|-----------|---------|-------|
| INV-A1/A2 | `src/agent/app.py` | construcción de `ChatAnthropic` (hoy línea 42) |
| INV-A3/A4 | `src/agent/observabilidad.py` (nuevo), `src/agent/main.py` | setup OTel + span por turno en `invoke` |
| INV-A5/A6 | `src/agent/clients/mcp_cuentas_http.py`, `mcp_tarjetas_http.py` | `httpx.AsyncClient(headers=...)` (hoy línea ~83) |
| INV-A6 | `src/shared/seguridad/contexto.py` | `ContextoDeSeguridad.conversacion_id` |
| INV-A9 | `src/agent/clients/mcp_*_http.py` | manejo del resultado de `call_tool` |
| INV-A2/A8 | `src/shared/config.py`, `.env.example`, `docker-compose.yml` | variables de entorno |
