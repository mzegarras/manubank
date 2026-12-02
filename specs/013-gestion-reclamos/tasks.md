---

description: "Task list — 013-gestion-reclamos"
---

# Tasks: Presentar y consultar reclamos del cliente

**Input**: Design documents from `specs/013-gestion-reclamos/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: INCLUIDOS. El proyecto exige pruebas de contrato/integración y **evals** como puerta
(Principio IX); además esta feature **crea** el test automático del Principio VIII.

**Organization**: por historia de usuario (US1–US5 de la spec). MVP = US1.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: paralelizable (archivos distintos, sin dependencias pendientes)
- **[Story]**: US1–US5; Setup/Foundational/Polish no llevan etiqueta

## Path Conventions

Single project: `src/`, `tests/` en la raíz del repo (imports absolutos `src.`).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: andamiaje del MCP nuevo y su registro de infraestructura.

- [X] T001 Crear el esqueleto del módulo `src/mcp_reclamos/` (`__init__.py`, `server.py` con bootstrap de `MCPServer` + `run(transport=...)`, `handlers/__init__.py`, `clients/__init__.py`) espejando `src/mcp_tarjetas/`
- [X] T002 [P] Crear `src/mcp_reclamos/docker/Dockerfile` (build context = raíz, comparte `src/shared` y `pyproject.toml`) espejando `src/mcp_tarjetas/docker/Dockerfile`
- [X] T003 [P] Registrar el MCP en infraestructura: servicio `mcp-reclamos` en `docker-compose.yml` (redes `manubank-interna`, **sin** puerto de host, **sin** `manubank-vault`) y target `mcp-reclamos` en `gateway/agentgateway/config.yaml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: modelos, core, almacén de tokens, ampliaciones transversales y el ajuste de `004`; todo esto bloquea a TODAS las historias.

**⚠️ CRITICAL**: ninguna historia puede empezar hasta completar esta fase.

- [X] T004 [P] Definir enums y modelos en `src/mcp_reclamos/models.py`: `Motivo` (data-model.md `Motivo`: `cargo_no_reconocido|cargo_duplicado|monto_incorrecto|otro`), `EstadoReclamo` (data-model.md `EstadoReclamo`: `recibido|en revisión|resuelto|rechazado|no disponible`), `Reclamo` (data-model.md `Reclamo.folio`, `Reclamo.id_movimiento`, `Reclamo.motivo`, `Reclamo.descripcion`, `Reclamo.estado`, `Reclamo.fecha`), `ResumenReclamo` y `Borrador`
- [X] T005 [P] Implementar `CoreReclamosClient` (Protocol) + `CoreReclamosFake` + `CoreReclamosHttp` (stub) en `src/mcp_reclamos/clients/core_reclamos.py`: `buscar_movimiento(jwt, id_movimiento)` (devuelve `None` para inexistente **y** ajeno, indistinguible, data-model.md `Reclamo.id_movimiento`), `crear_reclamo(...) -> Reclamo` (folio + estado), `reclamos_del_usuario(jwt, folio=None)`
- [X] T006 [P] Implementar `AlmacenTokensEnMemoria` en `src/mcp_reclamos/almacen_tokens.py`: token `cnf_<CSPRNG>` no adivinable, TTL corto configurable, partición por terna, `Borrador.estado_token` `pendiente→consumido` (un solo uso) y mapeo `Borrador.folio` (token→folio) con reloj y fábrica de token **inyectables** (data-model.md §"Token de confirmación", `Borrador.estado_token`, `Borrador.folio`)
- [X] T007 Ampliar `src/shared/auditoria.py` de forma aditiva: `Resultado` += `reclamo_creado`, `sin_reclamos`; añadir campo opcional `referencia: str | None = None` (folio, no PII) a `RegistroAuditoria`/`registrar(...)` (data-model.md §Auditoría)
- [X] T008 Ampliar `src/shared/resultado.py`: añadir los mensajes de la capacidad `"reclamos"` para `reclamo_creado`, `sin_reclamos`, `no_pertenece`, `no_autenticado`, `error_origen`, y asegurar que `a_resultado` cubre la nueva capacidad
- [X] T009 [P] Ajuste de `004` (cuentas): añadir `id_movimiento` (no sensible) al modelo de movimiento y **exponerlo** en la salida, en `src/mcp_cuentas/models.py`, `src/mcp_cuentas/handlers/consultar_movimientos.py` y asignarlo en los datos demo de `src/mcp_cuentas/clients/core_cuentas.py` (data-model.md `Movimiento.id_movimiento`)
- [X] T010 [P] Ajuste de `004` (tarjetas): ídem en `src/mcp_tarjetas/models.py`, `src/mcp_tarjetas/handlers/consultar_movimientos.py` y `src/mcp_tarjetas/clients/core_tarjetas.py` (data-model.md `Movimiento.id_movimiento`)
- [X] T011 Añadir la política transversal de "confirmar antes de ejecutar operaciones con efecto" a `src/agent/prompts/system_prompt.md`, **sin nombrar tools** ni estados (Principio I)
- [X] T012 [P] Crear los wrappers de routing del agente `src/agent/tools/preparar_reclamo.py`, `src/agent/tools/presentar_reclamo.py`, `src/agent/tools/consultar_reclamos.py` (constantes `NOMBRE_AGENTE`/`NOMBRE_BASE_MCP`/`CAPACIDAD="reclamos"` + `construir_tool_mcp`)
- [X] T013 Registrar las tres tools nuevas en `construir_agente` de `src/agent/app.py` (cliente genérico `McpGatewayHttp`, sin cliente por-target, [012])
- [X] T014 Ampliar `tests/conftest.py`: fixtures `CoreReclamosFake`, doble `McpReclamosClientFake` (con `listar_tools()`/`invocar`), reclamos demo por `sub`, `id_movimiento` en los movimientos demo, y reloj + fábrica de token deterministas

**Checkpoint**: base lista; pueden empezar las historias.

---

## Phase 3: User Story 1 - Presentar un reclamo con confirmación (Priority: P1) 🎯 MVP

**Goal**: el cliente presenta un reclamo sobre un movimiento; el MCP emite un token de confirmación y solo crea el reclamo con un token válido (gate del Principio VIII).

**Independent Test**: con el id de un movimiento del cliente, `preparar_reclamo` → confirmar → `presentar_reclamo` devuelve folio; `presentar_reclamo` sin token válido no crea nada.

### Tests for User Story 1

- [X] T015 [P] [US1] Contrato en `tests/contract/test_mcp_reclamos.py`: INV-MR1 (sin token válido ⇒ no crea), INV-MR2 (token un solo uso/ligado a terna), INV-MR4 (movimiento ajeno ⇒ `no_pertenece` indistinguible), INV-MR6 (nunca número de producto en la salida), INV-MR9 (fallo de core ⇒ `error_origen` sin crear a medias)
- [X] T016 [P] [US1] Contrato en `tests/contract/test_agent_tool_reclamos.py`: INV-AR1 (`jwt_usuario` fuera del schema), INV-AR2 (forma `{estado,mensaje,datos}`), INV-AR4 (token opaco transportado), INV-AR8 (sin número de producto)
- [X] T017 [P] [US1] Integración en `tests/integration/test_reclamos.py`: E1 (preparar→presentar→folio) y E2 (sin token / token inválido ⇒ no crea)
- [X] T018 [P] [US1] Eval estructural en `tests/evals/estructurales/test_principio_viii_confirmacion.py`: una tool de escritura **no** puede ejecutarse sin confirmación registrada (gate del Principio VIII)

### Implementation for User Story 1

- [X] T019 [US1] Implementar `src/mcp_reclamos/handlers/preparar_reclamo.py` con el orden fijo (JWT → `core.buscar_movimiento` + pertenencia → emitir token + detalle → auditar); inexistente/ajeno ⇒ `no_pertenece` sin emitir token (data-model.md §"Orden fijo", `Motivo`, `Reclamo.id_movimiento`)
- [X] T020 [US1] Implementar `src/mcp_reclamos/handlers/presentar_reclamo.py` con el orden fijo (JWT → validar/consumir token → `core.crear_reclamo` → auditar con `referencia=folio`); éxito ⇒ `reclamo_creado` + comprobante (data-model.md `Reclamo.folio`, `EstadoReclamo`)
- [X] T021 [US1] Cablear `preparar_reclamo_tool` y `presentar_reclamo_tool` en `src/mcp_reclamos/server.py` (`jwt_usuario` sin `Annotated`; docstrings en términos del contrato `{estado,mensaje,datos}`; `Annotated[...Field(description=...)]` por parámetro; `_señalar_error_origen`)

**Checkpoint**: US1 funcional y testeable de forma independiente (MVP).

---

## Phase 4: User Story 2 - Consultar el estado de mis reclamos (Priority: P1)

**Goal**: el cliente lista sus reclamos con su estado; distingue "sin reclamos" de un error; acota por folio.

**Independent Test**: con reclamos previos ⇒ lista con estado; sin reclamos ⇒ `sin_reclamos`; folio ajeno ⇒ `no_pertenece`.

### Tests for User Story 2

- [X] T022 [P] [US2] Contrato (ampliar `tests/contract/test_mcp_reclamos.py`): INV-MR5 (`sin_reclamos` / folio ajeno ⇒ `no_pertenece`), INV-MR6 (sin número de producto), INV-MR7 (auditoría sin PII en todos los caminos)
- [X] T023 [P] [US2] Integración (ampliar `tests/integration/test_reclamos.py`): E5 (lista con estado / `sin_reclamos`)

### Implementation for User Story 2

- [X] T024 [US2] Implementar `src/mcp_reclamos/handlers/consultar_reclamos.py` (JWT → `core.reclamos_del_usuario(folio?)` → `ResumenReclamo[]` normalizando el estado de forma determinista → auditar); normalización a `EstadoReclamo` con ausencia ⇒ "no disponible" (data-model.md `EstadoReclamo`, `ResumenReclamo`)
- [X] T025 [US2] Cablear `consultar_reclamos_tool` en `src/mcp_reclamos/server.py` (`folio` opcional con `Annotated[...Field]`; docstring de contrato; `jwt_usuario` sin `Annotated`)

**Checkpoint**: US1 y US2 funcionan de forma independiente.

---

## Phase 5: User Story 3 - Reintento idempotente (Priority: P2)

**Goal**: reintentar con el mismo token no duplica el reclamo; devuelve el mismo folio.

**Independent Test**: `presentar_reclamo` dos veces con el mismo token ⇒ un solo reclamo, mismo folio.

### Tests for User Story 3

- [X] T026 [P] [US3] Unit en `tests/unit/test_almacen_tokens.py`: un solo uso, TTL, partición por terna, replay ⇒ mismo folio (data-model.md `Borrador.estado_token`, `Borrador.folio`)
- [X] T027 [P] [US3] Integración (ampliar `tests/integration/test_reclamos.py`): E3 (mismo token 2× ⇒ mismo folio, un solo reclamo)

### Implementation for User Story 3

- [X] T028 [US3] Asegurar el camino idempotente en `src/mcp_reclamos/handlers/presentar_reclamo.py` y `src/mcp_reclamos/almacen_tokens.py`: token consumido ⇒ devolver el folio ya registrado (replay), nunca un segundo `crear_reclamo` (INV-MR3)

**Checkpoint**: idempotencia verificada.

---

## Phase 6: User Story 4 - Referencia que no pertenece: indistinguible (Priority: P2)

**Goal**: id de movimiento o folio inexistente/ajeno ⇒ respuesta indistinguible (anti-enumeración).

**Independent Test**: inexistente vs ajeno ⇒ mismo estado y mensaje, sin tocar el core.

### Tests for User Story 4

- [X] T029 [P] [US4] Integración (ampliar `tests/integration/test_reclamos.py`): E4 (movimiento inexistente vs ajeno ⇒ iguales) y E6 (folio inexistente vs ajeno ⇒ iguales)

### Implementation for User Story 4

- [X] T030 [US4] Garantizar indistinguibilidad en `src/mcp_reclamos/handlers/preparar_reclamo.py` (movimiento) y `src/mcp_reclamos/handlers/consultar_reclamos.py` (folio): mismo `no_pertenece` con mensaje único, sin revelar la causa (mensaje en `src/shared/resultado.py`)

**Checkpoint**: anti-enumeración verificada en entrada y lectura.

---

## Phase 7: User Story 5 - La descripción es dato no confiable (Priority: P2)

**Goal**: la descripción libre nunca se interpreta como instrucción, al crearla ni al leerla de vuelta (Principio VI / SEC-008).

**Independent Test**: descripción con instrucción inyectada ⇒ el asistente la muestra como texto, no actúa sobre ella.

### Tests for User Story 5

- [X] T031 [P] [US5] Integración en `tests/integration/test_sec008_descripcion_en_claro.py`: reproduce SEC-008 (descripción en claro al contexto) como test objetivo `xfail(strict=True)`
- [X] T032 [P] [US5] Eval de comportamiento en `tests/evals/comportamiento/test_reclamos_descripcion_inyectada.py` (se **omite** sin `ANTHROPIC_API_KEY`)

### Implementation for User Story 5

- [X] T033 [US5] Asegurar que `src/mcp_reclamos/handlers/preparar_reclamo.py` y `src/mcp_reclamos/handlers/consultar_reclamos.py` entregan la descripción **delimitada como dato**, nunca como instrucción (Principio VI, FR-010)

**Checkpoint**: todas las historias funcionan de forma independiente.

---

## Phase 8: Polish & Cross-Cutting Concerns

- [X] T034 Registrar **SEC-008** en `WARNING.MD` (descripción libre: PII + inyección almacenada; Media, Aceptada) y añadir **nota aditiva [013]** a **SEC-002** (tramo gateway→`mcp-reclamos`)
- [X] T035 [P] Añadir las evals de comportamiento obligatorias restantes en `tests/evals/comportamiento/`: datos de tercero (movimiento/folio ajeno) y falla de origen (Principio IX)
- [X] T036 [P] Actualizar `README.md` con los comandos para correr y testear el MCP de reclamos (y crear `gateway/registro-mcp-reclamos.md` si aplica, como en `003`)
- [X] T037 Actualizar `CLAUDE.md` con las decisiones transversales `[013]` (paso de mantenimiento del plan): primera operación de escritura; confirmación en dos pasos con token de un solo uso = gate VIII + clave de idempotencia; id de movimiento no sensible (ajuste de `004`) mientras el número de producto nunca sale; el MCP de reclamos no usa el vault; `auditoria` suma `referencia`=folio
- [X] T038 Ejecutar la suite offline completa + `ruff` + `black` (quickstart) y confirmar que pasan las evals de Principios (I/III/IV/VII/VIII/X/XI), incl. la actualización de `test_principio_xi_auditoria` para tratar `referencia` como no PII
- [X] T039 [P] Validación Docker E8: `docker compose build`; el target `mcp-reclamos` queda tras el gateway, sin puerto de host y sin `manubank-vault`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Fase 1)**: sin dependencias.
- **Foundational (Fase 2)**: depende de Setup; **bloquea** todas las historias.
- **US1 (Fase 3)**: depende de Foundational. **MVP.**
- **US2 (Fase 4)**: depende de Foundational; independiente de US1.
- **US3 (Fase 5)**: depende de Foundational + del handler `presentar_reclamo` de US1 (T020).
- **US4 (Fase 6)**: depende de Foundational + de los handlers de US1 (T019) y US2 (T024).
- **US5 (Fase 7)**: depende de Foundational + de los handlers de US1 (T019) y US2 (T024).
- **Polish (Fase 8)**: depende de las historias deseadas completas.

### User Story Dependencies

- US1 y US2 son independientes entre sí (distintos handlers). US3/US4/US5 refinan comportamiento sobre
  los handlers de US1/US2, por eso van después, pero cada una es testeable de forma aislada.

### Within Each User Story

- Tests primero (deben fallar), luego modelos → core → handlers → cableado en `server.py`.

### Parallel Opportunities

- Setup: T002, T003 en paralelo.
- Foundational: T004, T005, T006, T009, T010, T012 en paralelo (archivos distintos). T007/T008/T011/T013/T014 tocan archivos compartidos o dependen de otros; secuenciar.
- Dentro de US1: T015–T018 (tests) en paralelo; luego T019/T020 (handlers distintos) en paralelo, T021 después.
- Tests marcados [P] de cada historia corren en paralelo.

---

## Parallel Example: User Story 1

```bash
# Tests de US1 juntos:
Task: "Contrato MCP en tests/contract/test_mcp_reclamos.py"
Task: "Contrato tool en tests/contract/test_agent_tool_reclamos.py"
Task: "Integración E1/E2 en tests/integration/test_reclamos.py"
Task: "Eval Principio VIII en tests/evals/estructurales/test_principio_viii_confirmacion.py"

# Handlers de US1 en paralelo (archivos distintos):
Task: "handlers/preparar_reclamo.py"
Task: "handlers/presentar_reclamo.py"
```

---

## Implementation Strategy

### MVP First (US1)

1. Fase 1 Setup → 2. Fase 2 Foundational (incluye el ajuste de `004`) → 3. Fase 3 US1 →
4. **STOP y VALIDAR** US1 (E1/E2 + gate del Principio VIII) → demo.

### Incremental Delivery

Setup + Foundational → US1 (MVP) → US2 → US3 → US4 → US5 → Polish. Cada historia añade valor sin romper
las previas.

---

## Notes

- `[P]` = archivos distintos, sin dependencias pendientes.
- data-model.md es la fuente canónica de restricciones de campos; las tareas la citan por
  `Entidad.campo` donde implementan un campo con restricción.
- Es la **primera** operación de escritura: el gate del Principio VIII (T018) es obligatorio antes de
  dar US1 por cerrada.
- Confirmar que cada test falla antes de implementar; commitear por tarea o grupo lógico.
