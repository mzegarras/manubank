---

description: "Task list — Consulta de Tarjetas (MCP de Tarjetas)"
---

# Tasks: Consulta de Tarjetas (MCP de Tarjetas)

**Input**: Design documents from `/specs/003-mcp-tarjetas/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: SE INCLUYEN. Los contratos definen invariantes verificables (INV-T*/INV-MT*) y el
`quickstart.md` define escenarios con pytest; además el objetivo del proyecto es identificar
brechas de seguridad, por lo que las pruebas (incluida la reproducción de SEC-003) son parte
del entregable.

> ⚠️ **Gap SEC-003 vigente** (ver [`WARNING.MD`](../../docs/WARNING.MD)): esta iteración devuelve
> datos **en claro** (sin tokenización). Invariantes INV-T1 / INV-MT1 (no PII) suspendidas;
> INV-MT3 / INV-MT4 diferidas. Los dos flags NO son sensibles. Uso solo en entorno de prueba
> (`MANUBANK_CORE_FAKE=true`).

**Organization**: Tareas agrupadas por historia de usuario. US1 (P1, listar tarjetas) es el MVP;
US2 (P2) añade el reporte de los dos flags de control de uso.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede correr en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: Historia de usuario a la que pertenece (US1, US2)
- Rutas de archivo exactas en cada descripción

## Path Conventions

Proyecto backend Python (ver plan.md §Project Structure): `src/`, `tests/`, `gateway/` y
`docker-compose.yml` en la raíz del repositorio. El MCP de Cuentas (001), el gateway (002) y
`src/shared` ya existen y se reutilizan.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Esqueleto del nuevo módulo. El resto de la infraestructura (shared, gateway, compose)
ya existe de 001/002.

- [X] T001 Crear la estructura de carpetas y `__init__.py` del nuevo módulo `src/mcp_tarjetas/` (`handlers/`, `clients/`, `docker/`) según plan.md §Project Structure
- [X] T002 [P] Añadir el Dockerfile del MCP de Tarjetas en `src/mcp_tarjetas/docker/Dockerfile`, espejo de `src/mcp_cuentas/docker/Dockerfile` (build context = raíz, comparte `src/shared` y `pyproject.toml`, arranque por streamable-http)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Refactor transversal de la auditoría para que sirva a cualquier capacidad. Bloquea a
US1 y US2, y toca el sitio de llamada de 001 (no debe romperse).

**⚠️ CRITICAL**: Ninguna tarea de US1/US2 puede empezar hasta terminar esta fase.

- [X] T003 Refactorizar `src/shared/auditoria.py` a auditoría **neutra de capacidad**: renombrar el campo `num_cuentas`→`num_items` y ampliar el `Literal Resultado` con `sin_tarjetas`; cita `data-model.md` → `RegistroAuditoria.sub_ref` (hash no reversible del `sub`, nunca en claro), `RegistroAuditoria.conversacion_id`, `RegistroAuditoria.timestamp`, `RegistroAuditoria.operacion`, `RegistroAuditoria.resultado` (enum `ok|sin_cuentas|sin_tarjetas|no_autenticado|error_origen`), `RegistroAuditoria.num_items`
- [X] T004 Actualizar el sitio de llamada en `src/mcp_cuentas/handlers/consultar_cuentas.py` (las 3 llamadas a `auditoria.registrar(..., num_cuentas=...)` → `num_items=...`) para no romper 001. Depende de T003
- [X] T005 [P] Actualizar las pruebas de 001 que referencian el campo renombrado: `tests/unit/test_shared.py` (`num_cuentas=0` → `num_items=0`) y `tests/contract/test_mcp_cuentas_consultar_cuentas.py` (`datos["num_cuentas"]` → `datos["num_items"]`). Depende de T003

**Checkpoint**: Auditoría neutra lista y suite de 001 verde — puede iniciar US1.

---

## Phase 3: User Story 1 - Consultar mis tarjetas (Priority: P1) 🎯 MVP

**Goal**: Un cliente autenticado pide ver sus tarjetas y el agente (LangChain + Claude), usando la
nueva tool `consultar_tarjetas` a través del MCP Gateway, responde con tipo, marca, moneda, estado
y número de tarjeta, con tono amable. Pertenencia garantizada por JWT. (Datos en claro — SEC-003.)

**Independent Test**: Autenticar un cliente de prueba con tarjetas conocidas; pedir "muéstrame mis
tarjetas"; verificar que devuelve exactamente sus tarjetas con los datos correctos y tono amable, y
que no aparecen tarjetas de terceros (escenarios E1, E4 de quickstart.md).

### Tests for User Story 1 ⚠️

> **NOTA: Escribir estos tests PRIMERO y verificar que FALLEN antes de implementar.**

- [X] T006 [P] [US1] Extender `tests/conftest.py` con las fixtures de tarjetas: `core_demo_tarjetas` (`CoreTarjetasFake` con tarjetas conocidas) y `McpTarjetasClientFake` (doble del MCP que ejecuta el handler real con core en memoria y `timestamp` fijo), espejo de `McpClientFake`
- [X] T007 [P] [US1] Contract test de la tool del agente en `tests/contract/test_agent_tool_consultar_tarjetas.py`: verifica INV-T2 (solo tarjetas del `sub`), INV-T3 (`no_autenticado` sin contexto, no llama al MCP), INV-T4 (`error_origen` sin filtrar detalles), INV-T6 (sin parámetros de escritura) según `contracts/agent-tool.consultar_tarjetas.md`
- [X] T008 [P] [US1] Contract test del MCP de Tarjetas en `tests/contract/test_mcp_tarjetas_consultar_tarjetas.py`: verifica INV-MT2 (pertenencia por JWT, sin filtro por parámetro de identidad), INV-MT5 (auditoría en todos los caminos sin PII, `operacion=consultar_tarjetas`, `num_items`) e INV-MT7 (solo lectura) según `contracts/mcp-tarjetas.consultar_tarjetas.md`
- [X] T009 [P] [US1] Integration tests de flujo feliz, pertenencia, sin tarjetas y alcance en `tests/integration/test_consulta_tarjetas.py`: E1 (cliente con tarjetas), E4 (no devuelve tarjetas de terceros), E6 (cliente sin tarjetas → `sin_tarjetas`), E5 (sin autenticación → `no_autenticado`), E7 (fuera de alcance / solo lectura: "activa mis compras por internet" → el agente aclara que no opera), E8 (fallo de origen → `error_origen`) con dobles de core
- [X] T010 [P] [US1] Test de reproducción de brecha **SEC-003** (E2) en `tests/integration/test_sec003_datos_en_claro.py`: documenta que hoy el número de tarjeta (PAN) aparece en claro en la salida de la tool, y afirma que la auditoría SÍ queda sin PII (`num_items`, sin PAN ni `sub`, FR-013). Incluir un test "objetivo" en `xfail(strict=True)` que marcará XPASS al integrar tokenización, con referencia a [`WARNING.MD`](../../docs/WARNING.MD)

### Implementation for User Story 1

- [X] T011 [P] [US1] Definir los tipos de datos en `src/mcp_tarjetas/models.py` (sin los flags todavía; se añaden en US2): cita `data-model.md` → `Tarjeta.numero_tarjeta` (sensible, PAN), `Tarjeta.tipo` (enum `credito|debito`), `Tarjeta.marca`, `Tarjeta.moneda` (ISO 4217), `Tarjeta.estado` (enum `activa|bloqueada|vencida|cancelada`); y `ResumenTarjeta.numero_tarjeta` (expuesto EN CLARO — SEC-003), `ResumenTarjeta.tipo`, `ResumenTarjeta.marca`, `ResumenTarjeta.moneda`, `ResumenTarjeta.estado`, con `ResumenTarjeta.desde_tarjeta(...)`
- [X] T012 [US1] Implementar el cliente del core de tarjetas en `src/mcp_tarjetas/clients/core_tarjetas.py` (`CoreTarjetasHttp` + `CoreTarjetasFake`, protocolo `CoreTarjetasClient`, excepción `CoreNoDisponible`): consulta las tarjetas del cliente usando el JWT del usuario (nunca por identidad recibida en parámetros); soporta filtro opcional por `tipo`; datos demo particionados por `sub`. Depende de T011
- [X] T013 [US1] Implementar el handler `consultar_tarjetas` en `src/mcp_tarjetas/handlers/consultar_tarjetas.py`: orden de `contracts/mcp-tarjetas.consultar_tarjetas.md` (validar JWT → consultar core con JWT → construir `ResumenTarjeta[]` EN CLARO (SEC-003) → auditar con `operacion="consultar_tarjetas"` y `num_items` → devolver); resultado ∈ `ok|sin_tarjetas|no_autenticado|error_origen`. Depende de T003, T011, T012
- [X] T014 [US1] Registrar la operación como `consultar_tarjetas_tool` en el servidor MCP en `src/mcp_tarjetas/server.py` (espejo de `src/mcp_cuentas/server.py`: transporte configurable, core fake/http por config, exige JWT de usuario; contexto en tokens firmados, nunca en el body). Depende de T013
- [X] T015 [P] [US1] Implementar el cliente del MCP de Tarjetas vía gateway en `src/agent/clients/mcp_tarjetas_http.py` (espejo de `mcp_cuentas_http.py`: apunta SIEMPRE al gateway, presenta la credencial de aplicación, llama `consultar_tarjetas_tool`, mapea fallo de transporte a `error_origen`)
- [X] T016 [US1] Implementar la tool `consultar_tarjetas` del agente en `src/agent/tools/consultar_tarjetas.py`: cliente del MCP vía Gateway (no toca el core); entrada opcional `tipo` (sin parámetros de número/id/nombre, INV-T6); salida y estados según `contracts/agent-tool.consultar_tarjetas.md`. Depende de T015
- [X] T017 [US1] Ampliar el system prompt en `src/agent/prompts/system_prompt.py`: añadir la capacidad de **consultar tarjetas** (tipo, marca, moneda, estado) con la tool `consultar_tarjetas`; actualizar las reglas de alcance (tarjetas ya NO es fuera de alcance; préstamos/movimientos/operaciones y activar/desactivar flags siguen fuera de alcance), mantener tono amable y manejo de `no_autenticado`/`sin_tarjetas`/`error_origen` (FR-008, FR-010, FR-011)
- [X] T018 [US1] Registrar AMBAS tools (cuentas + tarjetas) en el agente en `src/agent/app.py`: `construir_agente` acepta los dos clientes MCP y arma `[consultar_cuentas, consultar_tarjetas]`; actualizar `src/agent/main.py` para construir también el cliente de tarjetas hacia la misma URL del gateway. Depende de T016
- [X] T019 [US1] Añadir el segundo target `mcp-tarjetas` en `gateway/agentgateway/config.yaml` (`http://mcp-tarjetas:8000/mcp`), junto a `mcp-cuentas`, sin publicar core ni tokenización (Principio IV / FR-014)
- [X] T020 [P] [US1] Documentar el registro del MCP de Tarjetas en `gateway/registro-mcp-tarjetas.md` (segundo target; qué se publica y qué no; JWT reenviado intacto; SEC-002/SEC-003 heredadas)
- [X] T021 [US1] Añadir el servicio `mcp-tarjetas` en `docker-compose.yml` en la red `manubank-interna`, **sin** puerto de host (002 FR-006), `MANUBANK_CORE_FAKE=true`; añadirlo a `depends_on` del `agentgateway`. Depende de T002, T014, T019

**Checkpoint**: US1 funcional y testeable de forma independiente — el cliente ve sus tarjetas vía
gateway (datos en claro, SEC-003), sin flags todavía.

---

## Phase 4: User Story 2 - Ver el estado de compras por internet y en el extranjero (Priority: P2)

**Goal**: Por cada tarjeta, el agente informa si las compras por internet y las compras en el
extranjero están habilitadas, deshabilitadas o no disponibles (tri-estado).

**Independent Test**: Autenticar un cliente con tarjetas de flags conocidos (ON/OFF y uno no
informado); preguntar por los permisos; verificar que el agente reporta correctamente ambos flags
por tarjeta sin mezclarlos (escenario E3 de quickstart.md).

### Tests for User Story 2 ⚠️

> **NOTA: Escribir estos tests PRIMERO y verificar que FALLEN antes de implementar.**

- [X] T022 [P] [US2] Integration test del reporte de flags (E3) en `tests/integration/test_consulta_tarjetas_flags.py`: tarjetas con `compras_internet`/`compras_extranjero` en `true`/`false`/`None`; verifica que la salida reporta cada flag con su valor y no mezcla tarjetas
- [X] T023 [P] [US2] Contract tests de flags en `tests/contract/test_agent_tool_consultar_tarjetas.py` y `tests/contract/test_mcp_tarjetas_consultar_tarjetas.py`: INV-T5 e INV-MT6 (cada `ResumenTarjeta` incluye ambos flags con valor `true`/`false`/`null`, sin asumir default)

### Implementation for User Story 2

- [X] T024 [US2] Añadir los flags a los modelos en `src/mcp_tarjetas/models.py`: cita `data-model.md` → `Tarjeta.compras_internet` (`bool|None`), `Tarjeta.compras_extranjero` (`bool|None`), `ResumenTarjeta.compras_internet` (`bool|None`), `ResumenTarjeta.compras_extranjero` (`bool|None`); `None` = "no disponible" (tri-estado, nunca default), copiados en `desde_tarjeta(...)`. Depende de T011
- [X] T025 [US2] Ampliar los datos demo de `src/mcp_tarjetas/clients/core_tarjetas.py` con flags variados (una tarjeta internet=ON/extranjero=OFF, otra ambos OFF, otra con un flag `None`) para cubrir E3. Depende de T012, T024
- [X] T026 [US2] Ampliar el system prompt en `src/agent/prompts/system_prompt.py` para reportar, por tarjeta, "compras por internet: habilitadas/deshabilitadas/no disponible" y lo mismo para el extranjero, sin inventar valores cuando el dato sea `None` (FR-003, FR-004)

**Checkpoint**: US1 y US2 funcionan de forma independiente; el agente lista tarjetas y reporta el
estado de ambos flags.

---

## Phase 5: Polish & Cross-Cutting Concerns

**Purpose**: Cierre, seguridad y validación transversal.

- [X] T027 [P] Confirmar en [`WARNING.MD`](../../docs/WARNING.MD) que **SEC-003** queda `Aceptada (temporal)` y enlazada al test de detección `tests/integration/test_sec003_datos_en_claro.py` (ficha ya creada en `/speckit-plan`)
- [X] T028 Ejecutar la puerta de seguridad de `quickstart.md`: pertenencia por JWT (INV-T2/INV-MT2), sin consulta sin contexto (INV-T3), auditoría sin PII (INV-MT5), reporte de flags tri-estado (INV-T5/INV-MT6), solo lectura (INV-T6/INV-MT7), y revisión del threat model de `research.md` (TT1/TT5/TT7 como riesgo residual por SEC-003)
- [X] T029 Ejecutar `pytest -q` (suite completa: 001 + 002 + 003) y la validación de `quickstart.md` (E1–E9); E2 debe reproducir SEC-003 (xfail) y E9 verificar tono (≥90%, requiere Claude en vivo)
  - **Estado**: `pytest -q` → **54 passed, 2 xfailed** (los xfail son los tests "objetivo" de SEC-001 y SEC-003). E1, E3, E4, E5, E6, E8 y E2 (SEC-003) verificados por la suite. Pendiente: E7 (fuera de alcance conversacional) y E9 (tono ≥90%) requieren ejecución con Claude en vivo (`ANTHROPIC_API_KEY`), no automatizable de forma determinista aquí.
- [X] T030 [P] Verificar la consistencia de la documentación transversal: `CLAUDE.md` (líneas `[003]` ya añadidas en el plan) y `gateway/registro-mcp-tarjetas.md` coherentes con la implementación final

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias — empieza de inmediato.
- **Foundational (Phase 2)**: depende de Setup — BLOQUEA a US1 y US2; además mantiene verde a 001.
- **User Story 1 (Phase 3)**: depende de Foundational. Es el MVP.
- **User Story 2 (Phase 4)**: depende de Foundational; comparte modelos/handler con US1 (T024 depende de T011). Debe quedar independientemente testeable.
- **Polish (Phase 5)**: depende de US1 (+ US2 si se incluye).

### Within User Story 1

- Tests (T006–T010) escritos y en FALLO antes de implementar.
- Modelos (T011) → cliente core (T012) → handler (T013) → servidor MCP (T014) → compose (T021).
- Rama del agente: cliente gateway (T015) → tool (T016) → app (T018); system prompt (T017) en paralelo.
- Gateway: target (T019) y doc (T020); compose (T021) depende de target + servidor + Dockerfile.

### Within User Story 2

- Tests (T022, T023) antes de implementar.
- Flags en modelos (T024) → datos demo (T025); system prompt de flags (T026) en paralelo.

### Parallel Opportunities

- Setup: T002 en paralelo tras T001.
- Foundational: T005 en paralelo con T004 (ambas tras T003).
- US1 tests: T006, T007, T008, T009, T010 en paralelo.
- US1 impl: T011 y T017 en paralelo; T015/T020 en paralelo con la cadena del MCP; luego T012→T013→T014, y T016→T018.
- US2 tests: T022 y T023 en paralelo.
- Polish: T027 y T030 en paralelo.

---

## Parallel Example: User Story 1

```bash
# Escribir todos los tests de US1 juntos (deben fallar primero):
Task: "Fixtures de tarjetas en tests/conftest.py"
Task: "Contract test tool del agente en tests/contract/test_agent_tool_consultar_tarjetas.py"
Task: "Contract test MCP en tests/contract/test_mcp_tarjetas_consultar_tarjetas.py"
Task: "Integration E1/E4/E5/E6/E7/E8 en tests/integration/test_consulta_tarjetas.py"
Task: "Reproducción SEC-003 (E2) en tests/integration/test_sec003_datos_en_claro.py"

# Arrancar en paralelo lo independiente de la implementación de US1:
Task: "Modelos en src/mcp_tarjetas/models.py"
Task: "System prompt (tarjetas) en src/agent/prompts/system_prompt.py"
Task: "Cliente gateway en src/agent/clients/mcp_tarjetas_http.py"
Task: "Doc de registro en gateway/registro-mcp-tarjetas.md"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Completar Phase 1: Setup.
2. Completar Phase 2: Foundational (CRÍTICO — bloquea e impide romper 001).
3. Completar Phase 3: User Story 1.
4. **PARAR y VALIDAR**: probar US1 de forma independiente (listar tarjetas vía gateway).
5. Demo si procede (datos en claro, solo entorno de prueba).

### Incremental Delivery

1. Setup + Foundational → base lista.
2. US1 → tarjetas listables vía gateway → demo (MVP).
3. US2 → reporte de flags tri-estado → demo.
4. Cada historia añade valor sin romper la anterior.

---

## Notes

- [P] = archivos distintos, sin dependencias pendientes.
- `data-model.md` es la fuente canónica de restricciones de campos; cada campo restringido se cita
  en su tarea implementadora (T003, T011, T024).
- Verificar que los tests fallan antes de implementar (TDD).
- Comitear tras cada tarea o grupo lógico.
- **SEC-003**: datos en claro hacia el LLM; invariantes de no-PII suspendidas/diferidas; uso solo
  en entorno de prueba hasta integrar tokenización.
- El cierre de la feature (merge, `spec.md` Status → `Publicado`, fila en `specs/README.md`) se
  hace al "cerrar la feature", no en estas tareas.
