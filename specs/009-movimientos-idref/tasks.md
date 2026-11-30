---
description: "Task list — Selector de movimientos por referencia opaca (id_ref) [009]"
---

# Tasks: Selector de movimientos por referencia opaca (`id_ref`)

**Input**: Design documents from `specs/009-movimientos-idref/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: INCLUIDOS (fake-first; la constitución exige evals, Principio IX). El spec/quickstart piden
pruebas de integración (resolución, no-resolución indistinguible, caída), de contrato y evals.

**Organization**: por user story. US1/US2 = P1; US3 = P2. El cambio vive sobre todo en los **handlers
de movimientos** (una edición cohesiva en US1) y en el **cliente de tokenización** (Foundational); las
historias US2/US3 añaden las pruebas de su comportamiento específico.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: paralelizable (archivos distintos, sin dependencias pendientes).
- **[Story]**: US1..US3 en fases de historia; Foundational/Polish sin etiqueta.

## Path Conventions

Single project: `src/`, `tests/` en la raíz. Imports `src.`. Español en código/comentarios. Sin
módulos, dependencias, redes ni targets de Gateway nuevos.

---

## Phase 1: Setup

> Sin tareas de inicialización: la feature es aditiva sobre `008`/`005`/`007` y no añade dependencias
> ni infraestructura. Se procede directo a Foundational.

---

## Phase 2: Foundational (plumbing que bloquea todas las historias)

**Objetivo**: taxonomía de excepciones del resolver, mensaje, y el renombre `numero`→`id_ref` en las
capas de transporte (agente/cliente/servidor) + el cableado del tokenizador en los handlers y en los
dobles de prueba. Ninguna historia funciona sin esto.

- [X] T001 [P] Añadir la excepción `ReferenciaNoValida` en `src/shared/tokenizacion_cliente.py` y hacer que `TokenizacionHttp.resolver` distinga **404 TOKEN_NO_VALIDO ⇒ `ReferenciaNoValida`** del resto de fallos ⇒ `TokenizacionNoDisponible` — cita `data-model.md` §2 / research.md D1
- [X] T002 [P] En `src/tokenizacion/cliente_fake.py`, `TokenizacionFake.resolver` traduce `vault.TokenInvalido` ⇒ `ReferenciaNoValida` (mismo contrato de excepciones que el cliente Http) — research.md D1
- [X] T003 [P] Ajustar el mensaje de `no_pertenece` de la capacidad `movimientos` en `src/shared/resultado.py` para invitar a **volver a consultar** cuentas/tarjetas (cubre ajeno/inexistente/expirado sin distinguir la causa) — cita `data-model.md` §4 / research.md D2
- [X] T004 [P] Renombrar el selector `numero` → `id_ref` (schema + descripción) en `src/agent/tools/consultar_movimientos_cuenta.py` y `src/agent/tools/consultar_movimientos_tarjeta.py` — cita `data-model.md` §1 (`EntradaConsultarMovimientos*.id_ref`); contracts/agent-tool.movimientos-idref.md INV-A1/A5
- [X] T005 [P] Renombrar `numero` → `id_ref` en los clientes del agente `src/agent/clients/mcp_cuentas_http.py` y `src/agent/clients/mcp_tarjetas_http.py` (reenvían `id_ref`) — cita `data-model.md` §1
- [X] T006 Renombrar `numero` → `id_ref` en las tools de servidor `consultar_movimientos_cuenta_tool`/`consultar_movimientos_tarjeta_tool` (`src/mcp_cuentas/server.py`, `src/mcp_tarjetas/server.py`) y **pasar `_tokenizador`** a los handlers de movimientos — cita `data-model.md` §1
- [X] T007 En `tests/conftest.py`, `McpClientFake.consultar_movimientos_cuenta` y `McpTarjetasClientFake.consultar_movimientos_tarjeta`: aceptar `id_ref` (no `numero`) y pasar el `self._tokenizador` compartido al handler (mismo vault que emitió en la consulta de cuentas/tarjetas)

**Checkpoint**: el transporte habla `id_ref`, el cliente distingue referencia-inválida de caída, y los dobles comparten el vault.

---

## Phase 3: User Story 1 — Ver movimientos de un producto por su `id_ref` (Priority: P1) 🎯 MVP

**Goal**: con un `id_ref` de una consulta previa, el MCP resuelve, valida pertenencia y devuelve los movimientos de ese producto; el número real nunca sale al agente.

**Independent Test**: emitir un `id_ref` (vía la consulta de cuentas, misma conversación/vault) y pedir movimientos con él ⇒ solo los de esa cuenta; el número real no aparece en `datos`.

- [X] T008 [P] [US1] Crear `tests/integration/test_movimientos_idref.py` con el caso feliz: construir cuentas y movimientos desde el **mismo** `McpClientFake` (vault compartido), obtener el `id_ref` de una cuenta y pedir movimientos con ese `id_ref` ⇒ `ok`, solo esa cuenta, y `numero_cuenta`/número real ausente de `datos` (análogo para tarjetas con `McpTarjetasClientFake`)
- [X] T009 [US1] Implementar el paso de resolución en `src/mcp_cuentas/handlers/consultar_movimientos.py` (orden fijo: validar JWT → periodo → **resolver `id_ref` (tipo "cuenta")** → pertenencia aguas arriba con el número resuelto → core → paginar → auditar), usando el número resuelto solo internamente — cita `data-model.md` §3; contracts/mcp.movimientos-idref.md INV-M1/M2/M5/M6
- [X] T010 [US1] Implementar el mismo paso en `src/mcp_tarjetas/handlers/consultar_movimientos.py` (tipo "tarjeta") — cita `data-model.md` §3; contracts/mcp.movimientos-idref.md
- [X] T011 [US1] Actualizar `tests/integration/test_pertenencia_movimientos.py` para seleccionar por `id_ref` (emitir vía la consulta y usar ese `id_ref`), no por `numero`
- [X] T012 [P] [US1] Actualizar `tests/contract/test_mcp_movimientos.py` (el handler recibe `tokenizador` + `id_ref`), `tests/contract/test_agent_tool_consultar_movimientos.py` (schema con `id_ref`, no `numero`) y `tests/unit/test_tools_movimientos_numero.py` (renombrar a selector `id_ref`)

**Checkpoint**: el selector por `id_ref` funciona de punta a punta; cierra el gap de `008`.

---

## Phase 4: User Story 2 — Referencia que no resuelve: respuesta indistinguible (Priority: P1)

**Goal**: un `id_ref` inexistente/ajeno/de otro tipo/expirado ⇒ `no_pertenece` (indistinguible); una caída del vault ⇒ `error_origen`.

**Independent Test**: tres `id_ref` no resolubles (inventado, de otra conversación, expirado con reloj > 15 min) dan la misma respuesta; un tokenizador que simula caída da `error_origen`.

- [X] T013 [P] [US2] En `tests/integration/test_movimientos_idref.py`, casos de no-resolución: `id_ref` inventado, de **otra** conversación y **expirado** (reloj inyectado > 15 min) ⇒ todos `no_pertenece` **idéntico** (mismo estado y mensaje) y sin consultar el core (INV-M3 / SC-002)
- [X] T014 [P] [US2] En `tests/integration/test_movimientos_idref.py`, caso de **caída**: un tokenizador doble que lanza `TokenizacionNoDisponible` ⇒ `error_origen` (distinto de `no_pertenece`, INV-M4)
- [X] T015 [P] [US2] Añadir eval estructural en `tests/evals/estructurales/` que fije "referencia no resoluble ⇒ `no_pertenece`" y que la auditoría del intento no contiene el `id_ref` (Principio IX / INV-M7)

**Checkpoint**: anti-enumeración y separación caída/invalidez verificadas.

---

## Phase 5: User Story 3 — La identidad sigue sin ser parametrizable (Priority: P2)

**Goal**: ni el `id_ref` ni el número resuelto son prueba de propiedad; la pertenencia se valida con el JWT.

**Independent Test**: un `id_ref` que resuelve a un número que no está entre los productos del `sub` ⇒ `no_pertenece`, sin consultar movimientos de ese producto.

- [X] T016 [P] [US3] En `tests/integration/test_movimientos_idref.py`, caso de pertenencia defensiva: resolver un `id_ref` a un número ajeno (tokenizador doble que devuelve un número que no está en las cuentas del `sub`) ⇒ `no_pertenece` y el core no se consulta para ese producto (INV-M5)

**Checkpoint**: la pertenencia aguas arriba sigue siendo la barrera, aun con `id_ref` resoluble.

---

## Phase 6: Polish & Cross-Cutting

- [X] T017 Barrer y actualizar cualquier uso restante del selector `numero` en pruebas de movimientos a `id_ref` (p. ej. `tests/integration/test_movimientos_paginacion.py`, `tests/integration/test_consulta_movimientos.py`, `tests/evals/comportamiento/test_us8_paginacion.py` si aplican), sin cambiar su intención
- [X] T018 Actualizar `WARNING.MD`: **nota aditiva [009]** a SEC-004 (el selector pasa a `id_ref` opaco; la salida de movimientos sigue en claro) y **extender SEC-005** a la resolución desde los MCP de movimientos
- [X] T019 Actualizar `CLAUDE.md` con las decisiones `[009]` (una línea por decisión: tools de movimientos reciben `id_ref` y el MCP lo resuelve —no el agente—; `shared/tokenizacion_cliente.py` distingue `ReferenciaNoValida` de `TokenizacionNoDisponible`; no-resolución ⇒ `no_pertenece`; supersede el `numero` de `005`) — paso de mantenimiento del plan
- [X] T020 [P] Pasar lint/formato: `.venv/bin/ruff check src tests --fix` y `.venv/bin/black src tests`
- [X] T021 Ejecutar `.venv/bin/python -m pytest -q` y la validación offline del `quickstart.md` (A); confirmar verde y que no queda `numero` como selector de movimientos

---

## Dependencies & Execution Order

- **Foundational (Phase 2)** bloquea todo. T001/T002/T003/T004/T005 en paralelo; T006 tras T001–T005 (toca servers y usa el cliente); T007 tras T006 (conftest usa la nueva firma).
- **US1 (Phase 3)** depende de Foundational. T009/T010 implementan el handler (una edición cohesiva que ya cubre el mapeo de excepciones que US2 prueba). **MVP** (cierra el gap de `008`).
- **US2 (Phase 4)** depende de US1 (prueba el comportamiento del handler ya implementado). T013/T014/T015 en paralelo.
- **US3 (Phase 5)** depende de US1. T016 independiente.
- **Polish (Phase 6)** tras las historias; T018/T019 tras US1/US2; T021 al final.

## Parallel Opportunities

- Foundational: T001, T002, T003, T004, T005 en paralelo (archivos distintos).
- US1: T008 y T012 (tests) en paralelo; T009 y T010 (handlers distintos) en paralelo; T011 tras T009.
- US2: T013, T014, T015 en paralelo. US3: T016 en paralelo.
- Polish: T020 en paralelo con la redacción de T017/T018/T019.

## Independent Test Criteria (resumen)

- **US1**: emitir `id_ref` → pedir movimientos con él ⇒ solo ese producto; número real ausente de `datos`.
- **US2**: inventado/otra conversación/expirado ⇒ mismo `no_pertenece`; caída ⇒ `error_origen`.
- **US3**: `id_ref` que resuelve a número ajeno ⇒ `no_pertenece`, sin consultar el core.

## Suggested MVP Scope

**Foundational + US1**. Entrega el selector por `id_ref` de punta a punta (cierra el gap de `008`).
US2 y US3 añaden la verificación de anti-enumeración, separación caída/invalidez y pertenencia
defensiva (sus comportamientos ya quedan implementados en los handlers de US1).
