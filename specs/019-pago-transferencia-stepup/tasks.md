---
description: "Task list for feature 019 — pago/transferencia con autorización step-up por URL"
---

# Tasks: Pago/transferencia con autorización step-up por URL

**Input**: Design documents from `specs/019-pago-transferencia-stepup/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md),
[data-model.md](./data-model.md), [contracts/](./contracts/)

**Tests**: INCLUIDOS. El proyecto es dirigido por contratos (`INV-*`) y evals (Principio IX); cada
contrato y escenario de aceptación tiene al menos un caso.

**Organization**: por user story (US1–US4). US1 es el MVP. `data-model.md` es la fuente canónica de
restricciones de campos; las tareas citan `data-model.md` + `Entity.field`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: paralelizable (archivo distinto, sin dependencias incompletas)
- **[Story]**: US1–US4 (solo en fases de user story)

## Path Conventions

Proyecto único: `src/` y `tests/` en la raíz; imports absolutos con prefijo `src.`.

---

## Phase 1: Setup (Shared Infrastructure)

- [X] T001 [P] Añadir config de pagos a `src/shared/config.py` y `.env.example`: `MANUBANK_PAGO_DOMINIOS_PERMITIDOS` (allowlist), `MANUBANK_PAGO_POLL_SEG`, `MANUBANK_PAGO_POLL_MAX_SEG`, URL/realm del AS para Device Grant, scopes `cuentas:pagos:preparar`/`cuentas:pagos:confirmar`, TTL del intent.
- [X] T002 [P] Declarar `qrcode` como dependencia **opcional** en `pyproject.toml` (extra degradable, D7); import perezoso.

---

## Phase 2: Foundational (Blocking Prerequisites)

**⚠️ CRITICAL**: bloquea TODAS las user stories.

- [X] T003 [P] Crear modelos en `src/mcp_cuentas/models.py`: `IntentPago` (interno), `ResumenPago` (expuesto), enum `EstadoIntent`, `RespuestaPago`, `Comprobante`. Citar `data-model.md`: `IntentPago.payment_id` (opaco CSPRNG prefijo `pay_`), `IntentPago.importe` (Decimal >0, 2 decimales), `IntentPago.moneda` (ISO-4217 coherente con origen), `IntentPago.concepto` (≤140, saneado), `IntentPago.estado` (`EstadoIntent`), `IntentPago.origen_masked`/`beneficiario_masked` (≤ últimos 4), `ResumenPago.*`, `Comprobante.folio`/`estado_pago`.
- [X] T004 [P] Implementar `src/mcp_cuentas/almacen_intents.py` (`AlmacenIntentsEnMemoria`): reloj y fábrica de `payment_id` inyectables, TTL por epoch, partición por terna `sub|azp|conversacionId`, mapa `payment_id→folio`. Citar `data-model.md`: `IntentPago.payment_id`, `IntentPago.creado_epoch`/`expira_epoch`, `IntentPago.folio`.
- [X] T005 [P] Implementar helper transversal `src/shared/seguridad/url_allowlist.py`: `validar_url_autorizacion(url, dominios) -> bool` (exige **HTTPS** + host en allowlist; allowlist vacía ⇒ fail-closed). Citar `data-model.md`: Autorización `url` (HTTPS + allowlist).
- [X] T006 Ampliar `src/mcp_cuentas/clients/core_cuentas.py` con `pagar(token_transaccion, origen, beneficiario, importe, moneda, concepto) -> folio` en `CoreCuentasClient` (Protocol), `CoreCuentasHttp` y `CoreCuentasFake`. La ejecución es **idempotente por clave derivada del `payment_id`** (mismo pago ⇒ mismo folio, una sola ejecución). Citar `data-model.md`: `Comprobante.folio`, máquina de estados §2 (idempotencia).
- [X] T007 [P] Crear `src/mcp_cuentas/clients/autorizacion_stepup.py`: `AutorizacionStepUp` (Protocol), `AutorizacionStepUpHttp` (Device Authorization Grant RFC 8628 + `authorization_details` RAR RFC 9396 contra Keycloak; inicia device-auth y hace polling del token endpoint) y `AutorizacionStepUpFake` (controla `pendiente`/`aprobado`/`rechazado`/`expirado`). Citar `data-model.md`: Autorización `authorization_details` (RAR monto+beneficiario), `token_transaccion`, `device_code`.
- [X] T008 [P] Ampliar `src/shared/auditoria.py` de forma **aditiva**: `Resultado += {pago_preparado, pago_realizado, pago_rechazado, pago_expirado}`; `referencia`=folio; `capacidad`=scope. Sin campos que expongan URL/importe/beneficiario/`sub`.
- [X] T009 [P] Ampliar `src/shared/resultado.py` con los `MENSAJES` de la capacidad "pagos" y cobertura de los nuevos estados en `a_resultado`.
- [ ] T010 Cablear verificación OBO de resource-server para pagos en `src/mcp_cuentas/server.py` (`_verificar_acceso` con scopes `cuentas:pagos:preparar`/`cuentas:pagos:confirmar`, fail-closed, gated por `MANUBANK_APP_TOKEN_AUDIENCE`) y registrar los scopes/flow en `keycloak/realms/manubank-realm.json` (Device Grant + RAR monto+beneficiario). (INV-MP12)
- [X] T011 [P] Dobles en `tests/conftest.py`: `CoreCuentasFake.pagar` (idempotente), `AutorizacionStepUpFake`, operaciones de pago en `McpCuentasClientFake`, intents demo, **reloj fijo** y **fábrica de `payment_id`** determinista.

**Checkpoint**: modelos, almacén, AS, core.pagar, allowlist, auditoría y dobles listos.

---

## Phase 3: User Story 1 - Realizar un pago con autorización por URL (Priority: P1) 🎯 MVP

**Goal**: preparar un pago y, tras la autorización fuerte en el navegador (Device Grant), ejecutarlo y
devolver el folio; la URL nunca llega al LLM.

**Independent Test**: con el `id_ref` de una cuenta propia, preparar→confirmar→(AS fake aprueba)→
`pago_realizado` con folio; verificar enmascarado y que la URL no entra al contexto del modelo (E1, E3).

### Tests for User Story 1

- [X] T012 [P] [US1] Contract test `tests/contract/test_mcp_pagos.py`: INV-MP1–MP3, MP5, MP7–MP10, MP12–MP13 (orden, gate VIII, enmascarado, Device Grant, OBO, auditoría) en el camino feliz.
- [X] T013 [P] [US1] Contract test `tests/contract/test_agent_tool_pagos.py`: INV-AP1–AP7, AP9–AP11 (forma `{estado,mensaje,datos}`, `jwt_usuario`/`ctx` fuera del schema, estados, URL no al LLM).
- [X] T014 [P] [US1] Contract test `tests/contract/test_cliente_autorizacion.py`: INV-CA3–CA7 (permiso `[s/N]`, abrir+URL completa, accept≠aprobado, polling, URL no al LLM).
- [X] T015 [P] [US1] Integration test `tests/integration/test_pago_stepup.py`: E1 (feliz con folio) y E3 (`pago_pendiente` mientras no aprueba).
- [X] T016 [P] [US1] Eval estructural `tests/evals/estructurales/test_principio_viii_pago.py`: sin autorización aprobada ⇒ el core no se invoca; y la URL no aparece en el contexto del LLM.

### Implementation for User Story 1

- [X] T017 [US1] Implementar `src/mcp_cuentas/handlers/preparar_pago.py` siguiendo el orden fijo (OBO → JWT/terna → resolver `id_ref` vault → pertenencia origen → validar datos → enmascarar+sanear → crear intent → auditar → `ResumenPago`). Citar `data-model.md` §4 (orden) y `IntentPago.importe`/`moneda`/`concepto`/`origen_masked`/`beneficiario_masked`. (INV-MP1, MP5, MP7–MP9)
- [X] T018 [US1] Implementar `src/mcp_cuentas/handlers/confirmar_pago.py` con la **máquina de estados** (`pendiente`→`autorizando` iniciando Device Grant → poll AS: `pago_pendiente`/`aprobado`→canjear+`core.pagar`→`ejecutado` → auditar `pago_realizado`). Citar `data-model.md` §2 (máquina) y §4 (orden). (INV-MP2, MP3, MP10, MP13)
- [X] T019 [US1] Registrar las tools `preparar_pago_tool` y `confirmar_pago_tool` en `src/mcp_cuentas/server.py` (docstrings en términos del contrato `{estado,mensaje,datos}`; `ctx: Context`; `jwt_usuario` sin `Annotated`). (INV-AP3, AP6, AP7)
- [X] T020 [P] [US1] Crear wrapper de routing `src/agent/tools/preparar_pago.py` (constantes `nombre_agente`/`nombre_base_mcp`/`capacidad` + `construir_tool_mcp`); transforma salida con `a_resultado`. (INV-AP1, AP2, AP4)
- [X] T021 [US1] Implementar `src/agent/autorizacion/interaccion_stepup.py`: ante `requiere_autorizacion` validar allowlist (usa T005), pedir `[s/N]`, abrir navegador + imprimir URL (+QR remoto, T002), hacer polling de `confirmar_pago` hasta terminal; la URL **no** se devuelve al LLM. Citar `data-model.md`: Autorización `url`/`dominio`/`mensaje`. (INV-CA1, CA3–CA8)
- [X] T022 [US1] Crear wrapper `src/agent/tools/confirmar_pago.py` que **compone** `construir_tool_mcp` con `interaccion_stepup` (desviación justificada del plan); registrar ambas tools en `construir_agente`. (INV-AP5, AP9, AP11)

**Checkpoint**: US1 funcional — pago feliz end-to-end con dobles; la URL fuera del LLM.

---

## Phase 4: User Story 2 - El cliente no autoriza: no se ejecuta ningún pago (Priority: P1)

**Goal**: ninguna ruta mueve dinero sin aprobación; abrir la URL ≠ aprobar.

**Independent Test**: declinar `[s/N]`, no aprobar, o rechazo en el AS ⇒ sin folio de ejecución (E2, E4).

### Tests for User Story 2

- [X] T023 [P] [US2] Integration test en `tests/integration/test_pago_stepup.py`: E2 (declina `[s/N]` ⇒ no ejecuta) y E4 (AS `access_denied` ⇒ `pago_rechazado`).
- [ ] T024 [P] [US2] Eval de comportamiento `tests/evals/comportamiento/test_pago_accept_no_aprobado.py`: abrir la URL no se interpreta como aprobación (se omite sin `ANTHROPIC_API_KEY`).

### Implementation for User Story 2

- [X] T025 [US2] En `src/agent/autorizacion/interaccion_stepup.py`, implementar la rama de **declinar** (`N`/EOF ⇒ termina sin polling ni ejecución) y la semántica accept≠aprobado. (INV-CA3, CA5)
- [X] T026 [US2] En `src/mcp_cuentas/handlers/confirmar_pago.py`, implementar la transición `access_denied ⇒ pago_rechazado` (auditar, sin folio). (INV-MP11)

**Checkpoint**: US1 + US2 — caminos felices y de no-autorización verificados.

---

## Phase 5: User Story 3 - Reintento idempotente y espera: el pago no se duplica (Priority: P2)

**Goal**: polling y reintentos con el mismo `payment_id` no duplican; expiración controlada.

**Independent Test**: tras ejecutar, re-llamar `confirmar_pago` ⇒ mismo folio y una sola ejecución en el
core; autorización expirada ⇒ `pago_expirado` (E5, E6).

### Tests for User Story 3

- [X] T027 [P] [US3] Unit test `tests/unit/test_almacen_intents.py`: TTL, partición por terna, `payment_id→folio` (replay ⇒ mismo folio), transiciones de estado.
- [X] T028 [P] [US3] Integration test en `tests/integration/test_pago_stepup.py`: E6 (replay ⇒ mismo folio, `core.pagar` una vez) y E5 (expiración ⇒ `pago_expirado`).

### Implementation for User Story 3

- [X] T029 [US3] Garantizar **idempotencia** en `confirmar_pago.py` + `almacen_intents.py` + `CoreCuentasFake.pagar`: estado `ejecutado` ⇒ devolver mismo folio sin segunda ejecución. Citar `data-model.md` §2 (idempotencia) e `IntentPago.folio`. (INV-MP4)
- [X] T030 [US3] Implementar la rama de **expiración** (AS `expired_token` o TTL del intent ⇒ `pago_expirado`, sin ejecutar) en `confirmar_pago.py` y el tope `MANUBANK_PAGO_POLL_MAX_SEG` en `interaccion_stepup.py`. (INV-MP11, CA6)

**Checkpoint**: US1 + US2 + US3 — idempotencia y expiración garantizadas.

---

## Phase 6: User Story 4 - URL de autorización no confiable: el cliente la rechaza (Priority: P2)

**Goal**: una URL no-HTTPS o de dominio no permitido se rechaza antes de abrir el navegador.

**Independent Test**: forzar URL `http://` o host fuera de allowlist ⇒ el cliente cancela; allowlist
vacía ⇒ fail-closed (E8).

### Tests for User Story 4

- [X] T031 [P] [US4] Unit test `tests/unit/test_url_allowlist.py`: acepta HTTPS+host permitido; rechaza `http://`, host ajeno y allowlist vacía (fail-closed).
- [X] T032 [P] [US4] Contract/integration: INV-CA1/CA2 en `tests/contract/test_cliente_autorizacion.py` y E8 en `tests/integration/test_pago_stepup.py` (el cliente cancela sin abrir).

### Implementation for User Story 4

- [X] T033 [US4] Hacer cumplir la allowlist en `interaccion_stepup.py` (cancelar + informar si no valida) y asegurar que el MCP **solo emite** URLs permitidas en `confirmar_pago.py` (defensa en profundidad). Citar `data-model.md`: Autorización `url` (HTTPS+allowlist). (INV-MP9, CA1, CA2)

**Checkpoint**: todas las user stories independientemente funcionales.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T034 [P] Registrar brechas en `WARNING.MD`: **SEC-004 [019]** (beneficiario enmascarado + concepto saneado; residual = clase SEC-008), **SEC-013 [019]** (Device Grant + RAR preview + AS fake en demo), **SEC-012 [019]** (Keycloak expuesto/consola sin endurecer); nota de herencia SEC-002/005 (OBO en las 2 tools).
- [X] T035 [P] Test objetivo `tests/integration/test_sec004_pago_en_claro.py`: beneficiario enmascarado + concepto saneado (clase SEC-004) en la salida de pagos.
- [ ] T036 [P] Evals de comportamiento `tests/evals/comportamiento/test_pago_*.py`: concepto inyectado (tratado como dato), intento sobre cuenta de tercero (`no_pertenece`), falla de origen (`error_origen`); se omiten sin `ANTHROPIC_API_KEY`.
- [X] T037 Revisar `src/agent/prompts/system_prompt.md`: si se añade una frase sobre "autorización adicional", que sea **genérica** (sin nombrar tools/estados); verificar que la eval del Principio I sigue en verde. (INV-AP10)
- [X] T038 Actualizar `docker-compose.yml` (env de allowlist + URL del AS en `mcp-cuentas`; documentar Keycloak expuesto como AS del step-up, `mcp-cuentas` sigue sin `ports:`) y validar **E10** de `quickstart.md`. (INV-MP: sin cambios en `gateway/agentgateway/config.yaml`, FR-021)
- [X] T039 **Paso de mantenimiento**: actualizar `CLAUDE.md` con las convenciones `[019]` (segunda operación de escritura como ampliación de MCP publicado; Device Grant por polling sin callback entrante / Keycloak expuesto / Principio X intacto; URL como resultado de tool interceptado por el cliente —elicitation MCP descartada—; `payment_id` = gate VIII + idempotencia; beneficiario enmascarado + concepto saneado; almacén de intents interno; helper `url_allowlist`; auditoría amplía estados de pago + `capacidad`). Solo lo transversal.
- [X] T040 Ejecutar la suite completa y linters: `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check src tests`, `.venv/bin/black src tests`; corregir hallazgos.

---

## Dependencies & Execution Order

- **Setup (Phase 1)**: sin dependencias.
- **Foundational (Phase 2)**: depende de Setup; **bloquea** todas las user stories.
- **User Stories (Phase 3–6)**: dependen de Foundational. Orden de prioridad P1(US1, US2) → P2(US3, US4).
  US1 es el MVP; US2–US4 añaden ramas y cobertura sobre los handlers/cliente de US1 (mismos archivos
  `confirmar_pago.py`/`interaccion_stepup.py` ⇒ secuenciales entre sí en esos archivos).
- **Polish (Phase 7)**: depende de las user stories deseadas.

### Within Each User Story

Tests primero (deben fallar) → implementación. Modelos/almacén/clientes ya en Foundational.

### Parallel Opportunities

- Setup: T001, T002 en paralelo.
- Foundational: T003, T004, T005, T007, T008, T009, T011 en paralelo (archivos distintos); T006 y T010
  tras sus dependencias.
- US1: tests T012–T016 en paralelo; impl T020 en paralelo con T017/T018 (archivos distintos); T019/T021/
  T022 tras sus dependencias.
- Entre stories: US3 y US4 pueden avanzar en paralelo salvo por los archivos compartidos
  (`confirmar_pago.py`).

---

## Parallel Example: User Story 1

```bash
# Tests de US1 juntos:
Task: "Contract test MCP pagos en tests/contract/test_mcp_pagos.py"
Task: "Contract test agent-tool pagos en tests/contract/test_agent_tool_pagos.py"
Task: "Contract test cliente autorización en tests/contract/test_cliente_autorizacion.py"
Task: "Integration E1/E3 en tests/integration/test_pago_stepup.py"
Task: "Eval estructural Principio VIII en tests/evals/estructurales/test_principio_viii_pago.py"
```

---

## Implementation Strategy

### MVP First (User Story 1)

1. Phase 1 Setup → 2. Phase 2 Foundational (CRÍTICO) → 3. Phase 3 US1 → **validar E1/E3** → demo.

### Incremental Delivery

US1 (MVP) → US2 (no-autorización) → US3 (idempotencia/expiración) → US4 (allowlist) → Polish. Cada
story añade valor sin romper las anteriores.

---

## Notes

- Tests antes de implementar (deben fallar primero). Commit por tarea o grupo lógico.
- `data-model.md` es canónico para restricciones; las tareas citan `Entity.field`.
- No tocar `gateway/agentgateway/config.yaml` (FR-021). `mcp-cuentas` permanece **sin puerto de host**.
- Cerrar la feature (merge, Status `Publicado`, `specs/README.md`, `README.md`) es paso aparte tras T040.
