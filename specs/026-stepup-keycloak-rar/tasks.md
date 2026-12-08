---
description: "Task list — 026 Step-up con RAR nativo en Keycloak (extensión Java) y retiro del AS node"
---

# Tasks: Step-up con RAR nativo en Keycloak (extensión Java) y retiro del AS node

**Input**: Design documents from `/specs/026-stepup-keycloak-rar/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/rar-token.md, quickstart.md

**Tests**: lo verificable **offline** (binding + identidad + aislamiento + `iss`) ya está cubierto por el
**fake** (tests de `020`/`024`/`025`), porque `binding.py` y el match **no cambian**. La extensión Java y el
Device Grant real se validan **en vivo** (quickstart), no por test automatizado en este repo.

**Organización**: por user story. Grueso = **extensión Java de Keycloak + imagen custom** (scaffold) + retiro
de node + cableado del MCP.

> ⚠️ **No verificable aquí**: la extensión Java (build Maven + `kc.sh build`), el Device Grant real, el
> navegador y el agente. Esas tareas quedan **DIFERIDAS** a una corrida real. La captura del
> `authorization_details` en el device endpoint es el **mayor riesgo** (research R1).

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T001 [P] Esqueleto `keycloak-rar-extension/`: `pom.xml` (Keycloak server-spi 26.8, Java 17), `.gitignore` (`target/`), `README.md` (build + riesgos, scaffold no validado).
- [X] T002 [P] `keycloak/tls/`: script/instrucciones del cert self-signed `*.manubank.test` para Keycloak (browser), y `.env.example` con `MANUBANK_PAGO_AS_URL`/`MANUBANK_PAGO_AS_CLIENT_ID`/`MANUBANK_PAGO_AS_VERIFY_TLS` + `/etc/hosts sso.manubank.test`.

---

## Phase 2: Foundational (extensión + imagen custom) — BLOQUEA el step-up vivo

> Scaffold Java; **pendiente de compilar/validar** contra Keycloak real (research R1).

- [X] T003 `keycloak-rar-extension/.../PaymentAuthorizationDetailsMapper.java`: protocol mapper OIDC que emite el claim `authorization_details` en el access token con la forma de `data-model.md` §1 (`type`=payment_initiation, `paymentId`, `instructedAmount{amount,currency}`, `creditorAccount{masked}`, `creditorAccountHash`).
- [X] T004 `keycloak-rar-extension/.../DeviceRarCapture.java` **(RIESGO R1)**: captura/preserva el `authorization_details` que el device endpoint de Keycloak descarta y lo asocia al `device_code`/sesión para que T003 lo lea. Documentar el mecanismo elegido y sus límites.
- [X] T005 `keycloak-rar-extension/src/main/resources/META-INF/services/…`: registro de los providers (mapper + captura).
- [X] T006 `keycloak/docker/Dockerfile`: imagen custom — build del JAR → `providers/` → `kc.sh build`; TLS self-signed `*.manubank.test`.

---

## Phase 3: User Story 1 — Autorizar en Keycloak con token que prueba el pago (P1)

- [X] T007 [US1] `keycloak/realms/manubank-realm.json`: cliente device **`stepup-device`** (`publicClient: true`, `oauth2.device.authorization.grant.enabled`) con el mapper `payment-authorization-details` asignado — ver `data-model.md` §2 (`stepup-device.clientId`, `.publicClient`, `.attributes`). **Quitar** el cliente `stepup-as`.
- [X] T008 [US1] `src/shared/config.py` + `src/mcp_cuentas/server.py`: `MANUBANK_PAGO_AS_CLIENT_ID` (`data-model.md` §3) y pasar `client_id=_config.pago_as_client_id` a `AutorizacionStepUpHttp` (cableado, no lógica).
- [X] T009 [US1] `docker-compose.yml`: `keycloak` build custom + TLS + hostname browser (`sso.manubank.test`); `mcp-cuentas` `MANUBANK_PAGO_AS_URL`→Keycloak + `MANUBANK_PAGO_AS_CLIENT_ID=stepup-device` + `MANUBANK_PAGO_AS_VERIFY_TLS=false`; confirmar `KC_HOSTNAME: http://keycloak:8080` **sin cambios** (INV-026-4).
- [ ] T010 [US1] **DIFERIDO (vivo)** `quickstart.md` B.1/B.2: build de la imagen, device grant directo (el token lleva `authorization_details`), y transferencia → captura. **Primer punto de verdad del riesgo R1.**

**Checkpoint**: Keycloak emite el token con el detalle y el banco captura.

---

## Phase 4: User Story 2 — Binding + identidad ligados (P1)

- [X] T011 [US2] Reafirmar **sin cambios de código** que `binding.py` + el match de `sub` (`confirmar_pago.identidad_autorizador_coincide`, `025`) verifican qué/quién antes de capturar; los tests existentes (`tests/unit/test_binding_pago.py`, `tests/integration/test_025_identidad_autorizador.py`) cubren INV-026-2/3 con el fake. Ejecutarlos verdes.
- [ ] T012 [US2] **DIFERIDO (vivo)** `quickstart.md` B.3: autorizar con el dueño ⇒ captura; con otra identidad ⇒ `pago_no_autorizado`.

---

## Phase 5: User Story 3 — Un solo AS: retirar node (P2)

- [X] T013 [US3] **Eliminar** `pago-stepup-as/` por completo (servicio, `server.js`, `federacion.js`, `Dockerfile`, `tls/`, `package.json`, README).
- [X] T014 [US3] `docker-compose.yml`: quitar el servicio `pago-stepup-as` y su `depends_on` en `mcp-cuentas`; quitar vars `MANUBANK_STEPUP_*` del AS node.
- [X] T015 [US3] Check estructural (INV-026-5/6): `test ! -d pago-stepup-as`, `grep -L stepup-as` en el realm, `grep` `pago-stepup-as` ausente del compose/gateway; `mcp-cuentas` sin `ports`; suite offline verde (INV-026-7).

---

## Phase 6: Polish & Cross-Cutting

- [X] T016 [P] `WARNING.MD`: **SEC-018** → **cerrada/eliminada** (se va el AS node); **SEC-013** → cerrada la parte Device-Grant+RAR con la extensión real (OBO-preview sigue); nota de riesgo: extensión no validada aquí.
- [X] T017 [P] Lint Python: `.venv/bin/ruff check src tests` + `.venv/bin/black --check src tests`.
- [X] T018 Actualizar `CLAUDE.md` con la decisión transversal `[026]`: step-up con RAR nativo en Keycloak vía extensión Java (imagen custom); se elimina `pago-stepup-as`; se reutilizan `binding.py`/`AutorizacionStepUpHttp`; `iss` central intacto; cierra Device-Grant+RAR de SEC-013; SEC-018 eliminada.

---

## Dependencies & Execution Order

- Setup (T001–T002) → Foundational (T003–T006, extensión+imagen) **BLOQUEA** US1.
- US1 (T007–T010): realm + cableado + verificación viva (diferida).
- US2 (T011–T012): reafirmar binding/identidad (offline verde) + vivo (diferido).
- US3 (T013–T015): retiro de node (verificable aquí).
- Polish (T016–T018).

### Verificable aquí vs. diferido

- **Verificable aquí**: T001–T003, T005 (archivos), T007–T009 (realm/config/compose), T011, T013–T018 (retiro de node, tests offline, docs, lint) + `docker compose config`.
- **Diferido (corrida real)**: T004 (captura RAR, el riesgo), T006 (build imagen), T010, T012 (device grant vivo).

---

## Parallel Example: Setup / Polish

```bash
Task: "pom.xml + README de keycloak-rar-extension"      # T001
Task: ".env.example + cert TLS de Keycloak"             # T002
Task: "WARNING.MD SEC-018/SEC-013"                       # T016
Task: "ruff + black"                                     # T017
```

---

## Notes

- `binding.py`, `AutorizacionStepUpHttp`, tools, system prompt y el **`iss` central** no cambian.
- El AS **fake** se conserva para pruebas offline.
- **SEC-018 se elimina** (se va el node); **SEC-013** cierra su parte Device-Grant+RAR; la OBO-preview sigue.
- La extensión Java es un **scaffold no validado**; T004/T010 revelarán los ajustes (research R1).
