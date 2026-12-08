---
description: "Task list — 029 Retiro del step-up de pago (Device Flow + node-oidc-provider), sin referencia"
---

# Tasks: Retiro del step-up de pago (Device Flow + node-oidc-provider)

**Input**: Design documents from `/specs/029-retiro-device-flow-oidc/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: esta feature es de **retiro/cleanup**; no se crean tests nuevos (salvo readaptación). La prueba
central es un **grep de cero referencia** + la suite existente **verde**. Se eliminan/readaptan los tests del
step-up (plan §Project Structure).

**Organización**: por user story. Nota de retiro: el **rewrite del camino de pago** (Phase 2) es prerrequisito
porque no se pueden **borrar** los módulos del step-up hasta que nada los importe, ni dejar la suite verde
hasta que `confirmar_pago` capture directo.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede correr en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: US1 (cero referencia), US2 (pago sin step-up), US3 (regresión registrada)

---

## Phase 1: Setup (línea base)

**Purpose**: fijar el punto de partida y enumerar exactamente qué se retira.

- [X] T001 Confirmar rama `029-retiro-device-flow-oidc` y correr la suite actual como línea base verde: `.venv/bin/python -m pytest -q` (registrar que pasa antes de tocar nada).
- [X] T002 [P] Enumerar el footprint exacto con el inventario de `contracts/inventario-retiro.md`: correr el grep de términos sobre `src/ tests/ docker-compose.yml keycloak/ .env.example README.md CLAUDE.md WARNING.MD` y guardar la lista de hits a retirar (referencia de progreso para US1).

**Checkpoint**: línea base conocida; inventario de hits listo.

---

## Phase 2: Foundational (rewrite del camino de pago — BLOQUEA US1 y US2)

**Purpose**: quitar la dependencia del step-up del **código en ejecución** para que (a) los módulos del
step-up queden sin importadores (borrables en US1) y (b) `confirmar_pago` capture directo. Ningún borrado de
archivos ocurre aquí.

> Orden: primero recortar las **formas** (modelos/almacén/cliente core/resultado/auditoría), luego reescribir
> los **handlers/server/agente** que dependen de esas formas.

- [X] T003 [P] Recortar `EstadoIntent` en `src/mcp_cuentas/models_pago.py`: eliminar `autorizando`, `aprobado`, `rechazado`, `no_autorizado`; conservar `pendiente`, `ejecutado`, `expirado` (data-model.md §2, INV-029-4).
- [X] T004 [P] Recortar `IntentPago` en `src/mcp_cuentas/almacen_intents.py`: eliminar los campos `device_code`, `token_transaccion` y `beneficiario_hash` y sus parámetros en la fábrica/constructor (data-model.md §1, INV-029-3).
- [X] T005 [P] Simplificar `src/mcp_cuentas/clients/core_cuentas.py`: `capturar(...)` deja de recibir `token_transaccion` en fake y http (era material de verificación del binding; el core ejecuta la instrucción reservada por `payment_id`) (research.md D3).
- [X] T006 [P] Recortar `MENSAJES["pagos"]` en `src/shared/resultado.py`: eliminar `requiere_autorizacion`, `pago_pendiente`, `pago_rechazado`, `pago_no_autorizado`; reformular `pago_expirado` ("el pago preparado expiró; vuelve a prepararlo") (data-model.md §4).
- [X] T007 [P] Recortar `Resultado` en `src/shared/auditoria.py`: eliminar `pago_rechazado` y `pago_no_autorizado` (ya no se producen); conservar el resto (data-model.md §4, Principio XI sin PII).
- [X] T008 Reescribir `src/mcp_cuentas/handlers/confirmar_pago.py` a **captura directa** (contracts/pago-sin-stepup.md): quitar imports de `binding`, `autorizacion_stepup` y `url_allowlist`; quitar `iniciar/sondear`, `binding_coincide`, `identidad_autorizador_coincide`, `_ejecutar` con binding/identidad, el parámetro `autorizacion` y `dominios_permitidos`; flujo = validar JWT → cargar intent (ausente⇒`no_pertenece`) → `ejecutado`⇒replay mismo folio → `expirado`/vencido⇒cerrar reserva+`pago_expirado` → `pendiente`⇒`core.capturar(payment_id)`⇒`pago_realizado`/`fondos_insuficientes`/`error_origen` (INV-029-1/2/6/7, depende de T003–T007).
- [X] T009 Simplificar `src/mcp_cuentas/handlers/preparar_pago.py`: eliminar el cálculo y el almacenamiento de `beneficiario_hash` (RAR/binding) y el import de `derivar_hash_beneficiario`; conservar el registro de la reserva en el core y la emisión del `payment_id` (data-model.md §1, depende de T004).
- [X] T010 Actualizar el wiring en `src/mcp_cuentas/server.py`: eliminar la construcción/inyección de `AutorizacionStepUpHttp`/`AutorizacionStepUpFake`, los imports de `autorizacion_stepup` y el paso de `autorizacion`/`dominios_permitidos` a `confirmar_pago` (research.md D2, depende de T008).
- [X] T011 Convertir `src/agent/tools/confirmar_pago.py` en **wrapper de routing puro** (como el resto de tools): quitar la composición con `conducir_autorizacion`; delegar en `construir_tool_mcp`; ajustar el registro en `src/agent/app.py` si cambia la firma de construcción (plan §Project Structure, depende de T008).
- [X] T012 Actualizar la **descripción/docstring** de `@mcp.tool() confirmar_pago` (fuente de verdad del contrato, Principio II): quitar los estados `requiere_autorizacion`/`pago_pendiente`/`pago_rechazado`/`pago_no_autorizado` y toda mención a enlace/autorización; reflejar la captura directa (contracts/pago-sin-stepup.md, depende de T008).

**Checkpoint**: el código en ejecución ya no referencia el step-up; nada importa los módulos a borrar.

---

## Phase 3: User Story 2 — El pago se completa sin step-up (Priority: P1)

**Goal**: `preparar_pago` → `confirmar_pago` captura directo, idempotente, sin pantalla de aprobación.

**Independent Test**: `pytest tests/contract/test_mcp_pagos.py` — `preparar_pago`⇒`pago_preparado`;
`confirmar_pago(payment_id)`⇒`pago_realizado` con folio en la **primera** llamada (sin `requiere_autorizacion`,
sin URL); segundo `confirmar_pago`⇒**mismo folio**.

- [X] T013 [US2] Readaptar `tests/contract/test_mcp_pagos.py`: eliminar el paso por `autorizacion`/polling; afirmar captura directa en `confirmar_pago` e idempotencia por `payment_id→folio` (INV-029-1/2/9).
- [X] T014 [P] [US2] Readaptar `tests/contract/test_agent_tool_pagos.py`: el wrapper de `confirmar_pago` es routing puro (sin interacción de URL, sin allowlist, sin auto-sí/navegador) (INV-029-7).
- [X] T015 [P] [US2] Readaptar `tests/integration/test_sec016_reserva.py`: la reserva se registra en `preparar` y se captura en `confirmar` **sin** gate de "autorizado"; conservar la idempotencia y el cierre de reserva en expiración/fondos.
- [X] T016 [P] [US2] Readaptar la eval estructural `tests/evals/estructurales/test_principio_viii_pago.py`: el gate VIII es el `payment_id` del two-step (no la aprobación del AS) — `confirmar_pago` no captura sin un `IntentPago` válido de la terna (INV-029-6).
- [X] T017 [US2] Verificar US2: correr `pytest -q tests/contract/test_mcp_pagos.py tests/contract/test_agent_tool_pagos.py tests/integration/test_sec016_reserva.py tests/evals/estructurales/test_principio_viii_pago.py` en verde (depende de T013–T016).

**Checkpoint**: el pago funciona end-to-end sin step-up; el Principio VIII se sostiene por el two-step.

---

## Phase 4: User Story 1 — Árbol limpio: cero referencia (Priority: P1) 🎯 MVP

**Goal**: no queda ninguna referencia al device flow / node-oidc-provider en código/config/docs activos; el
stack levanta sin el AS; la suite pasa.

**Independent Test**: grep de `contracts/inventario-retiro.md` sobre el ámbito activo ⇒ **0** coincidencias;
`docker compose config` sin `pago-stepup-as`; `pytest -q` verde.

- [X] T018 [P] [US1] Eliminar `src/mcp_cuentas/clients/autorizacion_stepup.py` (Protocolo + Http + Fake del Device Grant) — ya sin importadores tras Phase 2 (INV-029-10).
- [X] T019 [P] [US1] Eliminar `src/mcp_cuentas/binding.py` (`binding_coincide`) — único consumidor era `confirmar_pago` (research.md D2).
- [X] T020 [P] [US1] Eliminar `src/agent/autorizacion/interaccion_stepup.py` (interacción de enlace/polling del cliente); limpiar el `__init__`/paquete `src/agent/autorizacion/` si queda vacío.
- [X] T021 [P] [US1] Eliminar `src/shared/seguridad/url_allowlist.py` (`validar_url_autorizacion`) y `derivar_hash_beneficiario` de `src/shared/identificadores.py` — sin uso productivo tras Phase 2 (research.md D2).
- [X] T022 [P] [US1] Eliminar los tests exclusivos del step-up: `tests/integration/test_pago_stepup.py`, `tests/integration/test_sec015_binding.py`, `tests/integration/test_025_identidad_autorizador.py`, `tests/contract/test_cliente_autorizacion.py`, `tests/unit/test_binding_pago.py`, `tests/unit/test_url_allowlist.py`.
- [X] T023 [US1] Purgar `src/shared/config.py`: eliminar `pago_as_url`, `pago_as_verify_tls` y su lectura de entorno (`MANUBANK_PAGO_AS_URL`/`MANUBANK_PAGO_AS_VERIFY_TLS`); eliminar la allowlist/`dominios_pago` si quedó sin uso (data-model.md §5).
- [X] T024 [US1] Purgar `docker-compose.yml`: eliminar el servicio `pago-stepup-as` (build, env `MANUBANK_STEPUP_*`, `ports: 9005`, alias `auth.manubank.test`), el `depends_on: pago-stepup-as` y el bloque env `MANUBANK_PAGO_AS_*` de `mcp-cuentas` (mantener `mcp-cuentas` sin `ports`) (research.md D4, INV-029-11).
- [X] T025 [P] [US1] Purgar `.env.example`: eliminar los bloques `MANUBANK_PAGO_AS_*` y `MANUBANK_STEPUP_OIDC_*` (y `MANUBANK_PAGO_DOMINIOS_PERMITIDOS` si la allowlist se retiró).
- [X] T026 [P] [US1] Eliminar el cliente `stepup-as` de `keycloak/realms/manubank-realm.json` (clientId, secret, redirectUris); dejar intacto el resto del realm (INV-029-12).
- [X] T027 [P] [US1] Modificar `tests/contract/test_gateway_config.py`: quitar la aserción "`pago-stepup-as` no es target del gateway" (el servicio ya no existe).
- [X] T028 [P] [US1] Modificar `tests/contract/test_keycloak_realm.py`: quitar las aserciones del cliente `stepup-as`.
- [X] T029 [US1] Verificar cero referencia (INV-029-10): correr el grep de `quickstart.md §1` sobre `src/ tests/ docker-compose.yml keycloak/ .env.example README.md CLAUDE.md WARNING.MD` ⇒ **0** coincidencias; confirmar que los archivos de T018–T021 ya no existen (depende de T018–T028).
- [X] T030 [US1] Verificar compose/realm y suite (INV-029-11/12/13): `docker compose config >/dev/null` sin referencias colgantes y sin `pago-stepup-as`; `grep -c '"stepup-as"' keycloak/realms/manubank-realm.json` ⇒ 0; `.venv/bin/python -m pytest -q` verde; `.venv/bin/ruff check src tests` sin imports colgantes (depende de T029).

**Checkpoint**: MVP — tree limpio, stack levanta sin el AS, suite verde.

---

## Phase 5: User Story 3 — La regresión queda registrada (Priority: P2)

**Goal**: la pérdida de autorización fuerte queda documentada como brecha; los specs del mecanismo retirado
quedan marcados *Retirado*.

**Independent Test**: `WARNING.MD` tiene la nueva `SEC-NNN` + SEC-015/016/018/013 actualizadas; `specs/024`,
`specs/025` en **Status**: *Retirado*.

- [X] T031 [US3] Registrar en `WARNING.MD` la brecha nueva `SEC-NNN` (severidad **Alta**): el pago ya no exige autorización fuerte out-of-band ni verifica binding/identidad del autorizador; remediación = re-introducir un step-up **sin** device-grant/node-oidc-provider en una feature futura (research.md D6, spec FR-008).
- [X] T032 [US3] Actualizar las fichas afectadas en `WARNING.MD`: **SEC-015** y **SEC-016** → reabiertas/regresadas por `029`; **SEC-018** → desaparece con el AS eliminado; la parte **Device-Grant+RAR** de **SEC-013** → ya no aplica (AS retirado) (spec Dependencies).
- [X] T033 [P] [US3] Marcar `specs/024-pago-device-grant-real/spec.md` y `specs/025-federacion-keycloak-stepup/spec.md` con **Status**: *Retirado por 029* (INV-029-14; única ubicación donde los términos pueden seguir apareciendo).
- [X] T034 [US3] Actualizar `specs/README.md`: fila nueva de `029`; filas de `024`/`025` → *Retirado por 029*; anotar en `019`/`020` que su parte de step-up fue retirada por `029`.

**Checkpoint**: la brecha está registrada honestamente; la historia (specs) se conserva marcada.

---

## Phase 6: Polish & mantenimiento (cross-cutting)

- [X] T035 Actualizar `CLAUDE.md` con la decisión transversal `[029]`: step-up de pago (Device Grant + node-oidc-provider `pago-stepup-as`) **retirado por completo**; el pago conserva el gate `preparar`/`confirmar` + `payment_id` (VIII) y la reserva/captura del core; se retiran binding/identidad/allowlist/AS; regresión de seguridad registrada (SEC-NNN); alcance solo `mcp-cuentas`.
- [X] T036 [P] Actualizar `README.md`: quitar la sección de puesta en marcha de `pago-stepup-as` (cert/compose/notas) y las menciones a Device Grant / node-oidc-provider en los comandos y en la descripción del flujo de pago.
- [X] T037 Ejecutar la validación completa de `quickstart.md` (§1 cero referencia, §2 compose/realm, §3 suite, §4 pago e2e offline, §5 regresión registrada) y confirmar todos los esperados.

---

## Dependencies & Execution Order

- **Phase 1 (Setup)**: sin dependencias.
- **Phase 2 (Foundational)**: depende de Setup; **BLOQUEA** US1 y US2. T003–T007 son `[P]` (archivos distintos); T008 depende de T003–T007; T009 depende de T004; T010 depende de T008; T011 depende de T008; T012 depende de T008.
- **Phase 3 (US2)**: depende de Phase 2. T013–T016 readaptan tests; T017 depende de T013–T016.
- **Phase 4 (US1)**: depende de Phase 2 (nada importa ya los módulos). Las eliminaciones T018–T022 y las purgas T023–T028 son mayormente `[P]` (archivos distintos); T029 depende de T018–T028; T030 depende de T029. *Nota*: la suite verde de T030 asume la readaptación de tests de US2 (T013–T016) hecha.
- **Phase 5 (US3)**: depende de que el retiro esté hecho (Phase 4) para describir con honestidad el estado.
- **Phase 6 (Polish)**: depende de todo lo anterior; T037 es la verificación final.

### Orden recomendado (secuencial, un solo implementador)

Setup → Foundational (T003–T007 en paralelo, luego T008–T012) → US2 (T013–T017) → US1 (T018–T028 en paralelo, luego T029–T030) → US3 (T031–T034) → Polish (T035–T037).

## Parallel Example: Phase 2 (formas)

```bash
# T003–T007 tocan archivos distintos, sin dependencias entre sí:
T003 models_pago.py (EstadoIntent)   T004 almacen_intents.py (campos)
T005 core_cuentas.py (capturar)      T006 resultado.py (MENSAJES)
T007 auditoria.py (Resultado)
```

## Parallel Example: Phase 4 (borrados y purgas)

```bash
# Eliminaciones/purgas en archivos distintos:
T018 autorizacion_stepup.py   T019 binding.py   T020 interaccion_stepup.py
T021 url_allowlist.py + identificadores.py   T022 tests del step-up
T025 .env.example   T026 realm json   T027 test_gateway_config.py   T028 test_keycloak_realm.py
```

## Implementation Strategy

- **MVP = US1** (árbol limpio + stack levanta + suite verde), que en la práctica requiere Phase 2 + US2 para
  que la suite quede verde. Entregar US1 ya cumple el pedido literal ("no quiero referencia").
- **Incremental**: Foundational → US2 (pago funciona) → US1 (cero referencia) → US3 (regresión registrada) →
  Polish (CLAUDE/README/quickstart).
- **Commit** por tarea o grupo lógico; validar en cada checkpoint.

## Notes

- Es un retiro: la mayor parte del trabajo es **borrar** y **simplificar**, no añadir. El riesgo principal son
  *imports colgantes* y *referencias colgantes en compose/realm* — por eso T029/T030 verifican con grep +
  `docker compose config` + `ruff`.
- No se crean tests nuevos; se eliminan los del step-up y se readaptan los del pago.
- `specs/` es la **única** ubicación donde los términos retirados pueden seguir apareciendo (marcados
  *Retirado*), por diseño (INV-029-14).
