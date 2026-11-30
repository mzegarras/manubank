---

description: "Task list — 011 LLM Gateway y trazabilidad de punta a punta con Jaeger"
---

# Tasks: LLM Gateway y trazabilidad de punta a punta con Jaeger

**Input**: Design documents from `specs/011-trazabilidad-llm-gateway/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: SÍ se incluyen (Principio IX — evals obligatorias; el plan enumera pruebas concretas).
Las evals estructurales y las pruebas unit/contract corren **sin red y sin Jaeger**.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede correr en paralelo (archivo distinto, sin dependencias pendientes).
- **[Story]**: US1/US2/US3/US4. Setup/Foundational/Polish no llevan etiqueta de historia.
- Rutas de archivo exactas en cada tarea.

---

## Phase 1: Setup (inicialización)

- [X] T001 [P] Añadir dependencias OpenTelemetry (`opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-instrumentation-httpx`) a `pyproject.toml`
- [X] T002 [P] Añadir las mismas dependencias OpenTelemetry a `src/agent/docker/Dockerfile` (bloque `pip install`)
- [X] T003 [P] Extender `src/shared/config.py`: nuevos campos `llm_gateway_url` (`MANUBANK_LLM_GATEWAY_URL`) y `tracing_enabled` (`MANUBANK_TRACING_ENABLED`, por defecto `false`); reutilizar `modelo_claude` y `gateway_app_token` existentes (research D8)
- [X] T004 [P] Actualizar `.env.example`: añadir `MANUBANK_LLM_GATEWAY_URL`, `MANUBANK_TRACING_ENABLED`; documentar que `ANTHROPIC_API_KEY` pasa a vivir **solo** en el servicio del gateway (research D8)
- [ ] T005 Spike de configuración: fijar una versión concreta de `cr.agentgateway.dev/agentgateway` y validar que un solo `config.yaml` admite `mcp:` (simplificado actual) + `llm:` + bloque de `tracing`; registrar la forma válida (ubicación de `tracing`: `frontendPolicies` vs `config`) en un comentario del propio `config.yaml` o en `research.md` (research D5)

**Checkpoint**: entorno con dependencias y variables listas; versión y forma de config del gateway confirmadas.

---

## Phase 2: Foundational (prerrequisitos bloqueantes de US2/US3/US4)

- [X] T006 Fijar la imagen de `agentgateway` a la versión del spike en `docker-compose.yml` (reemplazar `:latest`) — INV-G11 (depende de T005)
- [X] T007 Añadir el servicio `jaeger` (`jaegertracing/jaeger` all-in-one, receptor OTLP `4317` + UI `16686:16686`) y la red `manubank-observabilidad` a `docker-compose.yml`; unir `agentgateway` a esa red; **no** unir `agent` a ella (research D4) — soporte de US2/US3 y base de US4 (depende de T006)

**Checkpoint**: Jaeger disponible y alcanzable solo por el gateway; el agente sigue aislado.

---

## Phase 3: User Story 1 — El modelo sale por el gateway (Priority: P1) 🎯 MVP

**Goal**: el agente deja de llamar a Anthropic directamente; su único egress del modelo es el gateway,
que custodia la `ANTHROPIC_API_KEY`.

**Independent Test**: retirar `ANTHROPIC_API_KEY` del agente y comprobar que (a) responde consultas vía
gateway y (b) un intento directo a Anthropic no prospera (quickstart E8).

- [X] T008 [P] [US1] Prueba de contrato en `tests/contract/test_agent_llm_gateway.py`: `ChatAnthropic` se construye con `base_url` del gateway, modelo con prefijo `anthropic/` y el **token de aplicación** como credencial (no la clave del proveedor); el agente no lee `ANTHROPIC_API_KEY` — INV-A1/A2 (contracts/propagacion-agente.md)
- [X] T009 [US1] Configurar el backend LLM en `gateway/agentgateway/config.yaml`: bloque `llm` con provider `anthropic`, `params.apiKey: "$ANTHROPIC_API_KEY"`, `transformation.model: stripPrefix("anthropic/")`, y **auth de borde** (apiKey) también en la ruta LLM — INV-G1/G2 (contracts/gateway-tracing.md) (depende de T005, T006)
- [X] T010 [US1] Modificar `src/agent/app.py`: construir `ChatAnthropic(model=f"anthropic/{config.modelo_claude}", base_url=config.llm_gateway_url, api_key=config.gateway_app_token, timeout=None, stop=None)` — INV-A1/A2
- [X] T011 [US1] `docker-compose.yml`: mover `ANTHROPIC_API_KEY` del servicio `agent` al servicio `agentgateway`; añadir `MANUBANK_LLM_GATEWAY_URL` (p.ej. `http://agentgateway:3000`) al `agent` — INV-A2 (FR-002/FR-003)

**Checkpoint**: US1 verificable (E8). El tráfico del modelo cruza el gateway; la clave vive solo ahí.

---

## Phase 4: User Story 2 — El gateway emite trazas del modelo y de herramientas (Priority: P1) 🎯 MVP

**Goal**: agentgateway emite, por configuración, un span por llamada al modelo y uno por herramienta
hacia Jaeger, con duración y estado, sin PII ni contenido.

**Independent Test**: una consulta de cuentas produce en Jaeger un span de modelo y uno de herramienta
con duración/estado, sin PII (quickstart E1, E2); fallo de tokenización ⇒ span de error + `error_origen`
(E6).

**Depende de**: US1 (para que exista el span del **modelo**) y Foundational (Jaeger).

- [X] T012 [P] [US2] Eval estructural en `tests/evals/estructurales/test_trazas_sin_pii.py`: lista blanca de atributos de span permitidos; afirma ausencia de número/`id_ref`/`sub`/glosa/token/cabeceras de auth y de contenido de mensajes/resultados — INV-G8, INV-DATA-1/2 (data-model.md «Span de llamada al modelo» y «Span de llamada a herramienta»)
- [X] T013 [P] [US2] Prueba de contrato en `tests/contract/test_agent_iserror_mapping.py`: un resultado de tool con `isError` se mapea a `error_origen` preservando `{estado,mensaje,datos}` — INV-A9, INV-DATA-5 (data-model.md «Transiciones / estados de span → Fallo de origen»)
- [X] T014 [US2] Añadir el bloque de `tracing` a `gateway/agentgateway/config.yaml`: `host: jaeger:4317`, `randomSampling: true` (always-on), atributo `conversation.id` por CEL desde la cabecera `x-conversation-id`, y `remove:` de atributos por defecto sensibles — INV-G3/G4/G6/G7/G8 (data-model.md «Contexto de traza propagado → x-conversation-id») (depende de T007, T009)
- [ ] T015 [US2] Verificar que la versión fijada **no** captura contenido de prompt/respuesta por defecto; si existe un flag, dejarlo **desactivado**; anotar el resultado en `research.md` (FR-018)
- [X] T016 [US2] `src/mcp_cuentas/handlers/consultar_cuentas.py` (y el resto de handlers del MCP de cuentas): ante fallo de origen (vault/core) devolver el resultado de tool señalado como `isError`, manteniendo el payload `error_origen` — D-ERR, INV-G9, INV-DATA-5 (data-model.md «Transiciones / estados de span»)
- [X] T017 [P] [US2] `src/mcp_tarjetas/handlers/`: mismo cambio D-ERR (señalar `isError` ante fallo de origen) — INV-G9, INV-DATA-5
- [X] T018 [US2] `src/agent/clients/mcp_cuentas_http.py` y `mcp_tarjetas_http.py`: mapear un resultado de `call_tool` con `isError` a `error_origen` sin romper `{estado,mensaje,datos}` — INV-A9 (depende de T016, T017)

**Checkpoint**: US2 verificable (E1, E2, E6). Spans de modelo y herramienta visibles, sin PII, con error en fallo de origen.

---

## Phase 5: User Story 3 — Una única traza por turno, anidada y buscable (Priority: P2)

**Goal**: cada turno es una traza; los spans del gateway quedan anidados bajo el contexto propagado por
el agente y las trazas se buscan por `conversacionId`.

**Independent Test**: conversación multi-turno ⇒ una traza por turno, spans del gateway anidados,
búsqueda por la etiqueta `conversation.id` (quickstart E3, E4, E5).

**Depende de**: US2 (debe haber spans que anidar/correlacionar).

- [X] T019 [P] [US3] Prueba de contrato en `tests/contract/test_agent_tracing_headers.py`: ambos egress (modelo y MCP) envían `traceparent` y `x-conversation-id` = `conversacionId`, **nunca** el `sub` — INV-A5/A6 (data-model.md «Contexto de traza propagado»)
- [X] T020 [P] [US3] Prueba unitaria en `tests/unit/test_observabilidad.py`: el setup OTel es solo-propagación (sin `SpanProcessor` de export), no abre conexión de red y está desactivado por defecto — INV-A3/A8
- [X] T021 [US3] Crear `src/agent/observabilidad.py`: `TracerProvider` con muestreo always-on **sin exportador**, propagador W3C `tracecontext`, instrumentación de `httpx`; todo gateado por `MANUBANK_TRACING_ENABLED` — INV-A3 (depende de T001, T002, T003)
- [X] T022 [US3] `src/agent/main.py`: inicializar observabilidad y envolver cada turno de `invoke` en un span raíz `"turno"` — INV-A4 (depende de T021)
- [X] T023 [US3] `src/agent/clients/mcp_cuentas_http.py`: añadir la cabecera `x-conversation-id` (= `conversacion_id` del contexto) al `httpx.AsyncClient`, junto al `Authorization` existente — INV-A6 (data-model.md «Contexto de traza propagado → x-conversation-id») (toca el mismo archivo que T018)
- [X] T024 [P] [US3] `src/agent/clients/mcp_tarjetas_http.py`: misma cabecera `x-conversation-id` — INV-A6 (toca el mismo archivo que T018)
- [X] T025 [US3] `src/agent/app.py`: fijar `default_headers={"x-conversation-id": ...}` en `ChatAnthropic` — INV-A6 (toca el mismo archivo que T010)

**Checkpoint**: US3 verificable (E3, E4, E5). Una traza por turno, anidada y buscable por conversación.

---

## Phase 6: User Story 4 — Jaeger sin romper el aislamiento ni el funcionamiento (Priority: P2)

**Goal**: añadir Jaeger no debilita el aislamiento de redes ni el funcionamiento cuando está apagado.

**Independent Test**: apagar Jaeger y confirmar que las consultas funcionan (E7); verificar que el agente
no alcanza MCP/tokenización/almacén/Jaeger y que tokenización no se publica en el gateway (E9).

**Nota**: el servicio Jaeger se añadió en Foundational (T007); esta fase fija sus **propiedades** de
seguridad y robustez.

- [X] T026 [US4] `docker-compose.yml`: confirmar que `agent` **no** está en `manubank-observabilidad`, que la UI de Jaeger solo se publica al host (`16686`) y que el aislamiento borde/interna/vault se mantiene — INV-A3, FR-013 (quickstart E9)
- [X] T027 [US4] Asegurar que el export de trazas del gateway es **best-effort**: con Jaeger caído, el gateway no falla las peticiones y el agente responde igual — FR-015 (quickstart E7)
- [X] T028 [US4] Confirmar que `gateway/agentgateway/config.yaml` **no** declara la tokenización como target y que el gateway no la enruta — INV-G10, FR-014 (quickstart E9)

**Checkpoint**: US4 verificable (E7, E9). Aislamiento intacto; degradación elegante sin Jaeger.

---

## Phase 7: Polish & Cross-Cutting

- [X] T029 [P] Actualizar `CLAUDE.md` con las decisiones `[011]` (una línea por decisión: egress único/LLM Gateway, trazas por config + propagación sin exportar, red `manubank-observabilidad`, `isError` ante fallo de origen) — paso de mantenimiento del plan
- [X] T030 [P] Actualizar `WARNING.MD`: añadir `SEC-006` (UI de Jaeger sin auth, solo prueba), anotar la extensión de `SEC-002` al borde LLM, y registrar `SEC-007` **solo** si T015 encontró captura de contenido no desactivable
- [X] T031 Ejecutar la suite completa `\.venv/bin/python -m pytest -q` y confirmar 0 regresiones, sin red ni Jaeger — FR-016
- [X] T032 [P] `\.venv/bin/ruff check src tests` y `\.venv/bin/black src tests`
- [ ] T033 Ejecutar manualmente el quickstart E1–E9 en Docker (`docker compose up -d`) y confirmar los resultados esperados

---

## Dependencies & Execution Order

- **Setup (T001–T005)** → antes de todo. T005 (spike) bloquea las tareas de config del gateway (T009, T014) y el pin (T006).
- **Foundational (T006–T007)** → antes de US2/US3/US4. T007 (Jaeger) no bloquea US1.
- **US1 (T008–T011)** → MVP parte 1. Depende de Setup + Foundational (T006). No depende de US2/US3/US4.
- **US2 (T012–T018)** → MVP parte 2. Depende de **US1** (span de modelo) + T007 + T014 (config tracing). D-ERR (T016–T018) es independiente del tracing y puede avanzar en paralelo a T014/T015.
- **US3 (T019–T025)** → depende de **US2** (spans que anidar). T023/T024 tocan los mismos archivos que T018 (US2); ejecutar después de T018. T025 toca el mismo archivo que T010 (US1); ejecutar después de T010.
- **US4 (T026–T028)** → depende de Foundational (T007) y de la config de tracing (T014). Verificación/propiedades.
- **Polish (T029–T033)** → al final. T030 depende de T015 (para decidir SEC-007).

### Conflictos de archivo a respetar (no marcar [P] entre sí)

- `src/agent/app.py`: T010 (US1) → T025 (US3).
- `src/agent/clients/mcp_cuentas_http.py`: T018 (US2) → T023 (US3).
- `src/agent/clients/mcp_tarjetas_http.py`: T017/T018 lógica error, luego T024 (US3).
- `gateway/agentgateway/config.yaml`: T009 (US1) → T014 (US2) → T028 (US4 verifica).
- `docker-compose.yml`: T006 → T007 → T011 (US1) → T026 (US4).

## Parallel Execution Examples

- **Setup**: T001, T002, T003, T004 en paralelo (archivos distintos); T005 en serie.
- **US1**: T008 (test) en paralelo con la preparación; impl T009/T010/T011 en archivos distintos pueden solaparse salvo el orden de compose.
- **US2**: T012 y T013 (tests) en paralelo; T016 y T017 (D-ERR en MCP distintos) en paralelo.
- **US3**: T019 y T020 (tests) en paralelo; T024 en paralelo con T023 **solo** tras T018.
- **Polish**: T029, T030, T032 en paralelo; T031 y T033 en serie al final.

## Implementation Strategy

- **MVP = US1 + US2** (ambas P1): el modelo sale por el gateway y el gateway ya emite trazas de modelo y
  herramienta a Jaeger, sin PII. Es el entregable observable mínimo (coincide con los escenarios E1/E2/E8).
- **Incremento 2 = US3**: una traza por turno, anidada y buscable por conversación (propagación en el
  agente).
- **Incremento 3 = US4**: fijar las propiedades de aislamiento y degradación de Jaeger.
- Cada historia es un checkpoint verificable con su escenario de quickstart; detener y validar antes de
  avanzar.

## Estado de implementación [011]

**Completadas y verificadas sin red** (30/33): código del agente (LLM Gateway, propagación
solo-contexto, cabecera `x-conversation-id`, mapeo `isError`→`error_origen`), D-ERR en los MCP,
config del gateway (`llm` + `tracing`), `docker-compose.yml` (Jaeger + red `manubank-observabilidad`,
clave del modelo movida al gateway, versión fijada), deps, `.env.example`, pruebas nuevas
(contract/unit/eval estructural), `CLAUDE.md` y `WARNING.MD`. Suite: **195 passed, 12 skipped,
1 xfailed**; `ruff`/`black` limpios.

**Pendientes de validación en runtime** (3/33 — requieren Docker + imagen de agentgateway +
`ANTHROPIC_API_KEY`, no ejecutables en este entorno):
- **T005** (spike): confirmar contra agentgateway 1.7.0 que un solo `config.yaml` admite `mcp:` +
  `llm:` + `tracing` y la ubicación exacta del bloque (`frontendPolicies.tracing` vs `config.tracing`).
  La config escrita es la forma mejor documentada; ajustar si el esquema de la versión difiere.
- **T015**: verificar que la versión fijada **no** captura contenido de prompt/respuesta por defecto
  (si lo hiciera y no fuese desactivable ⇒ abrir **SEC-007**, ver `WARNING.MD`).
- **T033**: ejecutar el quickstart E1–E9 en Docker y confirmar los resultados esperados.
