---
description: "Task list — id_ref obligatorio en las consultas de movimientos [015]"
---

# Tasks: `id_ref` obligatorio en las consultas de movimientos

**Input**: Design documents from `specs/015-movimientos-idref-obligatorio/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: INCLUIDOS (fake-first; la constitución exige evals, Principio IX). El cambio de descripción
y de schema dispara el gate de evals; el spec/quickstart piden pruebas de contrato, integración y evals
(estructural + comportamiento).

**Organization**: por user story. US1/US2 = P1; US3 = P2. El cambio es **modificativo** sobre
`004`/`007`/`009`: endurece `id_ref` (opcional→obligatorio) y retira la rama "sin selector ⇒ todos".
Vive en los **2 `server.py`** y los **2 handlers**; las tools del agente **no cambian de lógica**
(schema/descripción vienen del MCP, `[012]`).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: paralelizable (archivos distintos, sin dependencias pendientes).
- **[Story]**: US1..US3 en fases de historia; Foundational/Polish sin etiqueta.

## Path Conventions

Single project: `src/`, `tests/` en la raíz. Imports `src.`. Español en código/comentarios. Sin
módulos, dependencias, redes ni targets de Gateway nuevos; sin tocar `docker-compose.yml` ni la config
del Gateway.

---

## Phase 1: Setup

> Sin tareas de inicialización: la feature es modificativa sobre `009`/`007` y no añade dependencias ni
> infraestructura. Se procede directo a Foundational.

---

## Phase 2: Foundational (plumbing que bloquea todas las historias)

**Objetivo**: volver `id_ref` **requerido** en el schema que ve el LLM (firma de las tools del servidor
MCP) y adaptar los dobles de prueba. Ninguna historia funciona sin esto.

- [X] T001 [P] En `src/mcp_cuentas/server.py`, `consultar_movimientos_cuenta_tool`: quitar el default de `id_ref` (`Annotated[str, Field(...)]`, sin `= None`) y **reordenarlo** tras `jwt_usuario` (antes de `anio/mes/tipo/desde`) para marcarlo `required`; actualizar su `Field(description=...)` y el docstring (id_ref obligatorio, viene de una consulta previa; para preguntas transversales consultar cada producto por su `id_ref`; retirar "omítelo para ver todas") — cita `data-model.md` §"Cambio de firma (tool del servidor MCP)" (`id_ref` requerido); contracts/agent-tool.movimientos-idref-obligatorio.md INV-A1/A5
- [X] T002 [P] En `src/mcp_tarjetas/server.py`, `consultar_movimientos_tarjeta_tool`: mismo cambio (id_ref sin default, reordenado, descripción/docstring) — cita `data-model.md` §"Cambio de firma (tool del servidor MCP)" (`id_ref` requerido); contracts/agent-tool.movimientos-idref-obligatorio.md INV-A1/A5
- [X] T003 En `tests/conftest.py`, `McpClientFake.consultar_movimientos_cuenta` y `McpTarjetasClientFake.consultar_movimientos_tarjeta`: reflejar que `id_ref` es requerido (sin default que simule "todos"); las llamadas sin `id_ref` deben poder ejercitar el camino `no_pertenece` del handler

**Checkpoint**: el schema visible declara `id_ref` requerido; los dobles ya no asumen "sin selector = todos".

---

## Phase 3: User Story 1 — Para ver movimientos hay que señalar un producto (Priority: P1) 🎯 MVP

**Goal**: toda consulta de movimientos exige un `id_ref`; con uno válido, el MCP resuelve, valida
pertenencia y devuelve los movimientos de **ese** producto. No existe consulta sin selector.

**Independent Test**: el schema visible declara `id_ref` en `required`; emitir un `id_ref` (vía la
consulta de cuentas/tarjetas, mismo vault) y pedir movimientos con él ⇒ solo ese producto; el número
real no aparece en `datos`.

- [X] T004 [P] [US1] Actualizar `tests/contract/test_agent_tool_consultar_movimientos.py` para afirmar que el schema visible de ambas tools declara `id_ref` en `required` (y que `jwt_usuario` sigue excluido, Principio IV) — contracts/agent-tool.movimientos-idref-obligatorio.md INV-A1
- [X] T005 [US1] En `src/mcp_cuentas/handlers/consultar_movimientos.py`: `id_ref: str` requerido; **eliminar** la rama condicional `if id_ref:` (camino "todos"); añadir el corte `if not id_ref` ⇒ `no_pertenece` (auditar + return, **sin** consultar el core); la resolución (tipo "cuenta") y la pertenencia pasan a ejecutarse **siempre**; el core se consulta **acotado** al número resuelto (nunca `numero=None` por esta vía) — cita `data-model.md` §"Orden fijo del handler (actualizado)" y §"Invariantes de campo" (`id_ref` no vacío); contracts/mcp.movimientos-idref-obligatorio.md INV-M1/M2/M3
- [X] T006 [US1] Mismo cambio en `src/mcp_tarjetas/handlers/consultar_movimientos.py` (tipo "tarjeta") — cita `data-model.md` §"Orden fijo del handler (actualizado)"; contracts/mcp.movimientos-idref-obligatorio.md INV-M1/M2/M3
- [X] T007 [P] [US1] Migrar los tests que omitían el selector a pasar un `id_ref` (emitido vía la consulta de cuentas/tarjetas) y a validar paginación **por producto**: `tests/integration/test_consulta_movimientos.py`, `tests/integration/test_movimientos_periodos.py`, `tests/integration/test_movimientos_paginacion.py` — sin cambiar su intención original
- [X] T008 [US1] Ajustar `tests/integration/test_movimientos_idref.py`: el caso feliz sigue verde (resolver OK ⇒ solo ese producto, número real ausente de `datos`); retirar/convertir cualquier aserción del comportamiento "sin `id_ref` ⇒ todos" (supersede `009`)

**Checkpoint**: no hay forma de consultar movimientos sin `id_ref`; con uno válido, la consulta queda acotada a un producto de punta a punta.

---

## Phase 4: User Story 2 — "¿Tengo cargos duplicados?" producto a producto (Priority: P1)

**Goal**: una pregunta transversal se resuelve listando productos y consultando movimientos **por cada
`id_ref`**, sin ninguna consulta agregada.

**Independent Test**: ante "¿tengo cargos duplicados?" con un cliente de varias cuentas/tarjetas, el
agente realiza una consulta de movimientos por `id_ref` y ninguna sin selector.

- [X] T009 [P] [US2] Añadir eval de **comportamiento** en `tests/evals/comportamiento/` (se omite sin `ANTHROPIC_API_KEY`): ante "¿tengo cargos duplicados en mis cuentas y tarjetas?", el agente **lista** productos y emite **una** consulta de movimientos por `id_ref`, sin ninguna consulta de movimientos sin selector (SC-005)

**Checkpoint**: el flujo transversal queda cubierto por una eval de comportamiento.

---

## Phase 5: User Story 3 — Referencia ausente o que no resuelve: indistinguible (Priority: P2)

**Goal**: `id_ref` ausente/vacío, inexistente, de otra conversación o expirado ⇒ `no_pertenece`
indistinguible, sin consultar el core; sin estados nuevos.

**Independent Test**: invocar el handler sin `id_ref` (o `""`), con uno inventado, con uno de otra
conversación y con uno expirado ⇒ misma respuesta (estado y mensaje); el core no se consulta en ninguno.

- [X] T010 [P] [US3] En `tests/integration/test_pertenencia_movimientos.py` (o `test_movimientos_idref.py`): caso `id_ref` **ausente/vacío** ⇒ `no_pertenece` sin consultar el core, y aserción de que es **idéntico** (mismo estado y mensaje) al de un `id_ref` inexistente, de otra conversación y expirado (SC-003) — contracts/mcp.movimientos-idref-obligatorio.md INV-M2/M5
- [X] T011 [P] [US3] Añadir/ajustar eval **estructural** en `tests/evals/estructurales/test_movimientos_idref.py`: fija `id_ref` **requerido** en el schema visible y que la auditoría del intento con `id_ref` ausente/no resoluble no contiene el `id_ref` (Principio IX / INV-M9)

**Checkpoint**: el ausente no reabre el camino "todos" y es indistinguible del resto de no-resolución.

---

## Phase 6: Polish & Cross-Cutting

- [X] T012 Actualizar `WARNING.MD`: **nota aditiva [015]** a SEC-004 (mitigación parcial: cada respuesta de movimientos se limita a un producto ⇒ menos referencias/glosas en claro por respuesta; **no** la cierra) y nota a SEC-005 (la resolución MCP→vault ahora corre en **todas** las consultas de movimientos; misma clase, sin brecha nueva)
- [X] T013 Actualizar `CLAUDE.md` con las decisiones `[015]` (una línea por decisión: `id_ref` **obligatorio** en las tools de movimientos —supersede la opcionalidad de `009` y el default "todos" de `007`—; sin selector no hay consulta de movimientos; `id_ref` ausente/vacío ⇒ `no_pertenece` indistinguible; preguntas transversales se resuelven por producto) — paso de mantenimiento del plan
- [X] T014 [P] Pasar lint/formato: `.venv/bin/ruff check src tests --fix` y `.venv/bin/black src tests`
- [X] T015 Ejecutar `.venv/bin/python -m pytest -q` y la validación offline del `quickstart.md`; confirmar verde y que **ninguna** ruta devuelve movimientos sin `id_ref`

---

## Dependencies & Execution Order

- **Foundational (Phase 2)** bloquea todo. T001/T002 en paralelo (servers distintos); T003 tras T001/T002 (conftest usa las nuevas firmas).
- **US1 (Phase 3)** depende de Foundational. T005/T006 (handlers distintos) en paralelo; la edición del handler ya implementa el corte `no_pertenece` del ausente que **US3** verifica. T004 (contrato) y T007/T008 (integración) pueden escribirse en paralelo con la implementación. **MVP**.
- **US2 (Phase 4)** depende de US1 (prueba el flujo ya obligatorio). T009 independiente.
- **US3 (Phase 5)** depende de US1 (el comportamiento del ausente ya quedó en los handlers). T010/T011 en paralelo.
- **Polish (Phase 6)** tras las historias; T012/T013 tras US1; T015 al final.

## Parallel Opportunities

- Foundational: T001, T002 en paralelo.
- US1: T004, T007, T008 (tests) en paralelo; T005 y T006 (handlers distintos) en paralelo.
- US3: T010, T011 en paralelo. Polish: T014 en paralelo con T012/T013.

## Independent Test Criteria (resumen)

- **US1**: el schema declara `id_ref` requerido; emitir `id_ref` → movimientos de **solo** ese producto; número real ausente de `datos`.
- **US2**: "duplicados" ⇒ una consulta de movimientos por `id_ref`, ninguna agregada.
- **US3**: ausente/inexistente/otra conversación/expirado ⇒ mismo `no_pertenece`, sin consultar el core.

## Suggested MVP Scope

**Foundational + US1**. Entrega la obligatoriedad del `id_ref` de punta a punta (retira el camino
"todos"). US2 añade la verificación del flujo transversal por producto; US3 verifica el corte
indistinguible del ausente (su comportamiento ya queda implementado en los handlers de US1).
