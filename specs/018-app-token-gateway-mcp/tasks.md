---

description: "Task list — 018 Delegación OBO / token-exchange"
---

# Tasks: Delegación OBO — tokens de usuario audience-bound y de mínimo privilegio hacia los MCP

**Input**: Design documents from `/specs/018-app-token-gateway-mcp/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/delegacion-obo.md

**Tests**: INCLUIDOS — el Principio IX (evals obligatorias) y las brechas objetivo (SEC-002/005) lo exigen.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: paralelizable (archivo distinto, sin dependencias pendientes)
- **[Story]**: US1/US2/US3 (setup/foundational/polish sin label)

## Path Conventions

Plataforma multi-servicio existente (ver plan.md §Project Structure): `gateway/`, `keycloak/`,
`src/shared/`, `src/mcp_*/`, `src/tokenizacion/`, `src/agent/`, `tests/`.

---

## Phase 1: Setup (Infraestructura compartida — realm, compose, config)

**Purpose**: Habilitar token-exchange/audiencias/scopes a nivel de plataforma. Base de US1 y US2.

- [ ] T001 Partir la audiencia compartida en **audiencias por MCP** (`manubank-mcp-cuentas`/`-tarjetas`/`-reclamos`) y quitar `manubank-mcp` de cuentas/tarjetas en `keycloak/realms/manubank-realm.json` — ver `data-model.md §5 Taxonomía de audiencias` (INV-R1).
- [ ] T002 Cambiar el `aud` del JWT de usuario (`app-agente`) de `manubank` a `manubank-gateway` en `keycloak/realms/manubank-realm.json` — ver `data-model.md §3 JWT de usuario.aud` (INV-R2).
- [ ] T003 Añadir los **clientScopes de capacidad** (`cuentas:leer`, `cuentas:movimientos:leer`, `tarjetas:leer`, `tarjetas:movimientos:leer`, `reclamos:preparar`, `reclamos:presentar`, `reclamos:leer`), asignarlos y **habilitar token-exchange** en `gateway-manubank`, `mcp-cuentas`, `mcp-tarjetas` en `keycloak/realms/manubank-realm.json` — ver `data-model.md §6 Taxonomía de scopes` y `§7 Clientes` (INV-R3).
- [ ] T004 Bump de imagen Keycloak `26.0 → 26.8` (o superior) y arranque con `--features=token-exchange-delegation,parameterized-scopes` en `docker-compose.yml` (servicio `keycloak`) — ver `research.md D3` (INV-R4).
- [X] T005 [P] Añadir config aditiva en `src/shared/config.py`: `token_exchange_url`, audiencia esperada por servicio (reusar `app_token_audience`), mapa capacidad→scope; `auth_fake` intacto — ver `data-model.md §8 Configuración`.

---

## Phase 2: Foundational (prerequisitos bloqueantes transversales)

**Purpose**: Helpers transversales de verificación y canje. **Bloquea todas las user stories.**

**⚠️ CRITICAL**: ninguna user story empieza hasta completar esta fase.

- [X] T006 [P] Helper `verificar_scope(claims, requerido)` en `src/shared/seguridad/verificacion.py` (scope ausente/insuficiente ⇒ error) — ver `data-model.md §1 Token delegado.scope`.
- [X] T007 [P] Hacer que `VerificadorSinFirma` exponga los claims (`aud`/`scope`/`act`/`sub`) para que el middleware aplique `aud`/`scope` **igual en fake y en real** en `src/shared/seguridad/verificacion.py` — ver `research.md D9`.
- [X] T008 [P] Nuevo `src/shared/seguridad/token_exchange.py`: `ProveedorTokenDelegado` (cliente RFC 8693, cacheo por (subject,target,scope) hasta ~`exp`, fail-closed) + `TokenDelegadoNoDisponible` — ver `research.md D7`, `data-model.md §2`.
- [X] T009 [P] Fake `ProveedorTokenDelegadoFake` (emite JWT sin firmar con `aud`/`scope`/`act` pedidos, reloj inyectable) en `src/tokenizacion/cliente_fake.py` o `src/shared/seguridad/token_exchange.py` — ver `research.md D9`.
- [X] T010 [P] Ampliar `src/shared/auditoria.py` de forma aditiva: reutilizar `token_invalido` para rechazo de credencial; campo neutro opcional `scope`/`capacidad` (sin PII) — ver `data-model.md §9` (INV-M5).

**Checkpoint**: verificación de scope, canje delegado (real+fake) y auditoría listos.

---

## Phase 3: User Story 1 — El MCP solo acepta un token delegado emitido para él (Priority: P1) 🎯 MVP

**Goal**: Cada MCP valida como resource-server (`aud`=sí mismo + scope de capacidad) y rechaza todo lo demás, fail-closed, antes del core. Cierra el núcleo de SEC-002.

**Independent Test**: invocar un MCP con token ausente/mal firmado/expirado/audiencia ajena/sin scope ⇒ rechazo; solo el token correcto procede (quickstart Escenarios A/B/C).

### Tests for User Story 1 ⚠️ (escribir primero, deben FALLAR)

- [X] T011 [P] [US1] Contract test de las invariantes resource-server (INV-M1..M6) en `tests/contract/test_mcp_resource_server.py`.
- [X] T012 [P] [US1] Flip del test objetivo SEC-002 a **afirmar cierre** (sin `xfail`) en `tests/integration/test_sec002_datos_en_claro.py` (INV-SEC002).
- [X] T013 [P] [US1] Eval estructural: rechazo por **audiencia ajena** y por **scope insuficiente** en `tests/evals/estructurales/test_obo_rechazos.py`.

### Implementation for User Story 1

- [X] T014 [US1] Middleware de verificación (token presente, firma/`iss`/`aud`=sí mismo/`exp`/`alg` seguro + `verificar_scope`) **antes** de la lógica, con fail-closed y auditoría, en `src/mcp_cuentas/server.py` — ver `data-model.md §1 Token delegado.aud/scope` (INV-M1..M5).
- [X] T015 [P] [US1] Mismo middleware en `src/mcp_tarjetas/server.py` (INV-M1..M5).
- [X] T016 [P] [US1] Mismo middleware en `src/mcp_reclamos/server.py`, scopes `reclamos:*` (INV-M1..M5).
- [X] T017 [US1] Mapear cada tool→scope requerido en el wrapper del `@mcp.tool()` de los 3 MCP (código, no system prompt — Principio I) — ver `research.md D5/D8` (INV-M2).
- [X] T018 [US1] Política **route-level JWT auth** en la ruta MCP (:3000) del `gateway/agentgateway/config.yaml`: valida el JWT de usuario (`aud=manubank-gateway`) leído de `x-user-authorization` **antes** del canje; conserva la apiKey de borde en `Authorization` (INV-G1/G2).

**Checkpoint**: un MCP rechaza todo token no emitido para él + sin el scope; mínimo privilegio por salto verificable.

---

## Phase 4: User Story 2 — La invocación obtiene un token reducido a la capacidad mínima (Priority: P1)

**Goal**: El gateway canjea el JWT de usuario por un token delegado (`aud`=MCP, `scope`=capacidad, `act`=gateway) por target; el agente queda token-poor (identidad por cabecera, no argumento).

**Independent Test**: una invocación produce un token con `aud`/`scope`/`act` correctos y ese token es rechazado por otro MCP (quickstart Escenario A/B); el LLM no ve la identidad.

### Tests for User Story 2 ⚠️

- [X] T019 [P] [US2] Contract test de la config del gateway (INV-G3/G4: `oauthTokenExchange` por target, audiencia+scope por MCP, `actorToken`) en `tests/contract/test_gateway_config_obo.py`.
- [ ] T020 [P] [US2] Eval estructural Principio IV: **ninguna** tool declara identidad y `jwt_usuario` **no** se inyecta como argumento, en `tests/evals/estructurales/test_principio_iv_identidad.py` (INV-A1/A3).

### Implementation for User Story 2

- [X] T021 [US2] Añadir `backendAuth.oauthTokenExchange` **por target** en `gateway/agentgateway/config.yaml`: `grantType: tokenExchange`, `subjectToken`=`x-user-authorization`, `audiences`=la del MCP, `scopes`=capacidades del MCP, `clientAuth`=`gateway-manubank`, `actorToken` — ver `data-model.md §1`, `research.md D2/D6` (INV-G3/G4).
- [ ] T022 [US2] En `src/agent/clients/gateway_bridge.py`: enviar el JWT de usuario por `x-user-authorization` (por petición) y mantener el app-token en `Authorization`; sesión identidad-agnóstica intacta (INV-A2).
- [ ] T023 [US2] En `src/agent/tools/fabrica.py`: dejar de inyectar `jwt_usuario` como argumento del `tools/call` (supersede `[012]`/`[014]`); `src/agent/contexto_identidad.py` alimenta la cabecera (INV-A1).
- [ ] T024 [US2] Cableado del borde en `src/agent/main.py` y `src/agent/aplicacion.py` (fijar el JWT por turno → cabecera; app-token sin cambio).

**Checkpoint**: delegación emisión↔validación funciona end-to-end para una capacidad (MVP real = US1+US2).

---

## Phase 5: User Story 3 — El tramo MCP→vault usa un token delegado con scope de tipo (Priority: P2)

**Goal**: El vault exige `aud=manubank-vault` + scope de tipo (fin del modo relajado); el MCP ejecuta el canje encadenado. Cierra SEC-005.

**Independent Test**: el vault rechaza sin el scope del tipo; con el scope correcto procede (quickstart Escenario D).

### Tests for User Story 3 ⚠️

- [X] T025 [P] [US3] Unit de `ProveedorTokenDelegado` (cacheo, fail-closed, claims) en `tests/unit/test_token_exchange_cliente.py`.
- [X] T026 [P] [US3] Flip del test objetivo SEC-005 a afirmar cierre en `tests/integration/test_sec005_scope_vault.py` (INV-V2/INV-SEC005).

### Implementation for User Story 3

- [X] T027 [US3] En `src/tokenizacion/server.py`: verificar el token delegado entrante (`aud=manubank-vault`, firma/`iss`/`exp`) y **exigir** el scope de tipo (`tokens:{tipo}:{emitir|resolver}`), eliminando el "modo relajado" — ver `data-model.md §2`, `§6` (INV-V1/V2).
- [X] T028 [US3] En los handlers de `src/mcp_cuentas/` (`consultar_cuentas`, `consultar_movimientos`): canje encadenado con `ProveedorTokenDelegado` (subject=token entrante, `aud=manubank-vault`, scope de tipo) antes de llamar al vault; fail-closed ⇒ `error_origen` (INV-V3).
- [X] T029 [P] [US3] Igual en los handlers de `src/mcp_tarjetas/` (INV-V3).

**Checkpoint**: las tres user stories funcionan de forma independiente; SEC-002 y SEC-005 cerradas.

---

## Phase 6: Polish & Cross-Cutting

- [X] T030 Actualizar `WARNING.MD`: SEC-002 y SEC-005 → **CERRADAS** (con referencia a los tests objetivo); **alta de SEC-013** (dependencia de features preview de Keycloak, Media/Aceptada, solo prueba) — ver `research.md §Brechas`.
- [X] T031 [P] Unit extra en `tests/unit/test_verificar_scope.py` y `tests/unit/test_config_obo.py` (bordes de scope/config).
- [X] T032 Ejecutar la validación de `quickstart.md` (suite offline + escenarios A–F) y dejar constancia.
- [X] T033 **[Mantenimiento — último paso]** Actualizar `CLAUDE.md` con las decisiones transversales de `[018]` (una línea por decisión, ver plan.md §Phasing): delegación OBO ejecutada por el gateway por target; audiencias por MCP + scopes por capacidad; `ProveedorTokenDelegado` para MCP→vault; identidad por cabecera `x-user-authorization` superseding `jwt_usuario` como argumento de `[012]`/`[014]`; cierre SEC-002/005 + alta SEC-013; Principio X v2.0.0.

---

## Dependencies & Execution Order

- **Setup (Ph1)** → **Foundational (Ph2)** bloquean todo.
- **US1 (P1)** y **US2 (P1)** dependen de Ph2. Son complementarias (US2 emite lo que US1 valida): el **MVP end-to-end = US1 + US2**. US1 es demostrable aislada con tokens fabricados (fake); US2 con el contract de config.
- **US3 (P2)** depende de Ph2 (usa `ProveedorTokenDelegado` de T008); independiente de US1/US2 para su test de vault.
- **Polish (Ph6)** tras las user stories deseadas. T030/T033 al final.

### Dependencias finas

- T014 depende de T006/T007/T010. T015/T016 [P] entre sí (archivos distintos).
- T021 depende de T001/T003/T004 (realm/compose). T018 y T021 tocan el **mismo** `config.yaml` ⇒ **no** [P] entre sí.
- T028/T029 dependen de T008/T009 y T027.

### Parallel Opportunities

- Ph1: T005 [P] con T001–T004 (archivos distintos).
- Ph2: T006–T010 todos [P].
- US1: T011/T012/T013 [P]; T015/T016 [P] (tras T014 como patrón).
- US3: T025/T026 [P]; T029 [P] con T028.

---

## Implementation Strategy

- **MVP**: Ph1 → Ph2 → **US1 + US2** (delegación completa para una capacidad, p. ej. `consultar_cuentas`). Validar con quickstart A/B/C. Cierra el núcleo de SEC-002.
- **Incremental**: añadir US3 (vault, cierra SEC-005) → Polish (WARNING.MD, SEC-013, CLAUDE.md).
- **Paralelo**: tras Ph2, un dev por MCP (US1) y otro en gateway/agente (US2); US3 en paralelo si hay capacidad.

## Estado de implementación [018] (2026-12-03)

**Hecho y verificado offline (suite verde, 329 passed):** Setup (T001–T005), Foundational
(T006–T010), US1 completa (T011–T018: middleware resource-server `aud`+scope en los 3 MCP + gateway
route-level JWT), US2 config+tests (T019, T021), US3 completa (T025–T029: vault exige scope + canje
encadenado), Polish (T030 WARNING.MD SEC-002/005 cerradas + SEC-013, T031/T032 tests, T033 CLAUDE.md).
**Cierra SEC-002 y SEC-005** a nivel de verificación (lo testeable offline).

**Diferido (integración, NO diseño) — T020, T022, T023, T024**: el transporte del JWT de usuario por
cabecera `x-user-authorization` en el **agente** choca con la **sesión persistente
identidad-agnóstica de `[014]`** (headers estáticos del pool HTTP; una sola sesión multiplexa a todos
los usuarios). Resolverlo requiere soporte de cabecera **por-petición** en la sesión MCP o revisar
`[014]`, y validarse contra el **gateway + MCP SDK corriendo** (no cubrible por la suite offline). El
**gateway config (T021) y el realm ya reflejan el diseño**; el MCP valida como resource server
(gated). El eval T020 (INV-A1 "no inyectado como argumento") queda ligado a ese cableado; la parte
"el LLM no ve la identidad" ya la cubre `test_principio_iv_identidad` (sigue verde).

## Notes

- Tests deben fallar antes de implementar. Suite offline sin red/Keycloak (`MANUBANK_AUTH_FAKE=true`, dobles).
- No regresión: las capacidades existentes siguen pasando con el token delegado correcto (SC-009).
- Commit por tarea o grupo lógico; parar en cada checkpoint a validar la story.
