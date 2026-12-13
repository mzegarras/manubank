---

description: "Task list for feature 031 — Core de Tarjetas (microservicio real) + consumo por HTTP"
---

# Tasks: Core de Tarjetas (microservicio real) + consumo por HTTP

**Input**: Design documents from `/specs/031-core-tarjetas/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/core-tarjetas.http.md

**Tests**: SÍ se incluyen (disciplina del proyecto + research D7: contrato con `TestClient`, drop-in
vivo, unidad, evals estructurales). Offline, con dobles.

**Organization**: por historia de usuario (US1–US4) para implementación/validación independiente.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: paralelizable (archivo distinto, sin dependencias pendientes).
- **[Story]**: US1/US2/US3/US4. Setup/Foundational/Polish sin etiqueta.

## Path Conventions

Proyecto single: `src/`, `tests/` en la raíz. Módulo nuevo `src/core_tarjetas/` (espejo recortado de
`src/core_cuentas/`, read-only).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: esqueleto del módulo nuevo e imagen.

- [X] T001 Crear el esqueleto del módulo `src/core_tarjetas/__init__.py` y la carpeta `src/core_tarjetas/docker/` (convención "un módulo = una carpeta bajo `src/`").
- [X] T002 [P] Crear `src/core_tarjetas/docker/Dockerfile` espejo de `src/core_cuentas/docker/Dockerfile` pero **sin `httpx`** (read-only, no es cliente OAuth): deps `pydantic`, `pyjwt[crypto]`, `fastapi`, `uvicorn`; `MANUBANK_CORE_PORT=9001`, `MANUBANK_CORE_DB_PATH=/data/core_tarjetas.db`, `VOLUME ["/data"]`, `EXPOSE 9001`, `CMD python -m src.core_tarjetas.server`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: BD, modelos, seguridad, siembra y bootstrap del servidor compartidos por US1 y US2.

**⚠️ CRITICAL**: ninguna historia puede completarse hasta terminar esta fase.

- [X] T003 Crear `src/core_tarjetas/db.py` (espejo de `core_cuentas/db.py` sin la tabla `reservas`): `conectar`/`crear_esquema`/`esta_vacia`, BD durable (`MANUBANK_CORE_DB_PATH` default `/data/core_tarjetas.db`). Esquema de `data-model.md §2`: tabla `tarjetas` con `tipo TEXT CHECK (tipo IN ('credito','debito'))` (ver `data-model.md` → `Tarjeta.tipo`) y `compras_internet`/`compras_extranjero` como `INTEGER` **nullable** tri-estado (ver `data-model.md` → `Tarjeta.compras_internet`, `Tarjeta.compras_extranjero`); tabla `movimientos` con FK a `tarjetas`, índices `ix_tarjetas_sub` e `ix_mov_tarjeta_fecha`.
- [X] T004 [P] Crear `src/core_tarjetas/models.py` (espejo de `core_cuentas/models.py`): `TarjetaOut` (`numero_tarjeta`,`tipo`,`marca`,`moneda`,`estado`,`compras_internet: bool|None`,`compras_extranjero: bool|None`; ver `data-model.md` → `TarjetaOut`) y `MovimientoTarjetaOut` (`numero_tarjeta`,`fecha_hora: datetime`→ISO, `glosa`,`moneda`,`importe: Decimal`→texto, `saldo: Decimal`→texto, `id_tx: str|None`; ver `data-model.md` → `MovimientoTarjetaOut`). Flags viajan como JSON `true`/`false`/`null`.
- [X] T005 [P] Crear `src/core_tarjetas/seguridad.py` (espejo de `core_cuentas/seguridad.py`): `AUDIENCIA_CORE = "manubank-core-tarjetas"`, `construir_verificador(config)` con `audiencia=None`, y `verificar_acceso(bearer, *, scope, verificador, exigir_obo)` que exige `aud`+`scope` solo si `exigir_obo` (gated por `MANUBANK_APP_TOKEN_AUDIENCE`), reutilizando `shared/seguridad/verificacion.validar_credencial`/`verificador_desde_config` (INV-CT2).
- [X] T006 Crear `src/core_tarjetas/repositorio.py` con el esqueleto de `Repositorio` (conexión + `RLock`, props `con`/`lock`); los métodos de consulta se añaden en US1/US2 (mismo archivo). Depende de T003.
- [X] T007 Crear `src/core_tarjetas/seed.py` espejo de `CoreTarjetasFake._datos_demo`/`_movimientos_demo` (`data-model.md §4`): `cli-001` crédito `4111-1111-1111-4321` (PEN, internet=1/extranjero=0) + débito `5500-0000-0000-6789` (USD, internet=0/extranjero=**NULL**); `cli-002` sin tarjetas; `cli-003` crédito ajeno `4222-2222-2222-7777`; movimientos 2026-10/11/12 incluyendo el **par duplicado** por `id_tx` (`tx-20261202-0007/0008`). `sembrar_si_vacia` (idempotente, INV-CT10). Depende de T003.
- [X] T008 Crear `src/core_tarjetas/server.py` bootstrap (espejo de `core_cuentas/server.py` sin pagos): `app` FastAPI, `_inicializar()` perezosa (conectar → crear_esquema → `sembrar_si_vacia` si `MANUBANK_CORE_SEED` → repo + `construir_verificador` + `exigir_obo = config.app_token_audience is not None`), `reiniciar()`, `_bearer`, `_ctx(authorization, scope)` (401/403), y `__main__` fail-closed (`_inicializar()` + `uvicorn` en `MANUBANK_CORE_PORT` default 9001). Depende de T003, T005, T006, T007.

**Checkpoint**: base lista; US1 y US2 pueden implementarse.

---

## Phase 3: User Story 1 - Consultar mis tarjetas desde el core real (Priority: P1) 🎯 MVP

**Goal**: el cliente ve sus tarjetas reales (tri-estado) servidas por el core, a través del MCP; sin
datos de demo en memoria.

**Independent Test**: sembrar `cli-001`/`cli-002`; consultar `GET /tarjetas` como cada uno y vía el
handler del MCP contra el core real; verificar pertenencia, tri-estado `null`, filtro por tipo, y que el
core caído ⇒ `error_origen` (no datos fake).

### Tests for User Story 1

- [X] T009 [P] [US1] Contrato en `tests/contract/test_core_tarjetas_api.py` (espejo de `test_core_cuentas_api.py`) para `GET /tarjetas`: pertenencia por `sub` (INV-CT1), `sin_tarjetas`⇒`200 []` (INV-CT3), filtro `tipo` (INV-CT5), tri-estado `null` (INV-CT4), y resource-server con `MANUBANK_APP_TOKEN_AUDIENCE=manubank-core-tarjetas`: `aud` ajena⇒401, sin scope⇒403 (INV-CT2).

### Implementation for User Story 1

- [X] T010 [US1] Añadir `tarjetas_del_sub(sub, *, tipo=None)` a `src/core_tarjetas/repositorio.py`: filtra por `sub` (INV-CT1), opcional por `tipo` (`data-model.md` → `Tarjeta.tipo`), mapea los flags SQLite `INTEGER`/`NULL` a `bool | None` sin asumir default (`data-model.md` → `Tarjeta.compras_internet`, `Tarjeta.compras_extranjero`; INV-CT4). Depende de T006.
- [X] T011 [US1] Añadir `GET /tarjetas` a `src/core_tarjetas/server.py` (scope `core:tarjetas:leer` vía `_ctx`): devuelve `TarjetaOut[]` y audita con `auditoria.registrar` (identidad hasheada, `num_items`, `capacidad`, resultado `ok|sin_tarjetas`; INV-CT11). Depende de T008, T010.
- [X] T012 [US1] Elevar `CoreTarjetasHttp` en `src/mcp_tarjetas/clients/core_tarjetas.py` al transporte OBO (espejo de `CoreCuentasHttp`): parámetros `http=None`/`delegado=None`/`core_audiencia="manubank-core-tarjetas"`, método `_auth(jwt, scope)` (canje delegado si hay `delegado`, si no JWT crudo; `TokenDelegadoNoDisponible`⇒`CoreNoDisponible`), scopes `core:tarjetas:leer` / `core:tarjetas:movimientos:leer`; conservar el mapeo de errores a `CoreNoDisponible` (drop-in, research D7).
- [X] T013 [US1] Recablear `src/mcp_tarjetas/server.py`: reemplazar `_core = CoreTarjetasFake() if _config.core_fake else CoreTarjetasHttp(...)` por un `_construir_core()` que devuelve **siempre** `CoreTarjetasHttp` (con `delegado` gated por `MANUBANK_CORE_OBO`, espejo de `mcp_cuentas._construir_core`) y **eliminar el import** de `CoreTarjetasFake` del server (FR-018, research D6).
- [X] T014 [P] [US1] Drop-in en `tests/integration/test_core_tarjetas_drop_in.py` (espejo de `test_core_drop_in.py`): inyectar el `TestClient` del core como `http=` en `CoreTarjetasHttp` + `ProveedorTokenDelegadoFake`, ejercitar el handler `consultar_tarjetas` end-to-end y afirmar que el resultado coincide con el del doble y que el contrato del MCP no cambia.

**Checkpoint**: el MCP sirve tarjetas reales del core; MVP demostrable.

---

## Phase 4: User Story 2 - Consultar movimientos de una tarjeta desde el core real (Priority: P2)

**Goal**: el cliente ve los movimientos de una tarjeta propia por periodo, servidos por el core.

**Independent Test**: sembrar movimientos de `cli-001` (incluido el par duplicado) y un mes vacío;
consultar por periodo y por `numero` (propio y ajeno) vía core y handler; verificar duplicados
distinguibles, periodo vacío⇒`[]`, `numero` ajeno⇒`[]` indistinguible.

### Tests for User Story 2

- [X] T015 [P] [US2] Contrato en `tests/contract/test_core_tarjetas_api.py` para `GET /tarjetas/movimientos`: periodo vacío⇒`200 []` (INV-CT6), duplicados por `id_tx` ambos presentes (INV-CT8), `numero` ajeno/inexistente⇒`200 []` indistinguible (INV-CT7), filtro `tipo` (INV-CT5), `importe` con signo y glosa cruda (INV-CT9).

### Implementation for User Story 2

- [X] T016 [US2] Añadir `movimientos_del_sub(sub, *, anio, mes, tipo=None, numero=None)` a `src/core_tarjetas/repositorio.py`: filtra por mes (`substr(fecha_hora,1,7)`) uniendo `movimientos`↔`tarjetas` por `sub`; `tipo` cruza con la tarjeta dueña; `numero` con `normalizar_numero` (sin parciales, `005`) ⇒ ajeno/inexistente da lista vacía (INV-CT7); importe con signo y `id_tx` preservados (`data-model.md` → `MovimientoTarjetaOut.importe`, `MovimientoTarjetaOut.id_tx`). Depende de T006.
- [X] T017 [US2] Añadir `GET /tarjetas/movimientos` a `src/core_tarjetas/server.py` (scope `core:tarjetas:movimientos:leer`, query `anio`/`mes`/`tipo`/`numero`): devuelve `MovimientoTarjetaOut[]` y audita con `periodo=YYYY-MM` + `capacidad` (resultado `ok|sin_movimientos`; INV-CT11). Depende de T008, T016.
- [X] T018 [P] [US2] Extender `tests/integration/test_core_tarjetas_drop_in.py`: handler `consultar_movimientos_tarjeta` end-to-end contra el core real; afirmar coincidencia con el doble, `numero` ajeno⇒`no_pertenece`/vacío y duplicados distinguibles por `id_movimiento`.

**Checkpoint**: tarjetas y movimientos se resuelven contra el core real.

---

## Phase 5: User Story 3 - Pruebas offline con el doble (fake fuera del producto) (Priority: P3)

**Goal**: la suite corre offline con el doble inyectado; ninguna ruta de producto instancia el fake.

**Independent Test**: suite completa en verde sin red; inspección del arranque del MCP confirma que no
referencia `CoreTarjetasFake`.

### Tests for User Story 3

- [X] T019 [P] [US3] Test de unidad `tests/unit/test_mcp_tarjetas_arranque.py`: afirmar que el código fuente de `src/mcp_tarjetas/server.py` NO referencia `CoreTarjetasFake` y que `_construir_core()` devuelve una instancia de `CoreTarjetasHttp` (FR-018 / SC-003, research D6).
- [X] T020 [P] [US3] Ampliar `tests/unit/test_config.py`: `MANUBANK_CORE_FAKE` por defecto `false` y `core_tarjetas_url` por defecto `http://localhost:9001` (apoyo de SC-003).

### Implementation for User Story 3

- [X] T021 [US3] Mantener `CoreTarjetasFake` en `src/mcp_tarjetas/clients/core_tarjetas.py` **solo** para pruebas (no importado por el server) y verificar que las pruebas existentes de tarjetas (`tests/**/test_*tarjetas*.py`) lo **inyectan** directamente en los handlers; ajustar las que dependieran del arranque.
- [X] T022 [US3] Ejecutar `.venv/bin/python -m pytest -q` y corregir regresiones de las pruebas de tarjetas tras el recableado (SC-008).

**Checkpoint**: suite verde offline; fake confinado y verificable.

---

## Phase 6: User Story 4 - Verificación viva de punta a punta (Priority: P4)

**Goal**: el stack sirve tarjetas/movimientos desde el core real durable, con aislamiento intacto.

**Independent Test**: quickstart §4: levantar el stack, consultar vía agente, apagar el core⇒`error_origen`,
modificar dato + reiniciar⇒persiste.

### Implementation for User Story 4

- [X] T023 [US4] Añadir el servicio `core-tarjetas` a `docker-compose.yml` (espejo de `core-cuentas`): build `src/core_tarjetas/docker/Dockerfile`, `MANUBANK_CORE_PORT=9001`, `MANUBANK_CORE_DB_PATH=/data/core_tarjetas.db`, `MANUBANK_CORE_SEED=true`, `MANUBANK_APP_TOKEN_AUDIENCE=manubank-core-tarjetas`, OIDC issuer/client, volumen `core-tarjetas-datos:/data`, **sin puerto de host**, red **`manubank-core`** (FR-013).
- [X] T024 [US4] Recablear `mcp-tarjetas` en `docker-compose.yml`: `MANUBANK_CORE_FAKE: "false"`, `MANUBANK_CORE_TARJETAS_URL: http://core-tarjetas:9001`, `MANUBANK_CORE_OBO: "true"`, añadir red `manubank-core` y `depends_on: core-tarjetas` (research D5).
- [X] T025 [US4] Keycloak `keycloak/realms/manubank-realm.json`: añadir client scope `aud-core-tarjetas` (audience-mapper → `manubank-core-tarjetas`) y scopes `core:tarjetas:leer` / `core:tarjetas:movimientos:leer`; agregarlos a `optionalClientScopes` de `mcp-tarjetas`; registrar el cliente resource-server `manubank-core-tarjetas` (espejo de `manubank-core`). (`data-model.md §6`)
- [X] T026 [P] [US4] Eval estructural (extender `tests/evals/estructurales/`): afirmar que `core-tarjetas` **no** es target del Gateway (Principio X) y no aparece en `gateway/agentgateway/config.yaml`.
- [ ] T027 [US4] Ejecutar la verificación viva del quickstart §4 (SC-002/SC-004/SC-007) y registrar la posture OBO lograda (vivo vs. fallback relajado).
- [X] T028 [US4] Actualizar `WARNING.MD`: registrar **SEC-022** del tramo MCP→core-tarjetas según la posture de T027 (cerrada-por-diseño si OBO vivo; clase SEC-017 ABIERTA/Aceptada, solo prueba, si corre relajado como fallback). Referenciar la spec `[031]`.

**Checkpoint**: todas las historias funcionan de punta a punta.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T029 [P] Actualizar `CLAUDE.md` con las decisiones de `[031]` (paso de mantenimiento del plan): core de tarjetas read-only espejo de `021`; MCP de tarjetas sin rama fake en el arranque (FR-018); tramo MCP→core-tarjetas con OBO `aud=manubank-core-tarjetas`; core en la red `manubank-core`.
- [X] T030 [P] Actualizar `README.md` con los comandos para levantar/probar el core de tarjetas (y la nota de verificación viva del quickstart).
- [X] T031 Ejecutar `.venv/bin/ruff check src tests` y `.venv/bin/black src tests` sobre el módulo nuevo y los archivos tocados.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias.
- **Foundational (Phase 2)**: depende de Setup; **BLOQUEA** todas las historias.
- **US1 (Phase 3)**: depende de Foundational. MVP.
- **US2 (Phase 4)**: depende de Foundational; reutiliza el recableado del MCP de US1 (T012/T013) para el drop-in, pero el core de movimientos es independiente.
- **US3 (Phase 5)**: depende de que el recableado del MCP (T013) exista; valida FR-018.
- **US4 (Phase 6)**: depende de US1+US2 (core completo) para la verificación viva.
- **Polish (Phase 7)**: al final.

### User Story Dependencies

- **US1 (P1)**: tras Foundational. Sin dependencias de otras historias.
- **US2 (P2)**: tras Foundational. Comparte el cliente/server del MCP con US1 (T012/T013); el endpoint del core es independiente.
- **US3 (P3)**: requiere T013 (recableado). Independiente en lo demás.
- **US4 (P4)**: integra todo (despliegue + realm + evals).

### Within Each User Story

- Tests de contrato antes/junto a la implementación del endpoint.
- Método del repositorio antes del endpoint que lo usa.
- Core antes del drop-in del MCP.

### Parallel Opportunities

- T002 (Dockerfile) ∥ con T003–T007 (al ser archivos distintos; T002 no depende de la BD).
- Foundational: T004 (models) ∥ T005 (seguridad) tras/independiente de T003; T006 y T007 dependen de T003.
- US1: T009 (contract) ∥ T014 (drop-in) una vez existan los endpoints; T012 (cliente) ∥ T010 (repo core).
- US2: T015 (contract) ∥ T018 (drop-in).
- US3: T019 ∥ T020 (archivos distintos).
- US4: T026 (eval) ∥ con T023–T025 (archivos distintos).
- Polish: T029 ∥ T030.

---

## Parallel Example: User Story 1

```bash
# Núcleo del core (archivos/áreas distintas):
Task: "T010 [US1] tarjetas_del_sub en src/core_tarjetas/repositorio.py"
Task: "T012 [US1] Elevar CoreTarjetasHttp en src/mcp_tarjetas/clients/core_tarjetas.py"

# Tras tener el endpoint (T011) y el recableado (T013), los tests en paralelo:
Task: "T009 [US1] Contrato GET /tarjetas en tests/contract/test_core_tarjetas_api.py"
Task: "T014 [US1] Drop-in tarjetas en tests/integration/test_core_tarjetas_drop_in.py"
```

---

## Implementation Strategy

### MVP First (User Story 1)

1. Phase 1 (Setup) → Phase 2 (Foundational) → Phase 3 (US1).
2. **STOP y VALIDAR**: el agente ve tarjetas reales del core (no demo); core caído ⇒ `error_origen`.
3. Demo del MVP.

### Incremental Delivery

1. Setup + Foundational → base lista.
2. US1 → tarjetas reales (MVP). 3. US2 → movimientos reales. 4. US3 → suite offline + fake confinado.
5. US4 → verificación viva + aislamiento + ficha de seguridad.

---

## Notes

- Espejo recortado de `src/core_cuentas/` (read-only): sin `servicio.py`, `cliente_oidc.py` ni reservas.
- No se tocan `gateway/agentgateway/config.yaml`, los schemas de las tools ni el system prompt (FR-014).
- Tokenización/enmascarado (`008`/`010`) y saneo de glosa (`016`) permanecen en el borde del MCP (FR-020).
- Confirmar que los tests fallan antes de implementar (donde aplique) y commit por tarea/grupo lógico.
