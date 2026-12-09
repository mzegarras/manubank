---
description: "Task list — 030 Autorización fuerte del pago (Auth Code + PAR + PKCE sobre Keycloak, banco como cliente)"
---

# Tasks: Autorización fuerte del pago por enlace (banco como cliente OAuth)

**Input**: Design documents from `/specs/030-pago-stepup-authcode-par/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: se incluyen (la verificación de las US es offline con dobles; Principio IX). La integración **viva**
(Keycloak real + navegador) se difiere al quickstart (como `024`/`025`); la suite queda **verde sin red** con un
**AS fake** en el core.

**Organización**: por user story. La **máquina OAuth del banco** (core cliente + endpoints + reserva + MCP
pollable + interacción del agente + infra) es **Foundational**: US1 (camino feliz) y US2 (negativas) comparten
esa máquina.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: archivos distintos, sin dependencias pendientes.
- **[Story]**: US1 (pago completo), US2 (solo ese pago/dueño), US3 (frontera), US4 (idempotencia/robustez).

---

## Phase 1: Setup

- [X] T001 Correr la suite actual como línea base verde: `.venv/bin/python -m pytest -q` (registrar que pasa).
- [X] T002 [P] Añadir config en `src/shared/config.py`: `pago_borde_url`, `pago_dominios_permitidos`, `pago_poll_seg`, `pago_poll_max_seg`, y la config del cliente OIDC del core (URL backchannel de Keycloak, `client_id`, ruta de la clave privada del `private_key_jwt`, `redirect_uri` del borde, `acr_exigido`, TTL de la solicitud) (data-model.md §5).
- [X] T003 [P] Añadir las variables nuevas a `.env.example` (`MANUBANK_PAGO_BORDE_URL`, dominios, poll, y las claves/URLs del cliente OIDC del core), con comentarios `[030]`.

**Checkpoint**: línea base verde; config declarada.

---

## Phase 2: Foundational (máquina OAuth del banco — BLOQUEA US1/US2)

> Orden: reserva (schema/repo) → cliente OIDC + AS fake → servicio (iniciar/vuelta/estado) → server del core →
> MCP pollable → agente → infra (borde/nginx/realm/compose).

### Core: reserva + cliente OIDC + servicio + server

- [X] T004 Añadir columnas de correlación OAuth a `reservas` en `src/core_cuentas/db.py`: `state`, `code_verifier`, `state_usado`, `acr_exigido`, `autorizador_sub`, `auth_expira_en` (data-model.md §1).
- [X] T005 En `src/core_cuentas/repositorio.py`: persistir/leer la correlación (`fijar_autorizacion`, `marcar_state_usado`, `borrar_correlacion`, `obtener_por_state`) y un `autorizar_y_capturar` atómico (extiende `capturar_tx`: marca autorizador_sub, revalida fondos, debita, folio, `capturada`) (data-model.md §1 `reservas.state`/`reservas.code_verifier`/`reservas.state_usado`/`reservas.autorizador_sub`, §2).
- [X] T006 [P] Crear `src/core_cuentas/cliente_oidc.py`: Protocolo `ClienteOIDC` + `ClienteOIDCHttp` (PAR RFC 9126, canje `/token`, autenticación `private_key_jwt` RFC 7523, verificación offline del token con JWKS/`iss`/`aud`/`exp` RFC 9068) + `ClienteOIDCFake` (emite tokens de prueba con `sub`/`acr`/`iss` controlables, sin red; research.md D7).
- [X] T007 En `src/core_cuentas/servicio.py`: `iniciar_autorizacion(sub, payment_id)` — valida reserva (`registrada`, del dueño, no vencida), genera `state`+`code_verifier`+`code_challenge`, los guarda (T005), hace PAR (T006) y devuelve `{authorize_url, importe, moneda, beneficiario_masked}` (contracts/core-autorizacion.md; data-model.md §1 `reservas.state`/`reservas.code_verifier`/`reservas.auth_expira_en`).
- [X] T008 En `src/core_cuentas/servicio.py`: `procesar_vuelta(code, state, iss)` — orden fail-closed: resolver `state` (existe/vigente/no usado→usado), verificar `iss` (RFC 9207), canjear `code` (`code_verifier`+private_key_jwt), verificar token offline, binding (reserva ligada por `state` intacta), `sub`==dueño (`025`), `acr`≥`acr_exigido`; si todo ✓ `autorizar_y_capturar` atómico; cualquier fallo ⇒ reserva `cerrada`; borra `state`/`code_verifier` (contracts/core-autorizacion.md; INV-030-1/2/4/10/11; data-model.md §1 `reservas.state_usado`/`reservas.autorizador_sub`).
- [X] T009 En `src/core_cuentas/servicio.py`: `estado_reserva(sub, payment_id)` → `{estado, folio?}` del dueño; ajena/inexistente indistinguible (INV-030-12).
- [X] T010 En `src/core_cuentas/server.py`: `POST /cuentas/pagos/reservas/{payment_id}/autorizacion`, `POST /cuentas/pagos/autorizacion/vuelta`, `GET /cuentas/pagos/reservas/{payment_id}`; cada uno resource-server (verifica `aud`+scope del llamante antes de la lógica); mapea errores a HTTP (depende de T007–T009).

### MCP de cuentas: pollable de nuevo

- [X] T011 [P] En `src/mcp_cuentas/models_pago.py`: `EstadoIntent` recupera `autorizando` (data-model.md §3 `EstadoIntent.autorizando`).
- [X] T012 [P] En `src/shared/resultado.py`: `MENSAJES["pagos"]` recupera `requiere_autorizacion`, `pago_pendiente`, `pago_rechazado` (data-model.md §4).
- [X] T013 [P] En `src/shared/auditoria.py`: `Resultado` recupera `pago_rechazado` (data-model.md §4; sin PII).
- [X] T014 En `src/mcp_cuentas/clients/core_cuentas.py`: `estado_reserva(payment_id)` en Protocolo + Http (GET `/cuentas/pagos/reservas/{payment_id}`) + Fake **pollable** (estado programable) (contracts/core-autorizacion.md, INV-030-12).
- [X] T015 Reescribir `src/mcp_cuentas/handlers/confirmar_pago.py` a **pollable**: `pendiente`⇒`autorizando`+`requiere_autorizacion` con `url={pago_borde_url}/pagar/{payment_id}`; `autorizando`⇒`estado_reserva`: `registrada`⇒`pago_pendiente`, `capturada`⇒`pago_realizado`+folio, `cerrada`⇒`pago_rechazado`, `expirada`/vencido⇒`pago_expirado`; core caído⇒`error_origen` (contracts/confirmar-pago-estados.md, INV-030-13/16; depende de T011/T014).
- [X] T016 En `src/mcp_cuentas/server.py`: `confirmar_pago_tool` devuelve `url`/`dominio`/`mensaje` en `requiere_autorizacion`; actualizar el docstring (fuente de verdad del contrato, Principio II) a los estados pollable (depende de T015).

### Agente: interacción revivida

- [X] T017 [P] Crear `src/shared/seguridad/url_allowlist.py`: `validar_url_autorizacion(url, dominios)` (HTTPS + allowlist, fail-closed con allowlist vacía).
- [X] T018 [P] Crear `src/agent/autorizacion/interaccion_stepup.py`: `conducir_autorizacion(invocar, dominios, poll_seg, poll_max_seg, io)` — intercepta `requiere_autorizacion`, valida (T017), imprime el enlace (el modelo no lo recibe), hace *polling* hasta terminal; `InteraccionIO` inyectable (INV-030-5/14).
- [X] T019 En `src/agent/tools/confirmar_pago.py`: componer `construir_tool_mcp` con `conducir_autorizacion` (deja de ser routing puro); ajustar el registro en `src/agent/app.py` (pasa `config`/`io`) (depende de T017/T018).

### Infra (scaffold; integración viva diferida al quickstart)

- [X] T020 [P] Crear `pagos-borde/server.py` (FastAPI, fino, sin secretos): `GET /pagar/{payment_id}` (llama al core `autorizacion`, renderiza la página del banco con importe+beneficiario enmascarado, redirige a Keycloak) y `GET /callback` (reenvía `code`/`state`/`iss` al core `vuelta`, muestra el resultado) (contracts/borde-endpoints.md, INV-030-8).
- [X] T021 [P] Crear `pagos-borde/nginx/nginx.conf` (reverse proxy, TLS, **exactamente** `/pagar/{id}` y `/callback`, resto 404) + `pagos-borde/nginx/tls/gen-cert.sh` (cert self-signed `pagos.manubank.test`) (INV-030-7).
- [X] T022 [P] Crear `pagos-borde/docker/Dockerfile` (build context raíz; comparte `src/shared` si aplica).
- [X] T023 En `keycloak/realms/manubank-realm.json`: cliente nuevo del core-como-cliente OAuth (confidential, `standardFlowEnabled`, PAR requerido, PKCE requerido, autenticación `private_key_jwt`/Signed JWT, `redirectUris`=`https://pagos.manubank.test/callback`, config `acr`).
- [X] T024 En `docker-compose.yml`: añadir `pagos-borde` + su `nginx` (TLS, puerto de host; redes `manubank-borde` + `manubank-core`; **NO** target del gateway); `core-cuentas` alcanzable por el borde; `mcp-cuentas` **sin** `ports`; Keycloak front/backchannel (navegador `:8081`, core `keycloak:8080`).

**Checkpoint**: la máquina OAuth del banco existe; el MCP es pollable; el agente intercepta el enlace; infra scaffold.

---

## Phase 3: User Story 1 — El pago se completa desde el enlace (Priority: P1)

**Goal**: preparar → confirmar → (vuelta verificada) → captura; el agente informa el folio, sin exponer el enlace al modelo.

**Independent Test**: con el AS fake (token del dueño, `acr` fuerte, `iss` esperado), la vuelta autoriza+captura y `confirmar_pago` llega a `pago_realizado` con folio.

- [X] T025 [US1] `tests/unit/test_core_autorizacion.py`: con `ClienteOIDCFake`, `iniciar_autorizacion`⇒authorize_url+detalle; `procesar_vuelta` (token dueño, `acr` fuerte, `iss` ok)⇒autoriza+captura (folio, débito, `capturada`) (INV-030-1/3).
- [X] T026 [P] [US1] `tests/contract/test_mcp_pagos.py`: pollable feliz — 1.ª `confirmar_pago`⇒`requiere_autorizacion`+`url`; con reserva `registrada`⇒`pago_pendiente`; con `capturada`⇒`pago_realizado`+folio (core fake pollable) (INV-030-13).
- [X] T027 [P] [US1] `tests/contract/test_agent_tool_pagos.py`: el wrapper intercepta `requiere_autorizacion`, valida HTTPS+allowlist, hace poll y el resultado terminal **no** lleva `url` (INV-030-14).
- [X] T028 [P] [US1] `tests/contract/test_borde_pagos.py`: `/pagar` relaya a `autorizacion` y muestra el detalle enmascarado; `/callback` relaya a `vuelta` y muestra el resultado (borde con core doble) (INV-030-8).

**Checkpoint**: pago end-to-end offline verde.

---

## Phase 4: User Story 2 — Solo ese pago y solo el dueño (Priority: P1)

**Goal**: binding + identidad + `acr` + `iss` + un-solo-uso; cualquier desviación ⇒ no captura.

**Independent Test**: variar cada condición en la vuelta ⇒ `rechazado`, sin débito.

- [X] T029 [US2] `tests/unit/test_core_autorizacion.py` (negativas) + `tests/integration/test_sec015_binding.py` (recreado para 030): `state` reusado, `iss` ajeno, `sub` ajeno, `acr` por debajo del exigido, y reserva ligada alterada ⇒ **no captura** + reserva `cerrada` (INV-030-1/2).
- [X] T030 [P] [US2] `tests/integration/test_030_identidad_autorizador.py`: `sub` del token ≠ dueño ⇒ `rechazado`, sin capturar (fail-closed, `025`).

**Checkpoint**: todas las negativas rechazan sin cobro.

---

## Phase 5: User Story 3 — La frontera de confianza no cambia (Priority: P2)

**Goal**: MCP sin puerto; borde no target del gateway y solo alcanza al core; enlace fuera del modelo; 2 endpoints públicos.

**Independent Test**: inspección de compose/red + contrato del borde + ausencia de URL en auditoría/modelo.

- [X] T031 [P] [US3] `tests/contract/test_gateway_config.py`: el borde **no** es target del gateway; `mcp-cuentas` sin `ports`.
- [X] T032 [P] [US3] `tests/contract/test_borde_pagos.py`: nginx expone **exactamente 2** rutas públicas; otra ruta ⇒ 404 (INV-030-7). Auditoría de `confirmar_pago`/core **sin** enlace/importe/beneficiario/token/`state` (Principio XI).

**Checkpoint**: frontera verificada.

---

## Phase 6: User Story 4 — Idempotencia y robustez (Priority: P3)

**Goal**: replay ⇒ mismo folio; caídas ⇒ error genérico sin cobro parcial.

- [X] T033 [US4] `tests/unit/test_core_autorizacion.py` + `tests/contract/test_mcp_pagos.py`: segunda `vuelta` con el mismo `state` ⇒ no re-autoriza; repetir `confirmar_pago` tras `capturada` ⇒ **mismo folio** (INV-030-3/15); core caído ⇒ `error_origen`, sin cobro parcial.

**Checkpoint**: robustez verificada.

---

## Phase 7: Polish & mantenimiento

- [X] T034 `WARNING.MD`: **cerrar SEC-019** (vuelve el 2.º factor) y **re-cerrar SEC-015** (binding del lado del banco); registrar **SEC-020** (borde + nginx + TLS self-signed + clave del `private_key_jwt`) y **SEC-021** (`acr`/MFA residual + el AS no atestigua importe/beneficiario).
- [X] T035 Actualizar `CLAUDE.md` con la decisión transversal `[030]`: Auth Code + PAR + PKCE sobre **Keycloak**, **banco como cliente OAuth**, **borde fino + nginx** (2 rutas), **binding del lado del banco** (`state`↔reserva, sin RAR), identidad por `sub` del mismo realm, `acr` verificado, `confirmar_pago` pollable, MCP sin puerto; cierra SEC-019/re-cierra SEC-015; abre SEC-020/021.
- [X] T036 [P] Actualizar `specs/README.md` (fila de `030`; anotar en `029` que `030` remedia SEC-019) y `README.md` (comandos de ejecución/prueba del pago con enlace + prerrequisitos del borde).
- [X] T037 Validación final: `.venv/bin/python -m pytest -q` verde, `ruff`/`black` limpios, y la verificación offline de `quickstart.md` (§1–§3, §5); confirmar la no-regresión de la limpieza de `029` (§3).

---

## Dependencies & Execution Order

- **Setup (Phase 1)**: sin dependencias.
- **Foundational (Phase 2)**: depende de Setup; **BLOQUEA** US1–US4. Orden interno: T004→T005; T006 `[P]`; T007/T008/T009 dependen de T005/T006; T010 depende de T007–T009; T011/T012/T013 `[P]`; T014→T015→T016; T017/T018 `[P]`→T019; T020/T021/T022 `[P]`; T023; T024.
- **US1 (Phase 3)**: depende de Phase 2. T025 primero; T026/T027/T028 `[P]`.
- **US2 (Phase 4)**: depende de Phase 2 (y del AS fake de T006/T025).
- **US3 (Phase 5)**: depende de T024 (compose) y T020/T021 (borde).
- **US4 (Phase 6)**: depende de Phase 2.
- **Polish (Phase 7)**: depende de todo; T037 es la verificación final.

### Orden recomendado (un implementador)

Setup → Foundational (T004–T024) → US1 (T025–T028) → US2 (T029–T030) → US3 (T031–T032) → US4 (T033) → Polish (T034–T037).

## Parallel Example: Phase 2 (formas y archivos nuevos)

```bash
T006 cliente_oidc.py   T011 models_pago.py   T012 resultado.py   T013 auditoria.py
T017 url_allowlist.py  T018 interaccion_stepup.py
T020 pagos-borde/server.py   T021 nginx.conf/gen-cert   T022 Dockerfile
```

## Implementation Strategy

- **MVP = US1 sobre la máquina OAuth** (Foundational + US1): prueba el pago fuerte end-to-end **offline** con el
  AS fake. Entrega el cierre de SEC-019 a nivel de diseño+offline.
- **Integración viva diferida** (como `024`/`025`): el cliente Keycloak real (PAR/private_key_jwt/acr), el nginx
  TLS y el navegador se validan por `quickstart.md`; el scaffold (T020–T024) puede requerir ajustes en la 1.ª
  corrida viva (puntos de riesgo: PAR, private_key_jwt, split front/backchannel del login).
- **Commit** por fase/checkpoint; mantener la suite verde y la limpieza de `029` (sin device flow / node-oidc).

## Notes

- La suite queda **verde sin red** con el **AS fake** del core; las negativas (US2) se prueban con tokens de
  prueba (`sub`/`acr`/`iss` controlables), no en vivo (SEC-021).
- No reaparece ninguna referencia a device flow / node-oidc-provider (SC-006): el canal es auth-code sobre
  Keycloak.
