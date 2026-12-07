---

description: "Task list — 020 Pago con autorización vinculada y reserva/captura"
---

# Tasks: Pago con autorización vinculada a la instancia y reserva/captura en el core

**Input**: Design documents from `/specs/020-pago-reserva-y-vinculo/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: incluidos (el proyecto exige evals/contratos por constitución, Principio IX).

**Convenciones**: imports absolutos `src.`; español; dobles en memoria; reloj/fábricas inyectables.
Cada tarea indica ruta de archivo. `[P]` = paralelizable (archivos distintos, sin dependencias abiertas).

---

## Phase 1: Setup

- [X] T001 Verificar baseline en verde antes de empezar: `.venv/bin/python -m pytest -q` y revisar que la rama `020-pago-reserva-y-vinculo` ya trae el `paymentId` en `src/mcp_cuentas/clients/autorizacion_stepup.py` (cambio inicial de la feature).

---

## Phase 2: Foundational (prerrequisitos bloqueantes para todas las historias)

- [X] T002 [P] Añadir helper de hash del beneficiario en `src/shared/identificadores.py`: `derivar_hash_beneficiario(valor) -> str` (SHA-256 sobre el beneficiario **normalizado** con `normalizar_numero`; determinista, puro). Ref: research.md D2.
- [X] T003 Ampliar `IntentPago` en `src/mcp_cuentas/almacen_intents.py` con los campos `reserva_ref: str | None = None` y `beneficiario_hash: str` (cita: `data-model.md` → `IntentPago.reserva_ref`, `IntentPago.beneficiario_hash`); poblar `beneficiario_hash` en `AlmacenIntentsEnMemoria.crear(...)` (o calcularlo en el handler y pasarlo). No exponer ninguno en `ResumenPago`.
- [X] T004 Ampliar el contrato del core en `src/mcp_cuentas/clients/core_cuentas.py` (Protocol `CoreCuentasClient`) con `registrar(...)`, `capturar(...)`, `cancelar(...)` según `contracts/core_reserva_captura.md` (firmas con `payment_id`; captura **sin** importe/beneficiario — INV-020-3).
- [X] T005 Ampliar `shared/auditoria.py` de forma **aditiva**: `Resultado` suma `fondos_insuficientes` y `pago_no_autorizado`; reutilizar los campos no sensibles `referencia` y `capacidad` (nunca PII). Cita: `data-model.md` §2. Ref: research.md D5.
- [X] T006 Ampliar `src/agent/.../resultado.py` (`MENSAJES["pagos"]`) de forma aditiva con mensajes naturales para `fondos_insuficientes` y `pago_no_autorizado` (genéricos, sin detalles técnicos). Verificar que la tool mapea los nuevos estados.

**Checkpoint**: contrato del core y modelo ampliados; la suite sigue compilando (aún sin lógica nueva).

---

## Phase 3: User Story 1 — Binding verificado a la vuelta (Priority: P1) 🎯 MVP

**Goal**: el MCP exige que el `authorization_details` del token aprobado coincida con el intento
(`paymentId` + importe + `beneficiario_hash`) **antes** de ejecutar; fail-closed. Cierra **SEC-015**.

**Independent Test**: aprobar el pago A y confirmar el pago B con el token de A ⇒ `pago_no_autorizado`,
core intacto (quickstart E2).

- [X] T007 [P] [US1] Enriquecer el RAR en `src/mcp_cuentas/clients/autorizacion_stepup.py`: `iniciar()` envía `instructedAmount` y **`creditorAccountHash`** (en vez de/junto al `masked`) usando `derivar_hash_beneficiario`; recibe el `beneficiario_hash` o lo deriva. Cita: `data-model.md` → Autorización vinculada.
- [X] T008 [US1] Hacer que el token aprobado porte el binding: en `AutorizacionStepUpFake.sondear()` (y el formato esperado de `AutorizacionStepUpHttp`) el `token_transaccion` aprobado incluye el claim `authorization_details` con `paymentId`/`amount`/`currency`/`creditorAccountHash` atestiguados (ruta de prueba sin firma, coherente con `MANUBANK_AUTH_FAKE`). Ref: research.md D1/D6.
- [X] T009 [US1] Implementar la verificación del binding en `src/mcp_cuentas/` (módulo nuevo `binding.py` o helper en el handler) reutilizando `src/shared/seguridad/verificacion.py` para decodificar el JWT **offline**; comparar los 4 campos (INV-020-1) y ser **fail-closed** ante token no verificable (INV-020-2). Según `contracts/verificacion_binding.md`.
- [X] T010 [US1] Integrar en `src/mcp_cuentas/handlers/confirmar_pago.py`: tras `sondear()` → `aprobado`, verificar el binding **antes** de ejecutar; si no coincide ⇒ `pago_no_autorizado` (sin tocar el core) y auditar (sin PII, INV-B5). El dato de ejecución sale del intento/reserva, nunca del `authorization_details` (INV-020-3).
- [X] T011 [P] [US1] Contract tests en `tests/contract/test_mcp_pagos.py`: casos de `contracts/verificacion_binding.md` (feliz, paymentId ajeno, importe alterado, hash alterado, sin authorization_details, token inválido).
- [X] T012 [P] [US1] Test objetivo **SEC-015** en `tests/integration/test_sec015_binding.py`: dos pagos; token de A usado para B ⇒ `pago_no_autorizado`, core intacto (E2).
- [X] T013 [P] [US1] Eval estructural en `tests/evals/estructurales/`: un `pago_no_autorizado` no filtra `paymentId`/importe/beneficiario/token en el resultado ni en la auditoría (Principios IV/XI).

**Checkpoint**: US1 entregable por sí sola — el binding se hace cumplir aunque aún no exista la reserva.

---

## Phase 4: User Story 2 — Registro en el core + captura (Priority: P2)

**Goal**: `preparar_pago` registra la reserva en el core (valida fondos, sin hold) antes de autorizar;
`confirmar_pago` captura por `payment_id`. Cierra **SEC-016**.

**Independent Test**: preparar sin fondos ⇒ `fondos_insuficientes` sin iniciar step-up; con fondos ⇒
reserva registrada → captura ⇒ folio (quickstart E1/E3).

- [X] T014 [US2] Implementar `registrar()`/`capturar()`/`cancelar()` en `CoreCuentasFake` (`src/mcp_cuentas/clients/core_cuentas.py`): `dict[payment_id → Reserva]`, validación de fondos contra `saldo_disponible` **sin retener**, idempotencia por `payment_id`, `_pagos_ejecutados` para afirmar "una ejecución". Permitir simular retirada concurrente. Cita: `data-model.md` → Reserva de pago (`estado`, `folio`); INV-M-R*/C*/X*.
- [X] T015 [P] [US2] Implementar `registrar()`/`capturar()`/`cancelar()` en `CoreCuentasHttp` (POST a los endpoints del core real), con idempotencia por `payment_id` y mapeo de errores a `CoreNoDisponible`. Según `contracts/core_reserva_captura.md`.
- [X] T016 [US2] Modificar `src/mcp_cuentas/handlers/preparar_pago.py`: tras validar pertenencia/datos, llamar `core.registrar(...)`; guardar `reserva_ref` en el `IntentPago`; fondos insuficientes ⇒ `fondos_insuficientes` **sin** iniciar step-up (INV-020-4). Mantener enmascarado/saneo y que el LLM no vea datos en claro.
- [X] T017 [US2] Modificar `src/mcp_cuentas/handlers/confirmar_pago.py`: sustituir la ejecución single-shot por `core.capturar(payment_id, token_transaccion)` tras la verificación de binding (US1); mantener idempotencia `payment_id → folio` (INV-020-5).
- [X] T018 [P] [US2] Test objetivo **SEC-016** en `tests/integration/test_sec016_reserva.py`: fondos insuficientes ⇒ `fondos_insuficientes` en preparación, sin step-up, sin reserva capturable (E3); con fondos ⇒ registro + captura (E1).
- [X] T019 [P] [US2] Contract tests en `tests/contract/test_mcp_pagos.py`: `registrar`/`capturar`/`cancelar` (idempotencia, pertenencia, una sola ejecución).
- [X] T020 [P] [US2] Integración en `tests/integration/test_pago_stepup.py`: E1 feliz extremo a extremo con reserva + binding; E6 replay idempotente (mismo folio, `_pagos_ejecutados == 1`).

**Checkpoint**: US1 + US2 → el flujo completo con reserva, binding y captura idempotente.

---

## Phase 5: User Story 3 — Cierre de reservas no capturadas (Priority: P3)

**Goal**: toda reserva no capturada (rechazo, expiración, binding no coincidente, TTL vencido) se
**cierra** para impedir captura tardía.

**Independent Test**: rechazar/expirar/forzar binding no coincidente ⇒ reserva `cerrada`, no capturable
(quickstart E4/E5).

- [X] T021 [US3] En `src/mcp_cuentas/handlers/confirmar_pago.py`, llamar `core.cancelar(payment_id)` en las ramas terminales sin captura: `pago_rechazado`, `pago_expirado`, `pago_no_autorizado` y TTL vencido. Auditar de forma aditiva (INV-020-6). Idempotente (cancelar dos veces no falla).
- [X] T022 [P] [US3] Integración en `tests/integration/test_pago_stepup.py`: E4 (rechazo cierra reserva), E5 (expiración cierra reserva), y que una captura posterior sobre reserva cerrada no procede.
- [X] T023 [P] [US3] Integración E7 en `tests/integration/test_pago_stepup.py`: retirada concurrente entre registrar y capturar ⇒ captura falla **sin cargo**, reserva cerrada, se audita (research D3).

**Checkpoint**: las 3 historias completas.

---

## Phase 6: Polish & Cross-Cutting

- [X] T024 [P] Registrar en `WARNING.MD` las fichas **SEC-015** (binding registrado pero no verificado) y **SEC-016** (instrucción no registrada en el core), remediación = esta feature, y marcarlas **cerradas** con sus tests objetivo.
- [X] T025 [P] Actualizar `CLAUDE.md` con las decisiones transversales de la feature, una línea por decisión con prefijo `[020]` (binding por instancia verificado offline; patrón registro/captura/cancelación del core con validación de fondos **sin hold**; captura por solo `payment_id`; invariante de consenso intent≡reserva≡token; hash del beneficiario para el binding).
- [X] T026 [P] Actualizar `README.md` con los comandos para ejecutar/testear la feature (quickstart E1–E7).
- [X] T027 Correr la suite completa `.venv/bin/python -m pytest -q` + `ruff check src tests` + `black src tests`; confirmar evals estructurales en verde (I/III/IV/VII/X/XI) y que **no** se tocó `gateway/agentgateway/config.yaml`.
- [X] T028 Actualizar el **Status** de `specs/020-pago-reserva-y-vinculo/spec.md` según corresponda y marcar las tareas `[X]`.

---

## Dependencies & Execution Order

- **Setup (T001)** → **Foundational (T002–T006)** → historias.
- **US1 (T007–T013)** depende de Foundational (T002 hash, T005/T006 estados). Es el **MVP**: entregable sola.
- **US2 (T014–T020)** depende de Foundational (T004 contrato core) y se integra con US1 (la captura ocurre
  tras el binding verificado). T017 depende de T010 (confirmar_pago ya verifica binding).
- **US3 (T021–T023)** depende de US2 (necesita `cancelar` del core, T014/T015) y de las ramas terminales
  de confirmar_pago (US1/US2).
- **Polish (T024–T028)** al final.

## Parallel Opportunities

- Foundational: **T002** ∥ (T005, T006) son archivos distintos.
- US1: **T011, T012, T013** (tests) en paralelo tras T010; **T007** ∥ T008 parcialmente.
- US2: **T015** (Http) ∥ T014 (Fake); tests **T018, T019, T020** en paralelo tras T016/T017.
- US3: **T022, T023** en paralelo tras T021.
- Polish: **T024, T025, T026** en paralelo; T027/T028 al cierre.

## MVP Scope

**US1 (binding verificado, cierre de SEC-015)** es el MVP: es el control de seguridad central y se puede
entregar y testear sin la reserva en el core. US2 (reserva/captura, SEC-016) y US3 (cierre) son
incrementos siguientes.
