---

description: "Task list — 021 Core de Cuentas (microservicio FastAPI + SQLite)"
---

# Tasks: Core de Cuentas (microservicio bancario independiente)

**Input**: Design documents from `/specs/021-core-cuentas-fastapi/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/core-cuentas.http.md, quickstart.md

**Tests**: INCLUIDOS. El plan define una suite de contrato/unit/integración y el Principio IX/la disciplina
del repo lo exigen. Escribir los tests antes de (o junto a) la implementación de cada historia.

**Organization**: tareas agrupadas por historia de usuario (US1–US4), implementables y testeables de forma
independiente. El core es un **microservicio interno** espejo de `src/tokenizacion/`; debe ser **drop-in** del
contrato que `CoreCuentasHttp` ya consume (FR-025).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede correr en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: US1–US4; Setup/Foundational/Integración/Polish sin etiqueta

## Path Conventions

Módulo nuevo bajo `src/core_cuentas/`; tests bajo `tests/` en la raíz (contract/unit/integration). Imports
absolutos `src.` (raíz en PYTHONPATH).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: estructura del módulo e imagen.

- [X] T001 Crear la estructura del módulo `src/core_cuentas/` con `__init__.py` y el subdirectorio `src/core_cuentas/docker/` (espejo estructural de `src/tokenizacion/`, per plan.md → Project Structure)
- [X] T002 [P] Crear `src/core_cuentas/docker/Dockerfile` (FROM python:3.11-slim, build context = raíz, deps: `fastapi`,`uvicorn`,`pydantic`,`pyjwt[crypto]`; `COPY src ./src`; `CMD ["python","-m","src.core_cuentas.server"]`; `EXPOSE 9004`), modelado en `src/tokenizacion/docker/Dockerfile`
- [X] T003 [P] Confirmar que no hacen falta dependencias nuevas en `pyproject.toml` (research.md D1: `sqlite3` es stdlib; FastAPI/uvicorn/pyjwt ya están) — tarea de verificación, sin cambios salvo que falte algo

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: BD, modelos, siembra, seguridad resource-server y esqueleto del servidor — base común de TODAS las historias.

**⚠️ CRITICAL**: ninguna historia puede empezar hasta terminar esta fase.

- [X] T004 [P] Crear `src/core_cuentas/models.py` con modelos pydantic **espejo** del contrato (research.md D8): `CuentaOut{numero_cuenta,tipo,moneda,saldo_disponible,estado}`, `MovimientoOut{numero_cuenta,fecha_hora,glosa,moneda,importe,saldo,id_tx?}`, `ReservaIn`/`ReservaRefOut`/`FolioOut`. Constraints canónicos: `data-model.md` → `Cuenta.tipo` (enum `ahorros|corriente`), `Cuenta.estado` (enum `activa|bloqueada|inactiva|cerrada`), `Cuenta.saldo_disponible` (Decimal≥0 serializado como texto), `Movimiento.importe` (Decimal con signo), `Movimiento.id_tx` (str|null), `Reserva.importe` (Decimal>0)
- [X] T005 Crear `src/core_cuentas/db.py`: conexión `sqlite3` a `MANUBANK_CORE_DB_PATH` (default `/data/core_cuentas.db`), creación idempotente del esquema (tablas `cuentas`/`movimientos`/`reservas` + índices per `data-model.md §2`), decimales como texto, reloj no aplica aquí. Durabilidad verificable: `data-model.md` → `INV-C12`
- [X] T006 [P] Crear `src/core_cuentas/seed.py`: datos semilla demo **espejo** de `_datos_demo()`/`_movimientos_demo()` del fake (`data-model.md §6`: `cli-001` 2 cuentas + movimientos oct/nov/dic con el par duplicado por `id_tx`, `cli-002` sin cuentas, `cli-003` cuenta ajena). Siembra **solo si la BD está vacía** (`MANUBANK_CORE_SEED`, FR-022) — depende de T005
- [X] T007 Crear `src/core_cuentas/seguridad.py`: middleware resource-server `verificar_acceso(bearer, *, scope)` que reutiliza `src.shared.seguridad.verificacion.validar_credencial` + `verificador_desde_config(cfg, audiencia="manubank-core")`; **gated** por `MANUBANK_APP_TOKEN_AUDIENCE` (sin ella ⇒ modo prueba sin exigir aud/scope). Resuelve el `sub` del token. Contrato: `contracts/core-cuentas.http.md §0` (`INV-CR1..CR3`)
- [X] T008 Crear `src/core_cuentas/repositorio.py`: acceso a datos sobre `db.py` (cuentas por `sub`, movimientos por `sub`+periodo, CRUD de reservas) con `decimal.Decimal`; pertenencia por `sub` (`INV-C1`), normalización de números con `src.shared.identificadores.normalizar_numero` (sin parciales). Reloj inyectable `ahora` (research.md D9) — depende de T005
- [X] T009 Crear el esqueleto de `src/core_cuentas/server.py`: `FastAPI(...)`, verificador **perezoso** (no en import) + fail-closed en `__main__` (espejo de `src/tokenizacion/server.py`), `uvicorn.run` en `MANUBANK_CORE_HOST`/`MANUBANK_CORE_PORT` (default 0.0.0.0/9004), arranque: crear esquema (T005) + sembrar (T006) — depende de T005, T006, T007
- [X] T010 [P] Cablear auditoría: reutilizar `src/shared/auditoria.py` (sub **hasheado**, campos neutros, sin PII — `INV-C11`/Principio XI); extender `Resultado` **de forma aditiva** solo si falta algún valor del core (p. ej. `reserva_registrada`), sin duplicar el módulo

**Checkpoint**: base lista (BD + esquema + siembra + seguridad + servidor); las historias pueden comenzar.

---

## Phase 3: User Story 1 - Consultar saldo por cuenta (Priority: P1) 🎯 MVP

**Goal**: devolver el saldo de las cuentas del cliente autenticado, solo las suyas.

**Independent Test**: `cli-001` ve sus 2 cuentas; `cli-002` ve `[]`; filtro por `tipo`; cuenta ajena nunca aparece.

- [X] T011 [P] [US1] Contract test `GET /cuentas` en `tests/contract/test_core_cuentas_api.py` (TestClient + BD temporal): 200 con cuentas de `cli-001`, 200 `[]` para `cli-002`, filtro `?tipo=ahorros`, pertenencia (`INV-CR4`/`INV-CR5`, `contracts §1`)
- [X] T012 [US1] Implementar en `src/core_cuentas/repositorio.py` la consulta `cuentas_del_sub(sub, tipo=None)` filtrando por `sub` y, opcional, por `Cuenta.tipo` (`data-model.md` → `Cuenta.tipo`) — depende de T008
- [X] T013 [US1] Implementar el endpoint `GET /cuentas` en `src/core_cuentas/server.py` (scope `core:cuentas:leer` vía `seguridad.verificar_acceso`), serializando `CuentaOut`; cliente sin cuentas ⇒ `[]` (`INV-CR4`) — depende de T009, T012
- [X] T014 [US1] Auditar la consulta de cuentas en `src/core_cuentas/server.py` (ok/sin_cuentas) sin PII (`INV-C11`) — depende de T010, T013

**Checkpoint**: US1 funcional y testeable de forma independiente (MVP).

---

## Phase 4: User Story 2 - Consultar movimientos por cuenta (Priority: P2)

**Goal**: devolver los movimientos de un mes calendario, con signo y saldo, acotable por tipo/número.

**Independent Test**: noviembre de `cli-001` trae movimientos; un mes vacío trae `[]`; `numero` ajeno ⇒ `[]`; duplicados distinguibles por `id_tx`.

- [X] T015 [P] [US2] Contract test `GET /cuentas/movimientos` en `tests/contract/test_core_cuentas_api.py`: mes con datos, mes vacío ⇒ `[]` (`INV-CR6`), `numero` ajeno ⇒ `[]` (`INV-CR7`), par duplicado por `id_tx` distinguible, `importe` con signo (`contracts §2`)
- [X] T016 [US2] Implementar en `src/core_cuentas/repositorio.py` `movimientos_del_sub(sub, anio, mes, tipo=None, numero=None)` filtrando por `sub`, mes calendario, y acotando por `tipo`/`numero` ya validado como propio. Campos canónicos: `data-model.md` → `Movimiento.importe` (con signo), `Movimiento.id_tx` (str|null) — depende de T008
- [X] T017 [US2] Implementar el endpoint `GET /cuentas/movimientos` en `src/core_cuentas/server.py` (scope `core:cuentas:movimientos:leer`), serializando `MovimientoOut`; glosa **cruda** (el saneo es del MCP, Principio VI) — depende de T009, T016
- [X] T018 [US2] Auditar la consulta de movimientos en `src/core_cuentas/server.py` (ok/sin_movimientos, `periodo` YYYY-MM no sensible) sin PII — depende de T010, T017

**Checkpoint**: US1 y US2 funcionan de forma independiente.

---

## Phase 5: User Story 3 - Crear intención de pago / reserva (Priority: P3)

**Goal**: registrar una reserva validando pertenencia y fondos **sin hold**, idempotente, sin mover dinero.

**Independent Test**: registrar con fondos ⇒ `reserva_ref` y saldo intacto; sin fondos ⇒ 409; mismo `payment_id` ⇒ misma `reserva_ref`.

- [X] T019 [P] [US3] Contract/unit test en `tests/contract/test_core_cuentas_api.py` y `tests/unit/test_core_servicio.py`: registrar ⇒ 200 `{reserva_ref}` + saldo **sin cambios** (`INV-C2`/`INV-C4`), fondos insuficientes ⇒ 409 (`INV-C3`/`INV-CR8`), idempotencia por `payment_id` (`INV-C5`)
- [X] T020 [US3] Implementar en `src/core_cuentas/repositorio.py` el CRUD de reservas (insertar/leer por `payment_id`). Constraints canónicos: `data-model.md` → `Reserva.payment_id` (PK/idempotencia), `Reserva.estado` (default `registrada`), `Reserva.importe` (Decimal>0), `Reserva.creado_en`/`Reserva.expira_en` — depende de T008
- [X] T021 [US3] Implementar `src/core_cuentas/servicio.py::registrar(...)`: validar pertenencia del origen (por `sub`) y fondos `saldo_disponible ≥ importe` **sin hold** (`INV-C2`); idempotente por `payment_id` (`INV-C5`); calcular `expira_en = ahora()+TTL` (`data-model.md` → `Reserva.expira_en`, research.md D3) — depende de T020
- [X] T022 [US3] Implementar el endpoint `POST /cuentas/pagos/reservas` en `src/core_cuentas/server.py` (scope `core:pagos:registrar`, `Idempotency-Key`), 409 en fondos insuficientes (`contracts §3`) — depende de T009, T021
- [X] T023 [US3] Auditar el registro de reserva en `src/core_cuentas/server.py` (`referencia`=reserva_ref, `capacidad`=scope; nunca importe/beneficiario/origen) — depende de T010, T022

**Checkpoint**: US1–US3 independientes.

---

## Phase 6: User Story 4 - Aprobar pago con transaccionId / captura (+ cancelación, TTL) (Priority: P4)

**Goal**: capturar una reserva con la instrucción guardada, debitando el saldo, idempotente, respetando TTL; cancelar reservas.

**Independent Test**: capturar con token ⇒ `folio` + saldo debitado; recapturar ⇒ mismo folio sin re-debitar; sin token ⇒ rechazo; reserva vencida ⇒ no captura; cancelar ⇒ cierra (idempotente).

- [X] T024 [P] [US4] Unit tests en `tests/unit/test_core_servicio.py`: captura usa la **instrucción guardada** ignorando datos reenviados (`INV-C7`/SC-005), debita una sola vez e idempotente por `payment_id` (`INV-C6`), revalida fondos en captura ⇒ 409 sin debitar (`INV-C9`), **TTL/expiración** perezosa (`INV-C8`), token de transacción requerido (`INV-C10`)
- [X] T025 [P] [US4] Contract test en `tests/contract/test_core_cuentas_api.py`: `POST .../{payment_id}/captura` ⇒ 200 `{folio}`; recaptura mismo folio; `POST .../{payment_id}/cancelacion` 2xx idempotente (`contracts §4,§5`)
- [X] T026 [US4] Implementar `src/core_cuentas/servicio.py::capturar(...)` en **transacción**: aplicar expiración perezosa si `expira_en ≤ ahora()` (`INV-C8`); exigir `X-Transaction-Token` no vacío (`INV-C10`); revalidar fondos (`INV-C9`); **debitar** `saldo_disponible` del origen y registrar `folio`/estado `capturada` (research.md D4); idempotente (`INV-C6`); ejecutar con la instrucción guardada (`INV-C7`). Estados: `data-model.md §3` — depende de T020, T021
- [X] T027 [US4] Implementar `src/core_cuentas/servicio.py::cancelar(...)`: cerrar reserva `registrada` (terminal), no-op idempotente si ya terminal/inexistente (FR-020) — depende de T020
- [X] T028 [US4] Implementar los endpoints `POST /cuentas/pagos/reservas/{payment_id}/captura` (scope `core:pagos:capturar`) y `POST .../cancelacion` (scope `core:pagos:cancelar`) en `src/core_cuentas/server.py`; 409 en fondos insuficientes; reserva expirada/cerrada/inexistente ⇒ 4xx (`contracts §4,§5`, D7) — depende de T009, T026, T027
- [X] T029 [US4] Auditar captura y cancelación en `src/core_cuentas/server.py` (`referencia`=folio) sin PII (`INV-C11`) — depende de T010, T028

**Checkpoint**: las 4 historias funcionan de forma independiente (core completo vía TestClient).

---

## Phase 7: Integración MCP↔core y frontera (Principio X)

**Purpose**: drop-in del MCP contra el core real, transporte OBO, red privada y realm. Cross-cutting.

- [X] T030 Actualizar `src/mcp_cuentas/clients/core_cuentas.py::CoreCuentasHttp`: añadir `delegado: ProveedorTokenDelegado | None` y `core_audiencia="manubank-core"`; cuando hay `delegado`, adjuntar `Authorization: Bearer <token delegado>` (reemplaza el JWT crudo) en las 5 operaciones; mapeo HTTP↔excepciones intacto (409→`FondosInsuficientes`, otros→`CoreNoDisponible`, research.md D7). Única excepción de FR-025
- [X] T031 Actualizar `src/mcp_cuentas/server.py`: añadir `_construir_core()` que cablea el `delegado` **gated** (como `_construir_tokenizador`): con `token_exchange_url` + `oidc_client_id` ⇒ `TokenExchangeHttp` (requester=`mcp-cuentas`, `aud=manubank-core`, scope por capacidad); si no ⇒ `None` (manda el JWT como hoy). Reemplaza `_core = CoreCuentasFake()/CoreCuentasHttp(...)` — depende de T030
- [X] T032 [P] Contract test `tests/contract/test_core_resource_server.py` (Principio X): token ausente/firma inválida ⇒ 401; `aud` ajena ⇒ 401 (`INV-CR2`); scope ausente ⇒ 403 (`INV-CR3`); **sin tocar la BD**, fail-closed — usa `ProveedorTokenDelegadoFake`/`VerificadorSinFirma`
- [X] T033 Integration test `tests/integration/test_core_drop_in.py`: `CoreCuentasHttp` del MCP contra el core real por transporte `TestClient` (inyectando el client httpx); valida las 5 operaciones y la idempotencia end-to-end (FR-025) — depende de T030
- [X] T034 [P] Añadir al realm `keycloak/realms/manubank-realm.json`: cliente `manubank-core`, clientScope `aud-core` (audience-mapper → `aud=manubank-core`) y los scopes de capacidad del core (`core:cuentas:leer`, `core:cuentas:movimientos:leer`, `core:pagos:registrar`, `core:pagos:capturar`, `core:pagos:cancelar`); `mcp-cuentas` gana esos scopes como `optional` + token-exchange hacia `manubank-core` (research.md D5/D6)
- [X] T035 Añadir a `docker-compose.yml` el servicio `core-cuentas` (build `src/core_cuentas/docker/Dockerfile`, **sin** `ports:`, red privada nueva `manubank-core`, volumen durable para `/data`, env OIDC + `MANUBANK_APP_TOKEN_AUDIENCE=manubank-core`); multi-homear `keycloak` en `manubank-core`; declarar la red `manubank-core`; **flip** de `mcp-cuentas`: `MANUBANK_CORE_FAKE=false` + `MANUBANK_CORE_CUENTAS_URL=http://core-cuentas:9004` + unir `mcp-cuentas` a `manubank-core` (research.md D10)
- [X] T036 [P] Verificar que el core **no** es target del Gateway: `gateway/agentgateway/config.yaml` sin cambios y la eval estructural `tests/evals/estructurales/test_gateway_config.py` sigue verde (`INV-CR9`, Principio X)

**Checkpoint**: el MCP consulta el core real sin cambios en handlers/tools/agente; frontera X intacta.

---

## Phase 8: Polish & Cross-Cutting Concerns

- [X] T037 Registrar **SEC-017** en `WARNING.MD` (Aceptada/temporal, clase SEC-002/005): el canje OBO MCP→core corre fake/relajado en el *demo*; diseño cerrado y cubierto por tests offline (research.md D6)
- [X] T038 Actualizar `CLAUDE.md` con las decisiones transversales de esta feature, **una línea por decisión** con prefijo `[021]` (core como microservicio interno espejo del vault; contrato HTTP del core como fuente de compatibilidad; canje OBO MCP→core con `aud=manubank-core`; red `manubank-core`; expiración perezosa de reservas con TTL propio; captura que debita saldo). Solo info transversal
- [X] T039 [P] Actualizar `.env.example` con las variables nuevas del core (`MANUBANK_CORE_DB_PATH`, `MANUBANK_CORE_SEED`, `MANUBANK_CORE_RESERVA_TTL_SEGUNDOS`, `MANUBANK_CORE_HOST/PORT`) — `data-model.md §5`
- [X] T040 [P] Actualizar `README.md` con los comandos para correr y testear el core (quickstart.md §2–§3) y el flujo drop-in en Docker
- [X] T041 Ejecutar la validación de `quickstart.md` (tests del core + drop-in en Docker + verificación de frontera y durabilidad) y la suite completa `pytest -q` + `ruff check` + `black`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (P1)**: sin dependencias.
- **Foundational (P2)**: tras Setup — **bloquea** todas las historias.
- **US1–US4 (P3–P6)**: tras Foundational. Secuencia natural por prioridad (P1→P4); US4 (captura) depende de US3 (reserva) por el dominio.
- **Integración/Frontera (P7)**: tras tener el core funcional (US1–US4) para el drop-in; T034/T035/T036 (infra) pueden adelantarse en paralelo salvo T033 (depende de T030).
- **Polish (P8)**: al final.

### User Story Dependencies

- **US1 (P1)**: independiente (solo Foundational).
- **US2 (P2)**: independiente (solo Foundational).
- **US3 (P3)**: independiente (solo Foundational).
- **US4 (P4)**: depende de **US3** (necesita una reserva para capturar) — acoplamiento de dominio legítimo.

### Within Each User Story

- Tests antes o junto a la implementación; repositorio → servicio → endpoint → auditoría.

### Parallel Opportunities

- Setup: T002, T003 en paralelo.
- Foundational: T004, T006, T010 en paralelo (archivos distintos); T005 antes de T006/T008/T009; T007 independiente.
- Tests de contrato por historia ([P]) en paralelo con la escritura de sus pares.
- Infra de P7 (T034, T036) en paralelo.

---

## Parallel Example: Foundational

```bash
Task: "Crear src/core_cuentas/models.py (T004)"
Task: "Crear src/core_cuentas/seed.py (T006, tras db.py)"
Task: "Cablear auditoría reutilizando shared/auditoria.py (T010)"
```

## Parallel Example: User Story 1

```bash
Task: "Contract test GET /cuentas en tests/contract/test_core_cuentas_api.py (T011)"
# luego implementación: T012 → T013 → T014
```

---

## Implementation Strategy

### MVP First (US1)

1. Phase 1 Setup → 2. Phase 2 Foundational → 3. Phase 3 US1 (saldo) → **validar** `GET /cuentas` por TestClient.

### Incremental Delivery

Foundational → US1 (saldo) → US2 (movimientos) → US3 (reserva) → US4 (captura/cancelación/TTL) → Integración (drop-in + frontera) → Polish. Cada historia es un incremento testeable; la integración demuestra el reemplazo del fake sin tocar el MCP (salvo el transporte).

---

## Notes

- `[P]` = archivos distintos, sin dependencias pendientes.
- El core es **drop-in**: el objetivo de P7 es que el MCP no cambie salvo el transporte de credencial (FR-025).
- La glosa se almacena/devuelve **cruda**; el saneo sigue en el MCP (SEC-004 sin cambios).
- Verificar los tests antes de implementar; commitear por tarea o grupo lógico.
- Mantener verde la eval estructural del Gateway (core no es target, Principio X).
