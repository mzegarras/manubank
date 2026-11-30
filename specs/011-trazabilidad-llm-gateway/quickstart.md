# Quickstart — Validación de `[011]` LLM Gateway + trazas con Jaeger

Guía de validación de punta a punta. Prueba los escenarios de aceptación de la spec y las
invariantes de `contracts/`. **Entorno de prueba** (`MANUBANK_CORE_FAKE=true`).

## Prerrequisitos

- Docker Compose. `.env` con `ANTHROPIC_API_KEY` (ahora **solo** la consume el servicio
  `agentgateway`) y `MANUBANK_GATEWAY_APP_TOKEN` / `MANUBANK_GATEWAY_API_KEY`.
- Imagen de agentgateway **fijada** a una versión (no `latest`, research D5).
- UI de Jaeger: `http://localhost:16686` (solo pruebas locales — **SEC-006**).

## Setup

```bash
docker compose build
docker compose up -d            # levanta agent(off), gateway, mcp-cuentas, mcp-tarjetas,
                                # tokenizacion, redis y jaeger
# Readiness del gateway (de 002): http://localhost:15021/healthz/ready
```

Un turno / REPL (igual que hoy):

```bash
docker compose run --rm agent "¿me muestras mis cuentas?"
docker compose run --rm -it agent -i
```

## Escenarios

### E1 — Solo el gateway emite trazas (MVP) · US2 / FR-005/FR-006 / SC-003

1. Lanza una consulta de cuentas.
2. En Jaeger, busca el servicio del gateway → abre la última traza del turno.
3. **Esperado**: ≥1 **span de modelo** (con `gen_ai.request.model`, `gen_ai.usage.*_tokens`) y ≥1
   **span de herramienta** (`consultar_cuentas`), cada uno con duración y estado. Sin instrumentar
   agente/MCP/tokenización. [INV-G3/G4]

### E2 — Trazas sin PII ni contenido · FR-017/FR-018/FR-019 / SC-010

1. Abre la traza de E1 e inspecciona atributos de todos los spans.
2. **Esperado**: **0** ocurrencias de número de cuenta/tarjeta, `id_ref`, `sub`, glosa, token o
   cabecera `Authorization`/`x-api-key`; **0** cuerpos de mensajes o resultados. Presencia de
   `conversation.id` (= `conversacionId`). [INV-G6/G8, INV-DATA-1/2/3]
3. Automatizado: `tests/evals/estructurales/test_trazas_sin_pii.py` (lista blanca de atributos).

### E3 — Una sola traza por turno, anidada · US3 / FR-007/FR-008 / SC-004

1. Lanza un turno.
2. **Esperado**: los spans del gateway (modelo + herramienta) aparecen bajo **una** traza del turno,
   no como trazas sueltas; comparten `trace_id`. [INV-G5, INV-DATA-4]

### E4 — Cuentas + tarjetas en la misma traza · US2/US3 / FR-010 / SC-006

1. Pregunta que combine cuentas y tarjetas ("muéstrame mis cuentas y mis tarjetas").
2. **Esperado**: **una** traza con **dos** ramas de herramienta (`consultar_cuentas` y
   `consultar_tarjetas`) junto a los spans de modelo del turno. [FR-010]

### E5 — Varios turnos, buscables por conversación · US3 / FR-009 / SC-005

1. Mantén una conversación de varios turnos (REPL) con el mismo `conversacionId`.
2. En Jaeger, filtra por la etiqueta `conversation.id`.
3. **Esperado**: una traza por turno; **todas** las del `conversacionId` se recuperan por esa
   etiqueta. [INV-G6, INV-DATA-4]

### E6 — Fallo de tokenización ⇒ span de error + error_origen · US2 / FR-011 / SC-007

1. Detén el servicio de tokenización: `docker compose stop tokenizacion`.
2. Lanza una consulta de cuentas (que requiere tokenizar).
3. **Esperado**: el cliente recibe `error_origen` (sin detalles técnicos) **y** el span de la
   herramienta en Jaeger queda con estado **error** (D-ERR / `isError`). [INV-G9, INV-DATA-5]
4. Reinicia: `docker compose start tokenizacion`.

### E7 — Jaeger apagado: nada falla · US4 / FR-015 / SC-008

1. `docker compose stop jaeger`.
2. Lanza varias consultas.
3. **Esperado**: todas se resuelven igual (0 fallos atribuibles a la ausencia de Jaeger); el gateway
   no bloquea por no poder exportar. [INV-A8, D7]

### E8 — El agente no puede llamar al modelo directamente · US1 / FR-002/FR-003 / SC-002

1. Confirma que el servicio `agent` **no** tiene `ANTHROPIC_API_KEY` (solo lo tiene `agentgateway`).
2. Desde el contenedor del agente, intenta una llamada directa a Anthropic (sin pasar por el gateway).
3. **Esperado**: no prospera (sin credencial del proveedor). Con el flujo normal (vía gateway) la
   consulta sí funciona. [INV-A1/A2]

### E9 — Aislamiento preservado al añadir Jaeger · US4 / FR-013/FR-014 / SC-011

1. Desde el contenedor del agente, intenta alcanzar `mcp-cuentas`, `tokenizacion`, `redis` y `jaeger`.
2. **Esperado**: ninguno accesible (el agente solo está en `manubank-borde`; Jaeger vive en
   `manubank-observabilidad`, que el agente no comparte). El gateway **no** publica tokenización.
   [INV-G10, INV-A3, D4]

## Validación automática (sin red / sin Jaeger) · FR-016

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest tests/contract/test_agent_tracing_headers.py \
                           tests/contract/test_agent_llm_gateway.py \
                           tests/unit/test_observabilidad.py \
                           tests/evals/estructurales/test_trazas_sin_pii.py
```

**Esperado**: toda la suite pasa sin levantar gateway ni Jaeger. [INV-A10/FR-016]

## Mapa escenario → invariantes

| Escenario | Spec | Invariantes |
|-----------|------|-------------|
| E1 | US2, FR-005/006, SC-003 | INV-G3/G4 |
| E2 | FR-017/018/019, SC-010 | INV-G6/G8, INV-DATA-1/2/3 |
| E3 | US3, FR-007/008, SC-004 | INV-G5, INV-DATA-4 |
| E4 | FR-010, SC-006 | FR-010 |
| E5 | US3, FR-009, SC-005 | INV-G6, INV-DATA-4 |
| E6 | FR-011, SC-007 | INV-G9, INV-DATA-5 |
| E7 | FR-015, SC-008 | INV-A8 |
| E8 | US1, FR-002/003, SC-002 | INV-A1/A2 |
| E9 | FR-013/014, SC-011 | INV-G10, INV-A3 |
