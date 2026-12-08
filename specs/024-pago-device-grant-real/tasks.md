---
description: "Task list — 024 Device Grant + RAR reales para el step-up de pago (AS node-oidc-provider)"
---

# Tasks: Autorización fuerte de pago con Device Grant + RAR reales (AS de step-up dedicado)

**Input**: Design documents from `/specs/024-pago-device-grant-real/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/as-stepup.md, quickstart.md

**Tests**: SÍ. Lo verificable **offline** (binding con token estilo AS real, aislamiento estructural, suite
verde con el fake) se cubre por prueba; el flujo Device-Grant **vivo** se valida por quickstart (no eval).

**Organización**: por user story. El grueso es un **servicio Node nuevo** (AS de step-up) + cableado; el
código Python existente (`binding.py`, `AutorizacionStepUpHttp`, tools) se **reutiliza sin cambios**.

> ⚠️ **No verificable en este entorno**: el servicio Node (build/run), el navegador, Keycloak vivo y el
> agente (sin `ANTHROPIC_API_KEY`). Esas tareas quedan **DIFERIDAS** a una corrida real del usuario.

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T001 [P] Esqueleto del servicio en `pago-stepup-as/`: `package.json` (pin de `oidc-provider`), `.gitignore`/`.dockerignore` Node (`node_modules/`, `*.log`, `.env*`).
- [X] T002 [P] `.env.example`: añadir `MANUBANK_PAGO_AS_URL=https://auth.manubank.test` + recordatorio `/etc/hosts 127.0.0.1 auth.manubank.test` (y nota de cert self-signed, SEC-018).

---

## Phase 2: Foundational (el AS de step-up) — BLOQUEA las historias vivas

> Scaffold funcional best-effort; **pendiente de validar** contra la versión real de `oidc-provider`.

- [X] T003 `pago-stepup-as/server.js`: provider con `issuer=https://auth.manubank.test`, **routes estilo Keycloak** (`device_authorization=/protocol/openid-connect/auth/device`, `token=/protocol/openid-connect/token`), `features.deviceFlow` on, access token **JWT** (ver `data-model.md` §3).
- [X] T004 `pago-stepup-as/` RAR: `features.richAuthorizationRequests` con tipo **`payment_initiation`** que valide y **refleje en el token** `paymentId` + `instructedAmount{amount,currency}` + `creditorAccount{masked}` + `creditorAccountHash` (forma exacta de `data-model.md` §2 / `contracts/as-stepup.md`).
- [X] T005 Cliente + usuario: cliente público device-grant cuyo `client_id` = el que envía `AutorizacionStepUpHttp` (`MANUBANK_OIDC_CLIENT_ID`); usuario demo mínimo.
- [X] T006 `pago-stepup-as/interactions/`: vistas de **login** + **consentimiento** que muestran importe + beneficiario **enmascarado** del `authorization_details` antes de aprobar (FR-003).
- [X] T007 TLS + imagen: cert **self-signed** para `*.manubank.test` (`tls/`), HTTPS en el provider, `docker/Dockerfile` (build context propio).

---

## Phase 3: User Story 1 — Autorización real y captura (P1)

- [X] T008 [US1] `docker-compose.yml`: servicio `pago-stepup-as` en `manubank-interna` + **puerto de host** (TLS), `extra_hosts`/alias para que `auth.manubank.test` resuelva en la red del MCP (research D3); **NO** target del gateway.
- [X] T009 [US1] `docker-compose.yml`: `mcp-cuentas` gana `MANUBANK_PAGO_AS_URL: https://auth.manubank.test` (activa `AutorizacionStepUpHttp`); confirmar `agent` con `MANUBANK_PAGO_DOMINIOS_PERMITIDOS=manubank.test`.
- [ ] T010 [US1] **(si aplica)** confianza TLS del polling del MCP ante cert self-signed (`AutorizacionStepUpHttp`/httpx): montar/confiar el CA del demo **sin** cambiar la lógica (research riesgo 2). Documentar si se decide `verify` configurable.
- [ ] T011 [US1] **DIFERIDO (vivo)** Ejecutar `quickstart.md` B.1/B.2: autorizar en navegador ⇒ captura (`pago_realizado`, folio durable); rechazar/expirar ⇒ sin débito. Requiere stack + `ANTHROPIC_API_KEY`.

**Checkpoint**: una transferencia se autoriza de verdad y se captura.

---

## Phase 4: User Story 2 — Binding ligado al pago (P1)

- [X] T012 [P] [US2] Prueba de contrato INV-024-3 en `tests/contract/test_mcp_pagos.py`: con el fake parametrizado para emitir un `authorization_details` **no coincidente** (otro paymentId/importe/beneficiario) ⇒ `confirmar_pago` devuelve `pago_no_autorizado` sin capturar. Reutiliza `binding.py` sin tocarlo.
- [X] T013 [P] [US2] Prueba unitaria INV-024-2 en `tests/unit/test_binding_pago.py`: un token con el `authorization_details` **en la forma que emite el AS real** (JWT con el objeto de `data-model.md` §2) ⇒ `binding_coincide` True; variantes alteradas ⇒ False.

**Checkpoint**: el binding fail-closed está probado offline con la forma de token del AS real.

---

## Phase 5: User Story 3 — Sin fake/preview; offline intacto (P2)

- [X] T014 [P] [US3] INV-024-6 (aislamiento) en `tests/` o check estructural: el AS **no** aparece como target en `gateway/agentgateway/config.yaml` y `mcp-cuentas` no declara `ports`.
- [X] T015 [US3] INV-024-7: `.venv/bin/python -m pytest -q` verde sin red (AS **fake**; `MANUBANK_PAGO_AS_URL` vacío en test).
- [ ] T016 [US3] **DIFERIDO (vivo)** `quickstart.md` B.4/B.5: AS caído ⇒ `error_origen`; AS **no** es target del gateway; MCP sin puerto. Requiere stack.

---

## Phase 6: Polish & Cross-Cutting

- [X] T017 [P] `WARNING.MD`: registrar **SEC-018** (AS de step-up del demo no endurecido: TLS self-signed, login/consentimiento mínimo) y actualizar **SEC-013** (cierre **parcial**: Device-Grant+RAR).
- [X] T018 [P] Lint Python: `.venv/bin/ruff check src tests` + `.venv/bin/black --check src tests` (el Node no entra en ruff/black).
- [X] T019 Actualizar `CLAUDE.md` con la decisión transversal `[024]`: AS de step-up real del borde (node-oidc-provider) con Device Grant + RAR; reutiliza `binding.py`/`AutorizacionStepUpHttp` sin cambios; Keycloak intacto; SEC-013 parcial; SEC-018 nueva.

---

## Dependencies & Execution Order

- Setup (T001–T002) → Foundational (T003–T007, el AS) **BLOQUEA** las historias vivas.
- US1 (T008–T011): compose/wiring + verificación viva (diferida).
- US2 (T012–T013): pruebas offline del binding (verificables aquí).
- US3 (T014–T016): aislamiento + offline (verificables) + vivo (diferido).
- Polish (T017–T019).

### Verificable en este entorno vs. diferido

- **Verificable aquí**: T001, T002, T012, T013, T014, T015, T017, T018, T019 (+ scaffold T003–T009 como archivos, `docker compose config`).
- **Diferido (corrida real)**: T010 (decisión TLS), T011, T016 (flujo vivo con navegador/agente).

---

## Notes

- `binding.py`, `AutorizacionStepUpHttp`, tools, system prompt y el realm de Keycloak **no se tocan**.
- El AS fake se conserva para la suite offline.
- SEC-013 se cierra **parcialmente** (Device-Grant+RAR); la parte OBO-preview queda abierta.
