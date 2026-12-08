---
description: "Task list — 025 Federación del login del AS de step-up a Keycloak (SSO)"
---

# Tasks: Federación del login del AS de step-up a Keycloak (SSO)

**Input**: Design documents from `/specs/025-federacion-keycloak-stepup/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/federacion-stepup.md, quickstart.md

**Tests**: SÍ para lo verificable **offline** (match de `sub` con doble, `iss` intacto, aislamiento); el
brokering OIDC **vivo** se valida por quickstart (no eval).

**Organización**: por user story. Grueso = brokering OIDC en el AS (Node) + cliente del realm; el match de
`sub` es una adición **mínima** en el MCP. `binding.py` y el resto del step-up de `024` no cambian.

> ⚠️ **No verificable aquí**: el servicio Node (build/run), el redirect del navegador a Keycloak y el
> agente (sin `ANTHROPIC_API_KEY`). Esas tareas quedan **DIFERIDAS** a una corrida real.

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T001 [P] `pago-stepup-as/package.json`: añadir dependencia del cliente OIDC (`openid-client`).
- [X] T002 [P] `.env.example`: añadir la config del brokering (`MANUBANK_STEPUP_OIDC_ISSUER`, `_BROWSER_BASE`, `_CLIENT_ID`, `_CLIENT_SECRET`, `_REDIRECT_URI`) y nota de que sustituye al usuario demo local (ver `data-model.md` §3).

---

## Phase 2: Foundational (brokering OIDC) — BLOQUEA las historias vivas

> Scaffold best-effort sobre el de `024`; **pendiente de validar** contra `openid-client`/node-oidc-provider.

- [X] T003 `keycloak/realms/manubank-realm.json`: cliente nuevo **`stepup-as`** (confidential, `standardFlowEnabled: true`, `redirectUris=[https://auth.manubank.test:9005/federacion/callback]`, secreto de prueba) — ver `data-model.md` §1 (`stepup-as.clientId`, `.standardFlowEnabled`, `.redirectUris`, `.secret`). **No** tocar el resto del realm ni `KC_HOSTNAME`.
- [X] T004 `pago-stepup-as/federacion.js` [NUEVO]: cliente OIDC (RP) hacia Keycloak — discovery/token/userinfo por **backchannel** (`keycloak:8080`) y authorization endpoint por **frontchannel** (host browser-reachable, `localhost:8081`) sin cambiar el `iss` (research D3). Devuelve el `sub` del `id_token`.
- [X] T005 `pago-stepup-as/server.js`: la interacción de **login** pasa de form local → iniciar el auth-code con `federacion.js`; ruta de **callback** (`/federacion/callback`) que canjea el code y finaliza con `accountId = sub` (research D1). **Eliminar** el usuario demo local.
- [X] T006 `pago-stepup-as/server.js`: confirmar que `accountId` (= `sub` de Keycloak) se emite como **`sub`** del access token de step-up (ver `data-model.md` §2; INV-025-3).

---

## Phase 3: User Story 1 — Autorizar con identidad real (SSO) (P1)

- [X] T007 [US1] `docker-compose.yml`: `pago-stepup-as` gana la config del brokering (issuer backchannel, browser base, client id/secret, redirect) y queda multi-homeado para alcanzar a Keycloak por backchannel; confirmar que `KC_HOSTNAME: http://keycloak:8080` **no** cambia (INV-025-6).
- [ ] T008 [US1] **DIFERIDO (vivo)** `quickstart.md` B.1: al autorizar, el AS redirige a **Keycloak** (login de `cli-001`); con sesión activa no re-pide login (SSO). Requiere stack + `ANTHROPIC_API_KEY`.

**Checkpoint**: el usuario autoriza con su identidad real de Keycloak; sin usuario local.

---

## Phase 4: User Story 2 — Identidad ligada al dueño del pago (P2)

- [X] T009 [US2] `src/mcp_cuentas/handlers/confirmar_pago.py`: antes de capturar, comparar el **`sub`** del token de step-up con `IntentPago.sub`; si difiere ⇒ `pago_no_autorizado` (sin capturar, fail-closed). Reusar `claims_de_token`; **no** tocar `binding.py`. Ver `data-model.md` §4 / `contracts/federacion-stepup.md` (INV-025-4).
- [X] T010 [P] [US2] Prueba de contrato INV-025-4 en `tests/contract/test_mcp_pagos.py`: con el fake emitiendo un token de `sub` **distinto** al dueño ⇒ `confirmar_pago` devuelve `pago_no_autorizado`; con `sub` igual (y binding OK) ⇒ captura.
- [X] T011 [P] [US2] Prueba unitaria del helper de match (si se extrae a función pura): `sub` igual ⇒ True; distinto/ausente ⇒ False (fail-closed), en `tests/unit/`.

**Checkpoint**: solo el dueño puede autorizar su pago; probado offline.

---

## Phase 5: User Story 3 — Sin usuario local (reduce SEC-018) (P3)

- [X] T012 [P] [US3] Check estructural: `grep` confirma que `pago-stepup-as/server.js` **no** declara `USUARIO_DEMO`/credencial local tras T005 (INV-025-1).
- [X] T013 [US3] INV-025-6/7 offline: `grep "KC_HOSTNAME: http://keycloak:8080" docker-compose.yml` (iss intacto) y suite `pytest -q` verde con el fake; el AS no es target del gateway (reafirma INV-024-6).

---

## Phase 6: Polish & Cross-Cutting

- [X] T014 [P] `WARNING.MD`: **reducir SEC-018** (sin login local; residuos = TLS self-signed + secreto de prueba del cliente `stepup-as`, clase SEC-012).
- [X] T015 [P] Lint Python: `.venv/bin/ruff check src tests` + `.venv/bin/black --check src tests`.
- [X] T016 Actualizar `CLAUDE.md` con la decisión transversal `[025]`: el AS de step-up federa su login a Keycloak (RP OIDC, SSO), elimina el usuario local; el MCP verifica `sub` del autorizador == dueño del pago (`pago_no_autorizado` si no); realm gana `stepup-as`; `iss` central sin cambios; reduce SEC-018.

---

## Dependencies & Execution Order

- Setup (T001–T002) → Foundational (T003–T006, brokering + realm) **BLOQUEA** US1.
- US1 (T007–T008): compose/wiring + verificación viva (diferida).
- US2 (T009–T011): match de `sub` en el MCP + pruebas offline (verificables aquí).
- US3 (T012–T013): sin usuario local + no-regresión (verificables aquí).
- Polish (T014–T016).

### Verificable aquí vs. diferido

- **Verificable aquí**: T001–T003 (archivos/realm), T009, T010, T011, T012, T013, T014, T015, T016 (+ scaffold T004–T007 como archivos, `docker compose config`).
- **Diferido (corrida real)**: T008 (SSO en navegador), brokering vivo y el split host D3.

---

## Parallel Example: User Story 2

```bash
Task: "INV-025-4 (sub distinto ⇒ pago_no_autorizado) en tests/contract/test_mcp_pagos.py"
Task: "match de sub puro (igual/distinto/ausente) en tests/unit/"
```

---

## Notes

- `binding.py`, `AutorizacionStepUpHttp`, tools, system prompt y el **`iss` central** no cambian.
- El AS fake se conserva para pruebas offline.
- SEC-018 se **reduce** (sin usuario local); residuos: TLS self-signed + secreto de prueba (clase SEC-012).
