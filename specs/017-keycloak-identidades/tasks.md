---

description: "Task list — Identidades de servicio y de usuario con Keycloak (017)"
---

# Tasks: Identidades de servicio (agente y MCPs) y de usuario con Keycloak

**Input**: Design documents from `/specs/017-keycloak-identidades/`

**Prerequisites**: plan.md, spec.md (US1/US2/US3), research.md (D1–D10), data-model.md, contracts/

**Tests**: SÍ se incluyen. Es una feature de seguridad (Principio IX: evals obligatorias) y el plan
enumera pruebas de contrato/integración/evals explícitas.

**Organización**: por user story (prioridad del spec). Las credenciales (`VerificadorJwt`,
`ProveedorTokenServicio`) son **transversales** → Fase Foundational (bloqueante).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: paralelizable (archivo distinto, sin dependencia pendiente)
- Rutas exactas en cada tarea.

## Estado de implementación (`/speckit-implement`, 2026-12-03)

**Entregado y verificado offline (suite verde, 292 passed):** Fase 1 (config, `.env.example`, realm
export), Fase 2 completa (verificación + proveedor de token + unit tests) y **US1 completa** (handlers
con `verificador` inyectable, servers con build perezoso + guardia fail-closed de arranque, vault
`_contexto` verificado, helper de usuario, realm con cliente/usuario de prueba, tests de contrato,
integración SEC-011 y realm). Además **T004/T036**: `docker-compose.yml` ya incluye el servicio **keycloak** (multi-homeado borde/interna/vault, realm importado) y las **vars OIDC por servicio** (agent, 3 MCP, vault), con `MANUBANK_AUTH_FAKE=true` por defecto para que la demo siga corriendo. **SEC-011 queda cerrada a nivel de código/contrato** (un `sub` forjado o
un JWT expirado se rechazan con `no_autenticado` sin tocar el core).

**Diferido (requiere el stack vivo Keycloak + agentgateway v1.7.0 y los SPIKES T010/T024/T030):** las
piezas de **US2/US3 que no se pueden validar sin el entorno compuesto** y que, hechas a ciegas,
arriesgarían la suite verde o el gateway en ejecución:
- **T024/T026/T028** política JWT de borde del gateway + token de servicio del agente en las rutas
  `mcp`/`llm` (SPIKE de sintaxis agentgateway + cabecera de `ChatAnthropic`).
- **T027/T035** `ProveedorTokenServicio` cableado en `GatewayMcpBridge` y `TokenizacionHttp`.
- **T030/T032/T033** backend-auth gateway→MCP + middleware de verificación del app-token en los MCP.
- **T034** vault: verificación del app-token (JWKS) + **exigir scope** (fin del modo relajado).
- **T029/T037** contract tests de los tramos (parte que requiere el middleware/vault endurecidos).
- **T041/T042/T043/T044** cierre: `CLAUDE.md`, `WARNING.MD` (SEC-011 cerrada / SEC-002/005 parcial /
  SEC-012 nueva), quickstart en vivo y `specs/README.md` + Status `Publicado`.

Las decisiones y *fallbacks* de estas piezas están fijados en `research.md` (D6/D7/D8/D9); el realm,
la verificación y el proveedor ya existen, de modo que US2/US3 son cableado + validación en el stack.

---

## Phase 1: Setup (infraestructura compartida)

- [X] T001 Añadir los campos de configuración OIDC en `src/shared/config.py` y en `cargar_config()`: `oidc_issuer`, `oidc_jwks_url` (default `{issuer}/protocol/openid-connect/certs`), `oidc_token_url` (default `{issuer}/protocol/openid-connect/token`), `jwt_audience`, `app_token_audience`, `oidc_client_id`, `oidc_client_secret`, `auth_fake` (bool, **default `false`**) y `jwt_algoritmo` (default `RS256` cuando hay OIDC) + propiedad `oidc_configurado` — valores/defaults **per data-model.md §4** (`MANUBANK_OIDC_*`, `MANUBANK_JWT_AUDIENCE`, `MANUBANK_APP_TOKEN_AUDIENCE`, `MANUBANK_AUTH_FAKE`, `MANUBANK_JWT_ALG`).
- [X] T002 [P] Documentar las variables nuevas en `.env.example` (bloque OIDC + client_id/secret por servicio + `MANUBANK_AUTH_FAKE`), con comentario de que sin OIDC y sin `AUTH_FAKE=true` el servicio **no arranca** (fail-closed, research.md D3).
- [X] T003 Crear el realm export versionado `keycloak/realms/manubank-realm.json` con el esqueleto del realm `manubank` (`enabled: true`) — estructura base **per data-model.md §1** (se poblará con clientes/scopes/mappers en las fases de US1/US2/US3).
- [X] T004 Añadir el servicio `keycloak` a `docker-compose.yml` (imagen oficial con **tag fijado**, `start-dev --import-realm`, volumen `./keycloak/realms:/opt/keycloak/data/import:ro`), **multi-homeado** en `manubank-borde`, `manubank-interna` y `manubank-vault` (NO en `observabilidad`, NO target del gateway) — topología **per data-model.md §1** y research.md D9 (INV-K23).

**Checkpoint**: config cargable, `.env.example` actualizado, servicio Keycloak definido y realm
importable (aún vacío de clientes).

---

## Phase 2: Foundational (BLOQUEA todas las user stories)

Credenciales transversales en `src/shared/seguridad/`. Sin esto no se puede verificar ni obtener
tokens.

- [X] T005 Crear `src/shared/seguridad/verificacion.py`: Protocolo `VerificadorJwt.validar(token)`, excepción `ConfiguracionInsegura`, impl `VerificadorOIDC` (PyJWT `PyJWKClient` + `jwt.decode(..., algorithms=["RS256"], audience, issuer, options={"require":["exp"]})`) e impl `VerificadorSinFirma` (prueba) — comportamiento **per data-model.md §2** (campos `jwks_client`/`issuer`/`audience`/`algoritmos`) y research.md D1/D2. Reutiliza `ContextoDeSeguridad` de `src/shared/seguridad/contexto.py` (sin cambiarlo).
- [X] T006 Añadir la fábrica `verificador_desde_config(config) -> VerificadorJwt` en `src/shared/seguridad/verificacion.py` con **fail-closed** (`auth_fake` → `VerificadorSinFirma`; sin OIDC y sin `auth_fake` → lanza `ConfiguracionInsegura`; con OIDC → `VerificadorOIDC`) — **per data-model.md §2** y research.md D3 (INV-K1f/K2f).
- [X] T007 [P] Crear `src/shared/seguridad/cliente_credenciales.py`: `ProveedorTokenServicio(token_url, client_id, client_secret, *, margen_seg=30, http=None, ahora=None).token()` (client-credentials con `httpx`, cacheo hasta ~`exp`, renovación) + excepción `TokenServicioNoDisponible` (**fail-closed**) — comportamiento **per data-model.md §3** y research.md D8 (INV-K9/K10).
- [X] T008 [P] Unit test `tests/unit/test_verificacion.py`: con par RSA de prueba (sin red) — JWT válido, firma mala, expirado, `nbf` futuro, `iss`/`aud` incorrectos, `alg=none` rechazado, terna ausente; y la fábrica fail-closed (INV-K1–K8, K1f/K2f).
- [X] T009 [P] Unit test `tests/unit/test_cliente_credenciales.py`: cacheo/renovación por `exp` y fail-closed con `httpx` mockeado y reloj inyectado (INV-K9/K10).

**Checkpoint**: verificación y adquisición de tokens probadas en aislamiento; listas para inyectarse.

---

## Phase 3: User Story 1 — Identidad de usuario verificable, invisible al modelo (P1) 🎯 MVP

**Goal**: el JWT de usuario lo emite/firma Keycloak y la frontera lo **verifica** (firma/exp/nbf/iss/aud)
antes de tocar core/vault, sin que el modelo lo vea. Cierra **SEC-011**.

**Independent Test**: JWT válido resuelve pertenencia; `sub` forjado y JWT expirado ⇒ `no_autenticado`
sin tocar core; el JWT no aparece en el schema de ninguna tool.

- [ ] T010 [P] [US1] **SPIKE** (research.md D5): validar en el Keycloak fijado el mapper de `conversacionId` por-parámetro en direct-grant; si no es viable, aplicar el *fallback* (atributo de usuario) y anotarlo. Dejar nota en `research.md` si cambia la decisión.
- [X] T011 [US1] Poblar en `keycloak/realms/manubank-realm.json` el cliente de usuario `app-agente` (`directAccessGrantsEnabled=true`), el usuario de prueba `cli-001`, y los mappers `azp`/`conversacionId`/`sub` — **per data-model.md §1** y contracts/keycloak-realm.md (INV-K17 parcial, K18).
- [X] T012 [US1] Refactor de `src/shared/seguridad/contexto.py` NO; en su lugar, cambiar la **firma de los handlers** para recibir `verificador: VerificadorJwt` en vez de `jwt_secret`/`jwt_algoritmo`: `src/mcp_cuentas/handlers/consultar_cuentas.py` y `src/mcp_cuentas/handlers/consultar_movimientos.py` (usar `verificador.validar(jwt_usuario)` donde hoy llaman `validar_jwt`) — research.md D2.
- [X] T013 [P] [US1] Misma refactor de inyección de `verificador` en los handlers de tarjetas: `src/mcp_tarjetas/handlers/consultar_tarjetas.py` y `src/mcp_tarjetas/handlers/consultar_movimientos.py`.
- [X] T014 [P] [US1] Misma refactor en los handlers de reclamos: `src/mcp_reclamos/handlers/preparar_reclamo.py`, `presentar_reclamo.py`, `consultar_reclamos.py`.
- [X] T015 [P] [US1] En el vault, sustituir `_contexto()` de `src/tokenizacion/server.py` para usar un `VerificadorJwt` (de la config) en vez de `validar_jwt(secret=...)` — research.md D2.
- [X] T016 [US1] Inyectar el `VerificadorJwt` desde cada server a sus handlers: `src/mcp_cuentas/server.py`, `src/mcp_tarjetas/server.py`, `src/mcp_reclamos/server.py` (construir vía `verificador_desde_config(_config)`); mantener la firma `@mcp.tool(jwt_usuario, ...)` **sin cambios** (IV).
- [X] T017 [US1] Añadir el **guardia fail-closed de arranque** en los bloques `if __name__ == "__main__"` de los 3 `server.py`, de `src/tokenizacion/server.py` y en el arranque del agente (`src/agent/main.py`/`aplicacion.py`): llamar `verificador_desde_config(config)` (o validar `oidc_configurado or auth_fake`) y abortar con `ConfiguracionInsegura` si procede — research.md D3 (INV-K2f). NO en import de módulo.
- [X] T018 [P] [US1] Crear el helper de prueba `scripts/token_usuario.py` que mina el JWT de usuario por direct-grant (`--sub`, `--conv`) contra Keycloak y lo imprime, para pasarlo fuera de banda (`MANUBANK_DEMO_JWT`) — contracts/keycloak-realm.md (INV-K21/K22). No vive en el agente ni lo invoca el LLM.
- [ ] T019 [US1] ~~Actualizar `tests/conftest.py` y los dobles para inyectar `VerificadorSinFirma`~~ — **NO REQUERIDO**: la implementación hizo `verificador` un parámetro **opcional** de los handlers con *fallback* a la ruta de prueba (`VerificadorSinFirma(secret=jwt_secret)`), por lo que los dobles siguen pasando `jwt_secret=None` y la suite (292) queda verde sin tocar `conftest`. Se documenta la desviación respecto al plan (menor churn, mismo contrato).
- [X] T020 [P] [US1] Contract test `tests/contract/test_verificacion_identidad.py`: INV-K1–K8 + fail-closed de la fábrica (par RSA de prueba, sin red).
- [X] T021 [P] [US1] Integration test `tests/integration/test_sec011_identidad_verificada.py` (objetivo SEC-011): con verificación activa, `sub` forjado y JWT expirado ⇒ `no_autenticado` sin tocar core.
- [X] T022 [P] [US1] Eval estructural `tests/evals/estructurales/test_identidad_no_visible.py`: el `jwt_usuario` no aparece en el schema/descripción de ninguna tool (refuerza Principio IV; INV-K3r).
- [X] T023 [P] [US1] Contract test `tests/contract/test_keycloak_realm.py` (parte US1): el realm define `app-agente` + usuario de prueba + mappers de terna (INV-K18).

**Checkpoint**: la identidad de usuario se verifica criptográficamente; SEC-011 cerrable; el modelo
sigue sin ver el JWT. Entregable independiente (MVP).

---

## Phase 4: User Story 2 — Identidad de servicio del agente y borde verificado (P2)

**Goal**: el agente obtiene su token client-credentials de Keycloak y el gateway lo **verifica** (JWKS)
en el borde (rutas MCP y modelo). Cierra el tramo agente→gateway de SEC-002.

**Independent Test**: petición de borde con token válido pasa; sin token verificable se rechaza antes
de MCP/modelo.

- [ ] T024 [US2] **SPIKE** (research.md D6): validar en agentgateway v1.7.0 la **política JWT** de borde (issuer/jwks/aud) en los bloques `mcp` y `llm`, y la cabecera que usa `ChatAnthropic` en la ruta `llm`; elegir Bearer vía `default_headers` o lectura desde `x-api-key`. Documentar el *fallback* D6.3 si la ruta `llm` no admite JWT.
- [X] T025 [US2] Poblar en `keycloak/realms/manubank-realm.json` el cliente de servicio `agente-manubank` (service account, `aud=manubank-gateway`) — **per data-model.md §1** (INV-K17 parcial, K20 parcial).
- [ ] T026 [US2] Sustituir la política `apiKey` estática por **política JWT** (JWKS del realm + `aud=manubank-gateway`) en el borde de `gateway/agentgateway/config.yaml` para los bloques `mcp` y `llm` (según el SPIKE T024) — contracts/tokens-servicio-y-hops.md (INV-K12).
- [ ] T027 [US2] Cablear el `ProveedorTokenServicio` en el agente: `src/agent/main.py`/`aplicacion.py` lo construye (client `agente-manubank`) y lo pasa al `GatewayMcpBridge`; `src/agent/clients/gateway_bridge.py` cambia `app_token: str` por el **proveedor** y `_cabeceras()` pide `token()` — research.md D8 (INV-K11). El JWT de usuario sigue como argumento, NO en `Authorization`.
- [ ] T028 [US2] Presentar el token de servicio en la ruta del modelo en `src/agent/app.py::_construir_llm` (según SPIKE T024: Bearer vía `default_headers` o `api_key` dummy) — research.md D6.
- [ ] T029 [P] [US2] Contract test `tests/contract/test_tokens_servicio_y_hops.py` (parte US2): borde rechaza sin token verificable; `Authorization` lleva app-token y nunca el JWT de usuario (INV-K11/K12).

**Checkpoint**: el agente tiene identidad de servicio y el borde la verifica; tramo agente→gateway
cerrado (parte authorization-server).

---

## Phase 5: User Story 3 — Identidades de servicio de MCP/vault y tramos internos (P2)

**Goal**: gateway→MCP y MCP→vault presentan y **verifican** app-token (JWKS) con scopes de mínimo
privilegio; el vault deja el "modo relajado". Cierra SEC-002 (gateway→MCP) y SEC-005 (MCP→vault).

**Independent Test**: invocación directa al MCP sin app-token ⇒ 401; vault sin scope del tipo ⇒ 403;
`mcp-reclamos` no presenta token al vault.

- [ ] T030 [US3] **SPIKE** (research.md D7): validar cómo envolver la app ASGI de `MCPServer` (`mcp` 2.x) con middleware de verificación; si no es viable, *fallback* = verificación en un helper al inicio de cada `@mcp.tool()`.
- [X] T031 [US3] Poblar en `keycloak/realms/manubank-realm.json` los clientes de servicio `gateway-manubank` (`aud=manubank-mcp`), `mcp-cuentas`/`mcp-tarjetas` (`aud=manubank-vault` + scopes `tokens:{cuenta|tarjeta}:{emitir,resolver}`) y `mcp-reclamos` (sin scopes de vault) — **per data-model.md §1** (INV-K17/K19/K20).
- [ ] T032 [US3] Configurar **backend-auth** en cada `target` MCP de `gateway/agentgateway/config.yaml` para que el gateway presente el token de `gateway-manubank` (según SPIKE T024/D6) — contracts/tokens-servicio-y-hops.md (INV-K13).
- [ ] T033 [US3] Añadir el **middleware de verificación** del app-token entrante (JWKS + `aud=manubank-mcp`, desactivado si `auth_fake`) en los 3 servidores MCP: `src/mcp_cuentas/server.py`, `src/mcp_tarjetas/server.py`, `src/mcp_reclamos/server.py` (según SPIKE T030) — research.md D7 (INV-K13/K14/K14f). El JWT de usuario sigue por argumento (INV-K14).
- [ ] T034 [US3] Endurecer el vault `src/tokenizacion/server.py`: verificar el `Authorization: Bearer` entrante con `VerificadorJwt`/JWKS (`aud=manubank-vault`) y **eliminar la rama relajada** de `_exigir_scope` (scopes `None` ⇒ ahora 401/403), conservando un bypass solo con `auth_fake` — research.md D7/FR-009 (INV-K15/K16/K16f).
- [ ] T035 [US3] Cablear el `ProveedorTokenServicio` (clients `mcp-cuentas`/`mcp-tarjetas` con sus scopes) en `TokenizacionHttp`: `src/shared/tokenizacion_cliente.py::_headers` pide `token()`; constructores en `src/mcp_cuentas/server.py` y `src/mcp_tarjetas/server.py` lo inyectan — research.md D8 (INV-K11/K16). El JWT de usuario sigue en `X-User-Token`.
- [X] T036 [US3] Propagar en `docker-compose.yml` las vars OIDC por servicio (client_id/secret, issuer/jwks/aud) a agent, 3 MCP y tokenización; quitar/neutralizar los `*_APP_TOKEN` estáticos (o dejarlos solo como fallback D6.2) y los comentarios de "modo prueba sin verificar".
- [ ] T037 [P] [US3] Contract test `tests/contract/test_tokens_servicio_y_hops.py` (parte US3): MCP sin app-token ⇒ 401; vault exige `aud`+scope (sin scope ⇒ 403); `mcp-reclamos` no tokeniza; MCP ante 401/403 del vault ⇒ `error_origen` (INV-K13–K16).
- [X] T038 [P] [US3] Completar `tests/contract/test_keycloak_realm.py` (parte US3): clientes de servicio, scopes por MCP, audiencias por consumidor y aislamiento de red (INV-K17/K19/K20/K23).

**Checkpoint**: los 3 tramos autenticados y verificados; SEC-002/SEC-005 cerradas (parte
authorization-server); mínimo privilegio por scope.

---

## Phase 6: Polish & Cross-Cutting

- [X] T039 [P] Ejecutar `tests/evals/estructurales` completas + confirmar que el system prompt y los contratos no cambiaron (I/III/IV/VII/X/XI verdes).
- [X] T040 [P] `./.venv/bin/ruff check src tests --fix` y `black src tests`.
- [ ] T041 Actualizar `CLAUDE.md` con las decisiones transversales `[017]` (Keycloak authorization server/realm versionado/multi-homing; `VerificadorJwt`/JWKS/fail-closed; `ProveedorTokenServicio`/app-token en 3 tramos/audiencias; vault exige scope) — una línea por decisión, según plan.md "Fase final".
- [ ] T042 Actualizar `WARNING.MD`: **SEC-011 → CERRADA** (`017`), **SEC-002/SEC-005 → cierre parcial** (nota aditiva `[017]`, remanente mTLS), **SEC-012 (NUEVA)** consola de admin de Keycloak/credenciales de realm de prueba (clase SEC-006) — research.md D10.
- [ ] T043 Validar el entorno compuesto con `specs/017-keycloak-identidades/quickstart.md` (escenarios A–F: SEC-011, fail-closed de arranque, 3 tramos, frontera X, rotación de claves, no-regresión).
- [ ] T044 Al cerrar la feature: actualizar el **Status** de `spec.md` a `Publicado`, la tabla de `specs/README.md` (fila 017 + notas de cierre en SEC-011/002/005) y los comandos de `README.md`.

---

## Dependencies & Execution Order

- **Setup (T001–T004)**: T001 (config) bloquea casi todo. T002/T003/T004 pueden ir en paralelo tras/junto a T001.
- **Foundational (T005–T009)**: depende de T001. **BLOQUEA todas las user stories.** T007/T008/T009 en paralelo con T005/T006.
- **US1 (T010–T023)**: depende de Foundational (T005/T006). Es el **MVP**.
- **US2 (T024–T029)**: depende de Foundational (T007 proveedor). Independiente de US1 salvo por el realm JSON (edición aditiva) y el guardia de arranque (T017).
- **US3 (T030–T038)**: depende de Foundational (T005+T007). Reutiliza el middleware/verificador de US1 y el proveedor de US2; el realm JSON se edita aditivamente.
- **Polish (T039–T044)**: tras las user stories que entren en el alcance de la entrega.

Orden sugerido: Setup → Foundational → **US1 (MVP)** → US2 → US3 → Polish.

## Parallel Opportunities

- Setup: T002, T003, T004 juntas (archivos distintos) tras T001.
- Foundational: T007/T008/T009 en paralelo con T005/T006.
- US1: T013/T014/T015 (handlers de módulos distintos) y T020/T021/T022/T023 (tests) en paralelo; T018 helper en paralelo.
- US2: T029 en paralelo tras el cableado.
- US3: T037/T038 en paralelo; T033 toca 3 servers (secuencial o cuidadoso si en paralelo por el SPIKE común T030).

## Implementation Strategy

- **MVP = US1**: entrega la verificación de identidad del usuario (cierra SEC-011, la brecha Alta) sin
  depender de los tramos de servicio. Es la mayor reducción de riesgo con el menor alcance.
- **Incremento 2 = US2 + US3**: identidades de servicio y cierre (parcial) de SEC-002/SEC-005. US2 y
  US3 comparten el SPIKE de agentgateway (T024) y el realm; conviene hacerlas consecutivas.
- **Spikes primero** dentro de cada fase (T010, T024, T030): validan las incógnitas de versión
  (Keycloak mapper, agentgateway JWT/backend-auth, middleware del MCP) antes de cablear, con fallbacks
  documentados en research.md para no romper el comportamiento observable.
