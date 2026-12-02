---

description: "Task list — 014 Agente ↔ Gateway: cliente singleton, opacidad de JWT y resiliencia"
---

# Tasks: Agente ↔ Gateway — cliente singleton, opacidad de JWT y resiliencia

**Input**: Design documents from `specs/014-agente-gateway-resiliente/`

**Prerequisites**: plan.md, spec.md (US1–US4), research.md (D1–D5), data-model.md, contracts/cliente-gateway.md

**Tests**: INCLUIDOS. El proyecto exige evals (Principio IX) y `contracts/cliente-gateway.md` mapea
cada invariante (INV-A10…A16) a una prueba. No es TDD estricto, pero cada historia entrega sus tests.

**Organization**: por historia de usuario (US1–US4), cada una entregable e independientemente
testeable. US1 es el MVP (backbone reutilizable); US2 (opacidad JWT) puede ir en paralelo; US3
(resiliencia) y US4 (multi-MCP) se apoyan en el surface de US1.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede correr en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: US1 | US2 | US3 | US4 (Setup/Foundational/Polish no llevan etiqueta)

## Path Conventions

Proyecto único: `src/`, `tests/` en la raíz. Imports absolutos con prefijo `src.`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: configuración compartida; sin dependencias nuevas.

- [X] T001 [P] Añadir configuración de reintentos a `src/shared/config.py` (`Config.mcp_max_reintentos`, por defecto `3`; opcional `Config.mcp_backoff_base_seg`, por defecto `0.2`) leídos de `MANUBANK_MCP_MAX_REINTENTOS`/`MANUBANK_MCP_BACKOFF_BASE_SEG`, y documentarlos en `.env.example`. Validación `>= 0` (ver data-model.md → `PolíticaDeReintentos.max_reintentos`, `PolíticaDeReintentos.backoff_base_seg`).

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: backbone del bridge — conexión/sesión persistente estilo `MultiServerMCPClient` nativa
sobre `mcp` 2.x. **Bloquea todas las historias** (todas prueban a través del bridge).

**⚠️ CRITICAL**: ninguna historia puede empezar hasta terminar esta fase.

- [X] T002 Crear `src/agent/clients/gateway_bridge.py` con `GatewayMcpBridge` (implementa el Protocolo `ClienteMcp` de `src/agent/clients/definicion.py`): bucle `asyncio` en un **hilo dedicado**; `AsyncExitStack` que mantiene abiertos `httpx.AsyncClient` (cabeceras estáticas: `Authorization: Bearer <app_token>` + `x-conversation-id`) + `streamable_http_client(url, http_client=...)` (transporte **2-tupla** `(read, write)`) + `ClientSession`, con **un solo** `negotiate_auto(session)` en `open()`; métodos `open()`/`close()` de ciclo de vida. Ver data-model.md → campos de `GatewayMcpBridge` (`url`, `app_token`, `conversacion_id`, `_bucle`, `_stack`, `_session`, `_defs_cache`, `_nombre_cache`, `estado`).
- [X] T003 Implementar en `src/agent/clients/gateway_bridge.py` las corutinas internas `_list()`/`_call(nombre_tool, argumentos)` sobre la sesión persistente (`session.list_tools()`/`session.call_tool(...)`; `isError` ⇒ `_OrigenMcpError`), y **portar** `_emparejar_nombre()` y `_extraer_dict()` desde `src/agent/clients/mcp_http.py`. Fallo ⇒ dict `{"resultado": "error_origen"}` (sin filtrar detalle técnico).

**Checkpoint**: el bridge puede abrir/mantener/cerrar una sesión viva; falta el surface sync y las conductas de cada historia.

---

## Phase 3: User Story 1 — Reutilización de infraestructura (Priority: P1) 🎯 MVP

**Goal**: cliente+sesión se construyen una vez por proceso; las consultas sucesivas reutilizan la
sesión sin repetir el handshake.

**Independent Test**: dos consultas seguidas ⇒ **un** solo handshake/descubrimiento (SC-001, INV-A10).

### Implementation for User Story 1

- [X] T004 [US1] Implementar el surface sync de `ClienteMcp` en `GatewayMcpBridge` (`src/agent/clients/gateway_bridge.py`): `listar_tools()` abre la sesión de forma perezosa en la **primera** llamada (handshake único) y **memoiza** `_defs_cache`; `invocar(nombre_base, argumentos)` despacha corutinas al bucle con `asyncio.run_coroutine_threadsafe(...).result()` y **memoiza** la resolución de nombre en `_nombre_cache` (sin re-pedir `tools/list`). (INV-A10)
- [X] T005 [US1] Garantizar **fail-fast** al arranque en `src/agent/clients/gateway_bridge.py`: si el Gateway no responde al abrir (primer `listar_tools`/`open`), propagar la excepción (no modo degradado), conservando el comportamiento INV-A7 de `construir_agente` (`src/agent/app.py` sin cambios). (INV-A16, FR-010)
- [X] T006 [US1] Ciclo de vida en `src/agent/main.py`: construir el bridge **una vez** en `_construir_agente_demo` (instanciar `GatewayMcpBridge` en lugar de `McpGatewayHttp`), reutilizarlo en todos los turnos del REPL y llamar a `close()` al salir (y al terminar el modo un-disparo). (FR-001, INV-A16)
- [X] T007 [US1] Retirar `src/agent/clients/mcp_http.py` (`McpGatewayHttp`) y actualizar todos los imports/usos a `GatewayMcpBridge` (`src/agent/main.py` y los contract tests). Dejar el proyecto importando sin referencias colgantes.
- [X] T008 [P] [US1] Adaptar `tests/contract/test_agent_gateway.py` a `GatewayMcpBridge` (dobles de transporte `_TransporteCM`/`_SesionFake`): afirmar destino = solo la URL del Gateway (INV-A1), `Authorization: Bearer <app_token>` (INV-A2), `jwt_usuario` como argumento (INV-G3) y **una sola** apertura de sesión tras N `invocar()` (INV-A10).
- [X] T009 [P] [US1] Crear `tests/integration/test_sesion_singleton.py`: dos `invocar()` consecutivos ⇒ exactamente **un** `negotiate_auto`/handshake; `close()` libera bucle y `AsyncExitStack` (INV-A10/A16, SC-001).

**Checkpoint**: MVP — el agente reutiliza una única sesión por proceso; US2/US3/US4 pueden construirse encima.

---

## Phase 4: User Story 2 — Opacidad y no-cruce del JWT (Priority: P1)

**Goal**: el JWT llega al Gateway en cada llamada pero nunca es visible al LLM, y una sesión
compartida no filtra el JWT entre peticiones.

**Independent Test**: inspeccionar prompt/estado/schema ⇒ sin JWT; dos JWT distintos sobre la misma
sesión ⇒ cada MCP recibe el suyo (SC-002, FR-011).

### Implementation for User Story 2

- [X] T010 [P] [US2] Crear `src/agent/contexto_identidad.py` con el `ContextVar` `jwt_actual: ContextVar[str | None]` (default `None`) y helpers `fijar(jwt)`/`leer()`/`reset(token)`. (ver data-model.md → `ContextoDePetición` / `ContextVar jwt_actual`)
- [X] T011 [US2] Ajustar `src/agent/tools/fabrica.py` (`_run`): resolver la identidad desde `contexto_identidad.leer()` y, si es `None`, usar el `jwt_usuario` ligado en construcción (compatibilidad/tests); inyectarla como argumento `NOMBRE_IDENTIDAD`. **No** tocar `excluir_identidad` del schema (sigue oculto, Principio IV).
- [X] T012 [US2] Fijar el `ContextVar` por turno en `src/agent/main.py`: `fijar(jwt_usuario)` antes de `agente.invoke(...)` y `reset(token)` después; el app-token nunca entra en esta ruta (sigue estático en el bridge). (FR-004, FR-011)
- [X] T013 [P] [US2] Regresión `tests/evals/estructurales/test_principio_iv_identidad.py`: sigue **verde** (ninguna tool expone identidad); ajustar la fixture `_tools()` si procede para construir con `GatewayMcpBridge`/fake. (INV-A14)
- [X] T014 [P] [US2] Crear `tests/integration/test_jwt_no_cruza_sesion.py`: fijar dos JWT distintos en `jwt_actual` sobre la **misma** sesión del bridge ⇒ cada `call_tool` lleva su propio `jwt_usuario`; `Authorization` es siempre el app-token, **nunca** el JWT (INV-A14, SC-002, FR-011).

**Checkpoint**: identidad por-petición, opaca al modelo, sin cruce entre peticiones.

---

## Phase 5: User Story 3 — Resiliencia ante microcortes (Priority: P2)

**Goal**: reintentar automáticamente ante errores transitorios y reconectar si la sesión cae;
agotados los reintentos, error controlado.

**Independent Test**: transitorio recuperado en ≤3 ⇒ éxito; persistente ⇒ `error_origen`; sesión
caída ⇒ reapertura transparente (SC-003/SC-007, INV-A11/A12/A13).

### Implementation for User Story 3

- [X] T015 [P] [US3] Crear `src/shared/reintentos.py`: `ejecutar_con_reintentos(fabrica_corutina, es_transitorio, max_reintentos, backoff_base_seg, backoff_factor, jitter_seg, dormir)` (con `dormir` **inyectable** para tests deterministas) y el clasificador `es_transitorio(exc) -> bool`. `True`: `httpx.ConnectError`, `httpx.ConnectTimeout`, `httpx.ReadTimeout`, y `httpx.HTTPStatusError` con `status_code ∈ {502, 503, 504}`. `False`: 4xx y `_OrigenMcpError` y cualquier otra. (ver data-model.md → `PolíticaDeReintentos` y `ClasificadorTransitorio`)
- [X] T016 [US3] Integrar reintentos + reconexión en `GatewayMcpBridge` (`src/agent/clients/gateway_bridge.py`): envolver `_call`/`invocar` con `ejecutar_con_reintentos`; ante caída de sesión/transporte, **reabrir** la sesión (`close()`+`open()`) antes de reintentar; agotados los reintentos ⇒ `{"resultado": "error_origen"}`. (INV-A11/A12/A13)
- [X] T017 [US3] Plumbing de config: pasar `config.mcp_max_reintentos` (y backoff) desde `_construir_agente_demo` (`src/agent/main.py`) a `GatewayMcpBridge`. (FR-013)
- [X] T018 [P] [US3] Crear `tests/contract/test_cliente_reintentos.py`: transitorio que se recupera en k≤3 ⇒ éxito; persistente ⇒ `error_origen`; `4xx`/`isError` ⇒ **un** solo intento; usar `dormir` inyectado (sin esperas reales). (INV-A11/A12, SC-003/SC-007)
- [X] T019 [P] [US3] Crear `tests/contract/test_cliente_reconexion.py`: primera llamada falla por sesión caída ⇒ el bridge reabre ⇒ segunda tentativa ok (INV-A13).
- [X] T020 [P] [US3] Crear `tests/integration/test_idempotencia_reintento.py`: un reintento de `presentar_reclamo` con el **mismo** `token_confirmacion` ⇒ el **mismo folio** (reutilizar `McpReclamosClientFake`/`AlmacenTokensEnMemoria` de `tests/conftest.py`, contando invocaciones); no se duplica el reclamo. (Principio VIII, FR-009, SC-005)

**Checkpoint**: microcortes y reinicios del Gateway se recuperan; fallo persistente ⇒ error cortés.

---

## Phase 6: User Story 4 — Descubrimiento multi-MCP en una init (Priority: P2)

**Goal**: las tools de los 3 MCP quedan descubiertas y utilizables tras una única inicialización.

**Independent Test**: con 3 targets publicados, tras una init todas las capacidades están disponibles
sin handshake adicional (SC-004, INV-A15).

### Implementation for User Story 4

- [X] T021 [US4] Verificar/afinar en `GatewayMcpBridge.listar_tools` (`src/agent/clients/gateway_bridge.py`) que un **único** `list_tools` mapea las tools de los 3 targets (cuentas/tarjetas/reclamos) y que `_emparejar_nombre` resuelve los nombres tolerando el prefijo de cada target. (INV-A15)
- [X] T022 [P] [US4] Crear `tests/integration/test_multi_mcp_una_init.py`: un transporte fake que publica tools de 3 targets ⇒ tras **una** init todas las capacidades son resolubles e invocables; un solo handshake (INV-A15, SC-004).

**Checkpoint**: las 3 capacidades operativas tras una sola inicialización.

---

## Phase 6b: Ampliación [014] — stateless + pool HTTP + singleton de app

**Goal**: 3 refinamientos de escala/latencia pedidos tras el MVP (refuerzan RF-01/RF-05).

- [X] T029 [#1] Gateway **stateless**: `mcp.statefulMode: stateless` en `gateway/agentgateway/config.yaml` (sin `Mcp-Session-Id` → sin 404 al reiniciar; escalable sin estado) + `streamable_http_client(terminate_on_close=False)` en el bridge. Prueba: `tests/contract/test_gateway_config.py::test_modo_stateless`.
- [X] T030 [#2] **Pool HTTP a nivel de proceso**: un `httpx.AsyncClient` con `httpx.Limits(max_connections=200, max_keepalive_connections=50)` en `GatewayMcpBridge` que **sobrevive** a las reconexiones (`_reabrir` reusa el pool; solo `cerrar()` lo cierra). Config `MANUBANK_MCP_MAX_CONNECTIONS`/`MANUBANK_MCP_MAX_KEEPALIVE` (ver data-model.md → `GatewayMcpBridge._limites`, `Config.mcp_max_connections/mcp_max_keepalive`). Prueba: `tests/contract/test_cliente_pool_http.py`.
- [X] T031 [#3] **Singleton de aplicación**: `src/agent/aplicacion.py:obtener_app(constructor)` memoiza agente+puente por proceso (tools descubiertas una vez); `main` lo usa. Prueba: `tests/unit/test_app_singleton.py`.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T023 [P] Actualizar `CLAUDE.md` con las decisiones `[014]` (una línea por decisión): `GatewayMcpBridge` (cliente del gateway estilo `MultiServerMCPClient` nativo sobre `mcp` 2.x, sesión persistente + bucle dedicado + reconexión, detrás de `ClienteMcp`); por qué **NO** `langchain-mcp-adapters` (fija `mcp<2.0.0`); identidad por-petición vía `ContextVar` (`agent/contexto_identidad.py`) inyectada como argumento por `fabrica` (sesión identidad-agnóstica, FR-011); helper transversal `shared/reintentos.py` con clasificador de transitorios.
- [X] T024 [P] Revisar `WARNING.MD`: confirmar que `014` **no** abre brechas nuevas ni cambia SEC-002/004/005/008; dejar nota del residual sin PII (doble auditoría *at-least-once* bajo reintento).
- [X] T025 [P] `.venv/bin/ruff check src tests` y `.venv/bin/black src tests` sobre los archivos tocados.
- [X] T026 Ejecutar la suite completa + evals estructurales: `.venv/bin/python -m pytest -q` (todo verde, incluida la regresión del Principio IV).
- [ ] T027 [P] Validación manual de `quickstart.md`: REPL con una sola init y reinicio del Gateway (`docker compose restart agentgateway`) con recuperación. **Pendiente**: requiere Docker + `ANTHROPIC_API_KEY` (no ejecutable en esta sesión); las conductas están cubiertas por pruebas automáticas (`test_sesion_singleton`, `test_cliente_reconexion`, `test_cliente_reintentos`).
- [X] T028 [P] Actualizar `README.md` si el ciclo de vida del agente cambia los comandos de ejecución/test documentados.

---

## Dependencies & Execution Order

### Phase Dependencies
- **Setup (Phase 1)**: sin dependencias.
- **Foundational (Phase 2)**: tras Setup. **Bloquea** todas las historias. `T003` depende de `T002`.
- **US1 (Phase 3)**: tras Foundational. Es el MVP y el backbone del surface sync.
- **US2 (Phase 4)**: tras Foundational; puede ir **en paralelo** a US1 (usa `fabrica` + dobles de `conftest`, no las internals del bridge). `T012` toca `main.py` y conviene coordinarlo con `T006`.
- **US3 (Phase 5)**: tras US1 (`T004`) para integración (`T016`); `T015` (helper) es independiente.
- **US4 (Phase 6)**: tras US1 (`T004`).
- **Polish (Phase 7)**: tras completar las historias deseadas.

### Within Each User Story
- US1: `T004 → {T005, T006, T007}`; `T008`/`T009` tras `T004`.
- US2: `T010 → T011 → T012`; `T013`/`T014` tras `T011`/`T012`.
- US3: `T015` [P]; `T016` tras `T015` + bridge (`T003`/`T004`); `T017` tras `T016`; `T018`/`T019`/`T020` tras `T016`.
- US4: `T021` tras `T004`; `T022` tras `T021`.

### Parallel Opportunities
- Setup `T001` [P] con cualquier cosa.
- Tras Foundational: **US1 y US2 en paralelo**; US3/US4 tras el surface de US1.
- Dentro de historia: `T008`/`T009` (US1); `T013`/`T014` (US2); `T018`/`T019`/`T020` (US3).
- Polish: `T023`/`T024`/`T025`/`T027`/`T028` [P]; `T026` tras el resto.

---

## Parallel Example: User Story 3

```bash
# Tras T016, lanzar en paralelo las pruebas de resiliencia:
Task: "tests/contract/test_cliente_reintentos.py"
Task: "tests/contract/test_cliente_reconexion.py"
Task: "tests/integration/test_idempotencia_reintento.py"
```

---

## Implementation Strategy

### MVP First (US1)
1. Phase 1 Setup → 2. Phase 2 Foundational (backbone del bridge) → 3. Phase 3 US1 →
**STOP & VALIDATE**: `test_sesion_singleton` verde y REPL con una sola init.

### Incremental Delivery
Foundational → **US1 (MVP: reuso)** → US2 (opacidad/no-cruce JWT) → US3 (resiliencia) → US4 (multi-MCP)
→ Polish. Cada historia añade valor sin romper las anteriores (la suite + evals deben seguir verdes).

---

## Notes
- `[P]` = archivos distintos, sin dependencias pendientes. `[Story]` mapea a US1–US4.
- Sin dependencias nuevas; `mcp` sigue en 2.x (NO instalar `langchain-mcp-adapters`).
- Verificar que las evals estructurales (Principio I/III/IV/VII/X) siguen verdes tras cada historia.
- Hacer commit tras cada tarea o grupo lógico; detenerse en los checkpoints para validar.
