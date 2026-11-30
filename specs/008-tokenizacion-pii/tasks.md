---
description: "Task list — Servicio de tokenización genérico de PII [008]"
---

# Tasks: Servicio de tokenización genérico de PII

**Input**: Design documents from `specs/008-tokenizacion-pii/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: INCLUIDOS. El proyecto es fake-first y la constitución exige evals (Principio IX); el
spec/quickstart piden pruebas unitarias, de contrato, de integración (cierre SEC-001/003) y evals.

**Organization**: por user story (spec.md). US1/US2 = P1; US3/US4 = P2.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: paralelizable (archivos distintos, sin dependencias pendientes).
- **[Story]**: US1..US4 en fases de historia; Setup/Foundational/Polish sin etiqueta.

## Path Conventions

Single project: `src/`, `tests/` en la raíz. Imports absolutos `src.`. Español en código/comentarios.

---

## Phase 1: Setup

- [X] T001 Añadir dependencias `redis>=5`, `fastapi`, `uvicorn` a `pyproject.toml` (sección `dependencies`) y reinstalar con `.venv/bin/python -m pip install -e ".[dev]"` (research.md D1/D2)
- [X] T002 [P] Añadir variables de configuración a `src/shared/config.py` y a `Config`: `MANUBANK_TOKENIZACION_URL`, `MANUBANK_TOKENIZACION_FAKE` (default `true`), `MANUBANK_TOKENIZACION_APP_TOKEN`, `MANUBANK_REDIS_URL`, `MANUBANK_TOKEN_TTL_SEGUNDOS` (900), `MANUBANK_CONVERSACION_TTL_SEGUNDOS` (3600), `MANUBANK_CONVERSACION_TTL_ABS_SEGUNDOS` (28800) — cita `data-model.md` §5
- [X] T003 [P] Reflejar las nuevas variables `MANUBANK_TOKENIZACION_*` / `MANUBANK_REDIS_URL` / `MANUBANK_*_TTL_*` en `.env.example`
- [X] T004 [P] Crear el esqueleto del módulo: `src/tokenizacion/__init__.py` y el directorio `src/tokenizacion/docker/`

---

## Phase 2: Foundational (bloquea todas las historias)

**Objetivo**: piezas transversales del vault que TODAS las historias usan. No constituyen una historia completa por sí solas.

- [X] T005 [P] Crear modelos pydantic en `src/tokenizacion/models.py`: `SolicitudEmitir`/`ItemEmitir`, `RespuestaEmitir`/`ItemEmitido`, `SolicitudResolver`/`RespuestaResolver`, `Error` — cita `data-model.md` `ItemEmitir.ref` (≤32, único por lote), `ItemEmitir.valor` (1..64), `ItemEmitido.id_ref` (patrón `^{prefijo}_[A-Za-z0-9_-]{22,}$`), `Error.codigo` (enum)
- [X] T006 [P] Implementar enmascarado determinista en `src/tokenizacion/enmascarado.py` (revelar ≤ últimos 4 del valor normalizado, por tipo; reutilizar el criterio de `src/shared/identificadores.py`) — cita `data-model.md` §6 (`mostrar`) / research.md D4
- [X] T007 [P] Implementar generación de `id_ref` y mapa de scopes en `src/tokenizacion/referencias.py` (`secrets.token_urlsafe`, prefijo por tipo `acct`/`card`/`cust`, scopes `tokens:{tipo}:{emitir|resolver}`) — cita `data-model.md` `ItemEmitido.id_ref` y §1.6 / research.md D3/D5
- [X] T008 Implementar el almacén en memoria en `src/tokenizacion/almacen.py`: `AlmacenEnMemoria` con **reloj inyectado** (`ahora: datetime` por operación) y hashing de partición `p = sha256(sub|azp|conversacionId)`; definir la interfaz de almacén que consumirá el vault — cita `data-model.md` §1.4 / research.md D2/D6
- [X] T009 Crear el esqueleto del vault en `src/tokenizacion/vault.py`: clase `VaultTokenizacion` con helper de partición y firmas de `emitir`/`resolver`/`cerrar_conversacion` (la lógica de cada una se implementa en su historia) — cita `data-model.md` §1.4
- [X] T010 [P] Definir el Protocolo `ClienteTokenizacion` y la clase `TokenizacionHttp` (httpx) en `src/shared/tokenizacion_cliente.py` (métodos `emitir`/`resolver`; fallo de red se propaga para que el MCP lo mapee a `error_origen`)
- [X] T011 [P] Implementar `TokenizacionFake` en `src/tokenizacion/cliente_fake.py` (implementa `ClienteTokenizacion` ejecutando el vault sobre `AlmacenEnMemoria`, sin HTTP) — research.md D6

**Checkpoint**: modelos, almacén en memoria, id_ref, enmascarado, cliente (Http+Fake) y esqueleto del vault listos.

---

## Phase 3: User Story 1 — El MCP oculta el valor antes de exponerlo (Priority: P1) 🎯 MVP

**Goal**: emitir una referencia opaca + valor enmascarado para cualquier PII, idempotente por conversación y en lote atómico.

**Independent Test**: emitir un valor y verificar `id_ref` opaco (no derivable), `mostrar` enmascarado y ausencia del valor original en la respuesta; reemitir ⇒ mismo `id_ref`.

- [X] T012 [P] [US1] Tests unitarios de `emitir` en `tests/unit/test_tokenizacion_vault.py`: id_ref opaco (INV-T1), idempotencia por conversación (INV-T2), `mostrar` últimos 4 (INV-T3), lote atómico (INV-T10), scope por tipo (INV-T11)
- [X] T013 [US1] Implementar `VaultTokenizacion.emitir` en `src/tokenizacion/vault.py`: índice de idempotencia `valor→id_ref` por partición, lote atómico (rechazo total si `ref` duplicado o `valor` inválido), llamada a `enmascarado` y `referencias`, verificación de scope — cita `data-model.md` §1.1/§1.2; contracts/tokenizacion.servicio.md INV-T1/T2/T3/T10/T11
- [X] T014 [US1] Implementar `POST /v1/tokens` en `src/tokenizacion/server.py` (FastAPI+uvicorn): extraer la terna de `X-User-Token` vía `src/shared/seguridad/contexto.py`, scope del `Authorization: Bearer`, mapear errores a `Error` genérico (FR-022) — contracts/tokenizacion.servicio.md
- [X] T015 [P] [US1] Implementar `TokenizacionHttp.emitir` en `src/shared/tokenizacion_cliente.py` y `TokenizacionFake.emitir` en `src/tokenizacion/cliente_fake.py`
- [X] T016 [P] [US1] Test de contrato de emisión en `tests/contract/test_tokenizacion_servicio.py` (INV-T1/T2/T3/T10/T11)

**Checkpoint**: el vault emite referencias opacas + enmascarado; cubierto por unit + contrato.

---

## Phase 4: User Story 2 — El MCP resuelve la referencia para operar (Priority: P1)

**Goal**: resolver un `id_ref` vigente al valor original (uso interno), con respuesta indistinguible ante inválido/expirado/ajeno.

**Independent Test**: emitir→resolver recupera el valor; `id_ref` inexistente/ajeno/otra conversación ⇒ misma respuesta de error.

- [X] T017 [P] [US2] Tests unitarios de `resolver` en `tests/unit/test_tokenizacion_vault.py`: valor original (INV-T4), anti-enumeración única (INV-T5), aislamiento por partición (INV-T6)
- [X] T018 [US2] Implementar `VaultTokenizacion.resolver` en `src/tokenizacion/vault.py`: operar solo dentro de la partición; cualquier fallo ⇒ `TOKEN_NO_VALIDO` indistinguible; el `valor` nunca marcado como retornable al agente — contracts/tokenizacion.servicio.md INV-T4/T5/T6; `data-model.md` §1.3
- [X] T019 [US2] Implementar `POST /v1/tokens/resolve` en `src/tokenizacion/server.py` (404 `TOKEN_NO_VALIDO` genérico; scope `tokens:{tipo}:resolver`) — contracts/tokenizacion.servicio.md
- [X] T020 [P] [US2] Implementar `TokenizacionHttp.resolver` en `src/shared/tokenizacion_cliente.py` y `TokenizacionFake.resolver` en `src/tokenizacion/cliente_fake.py`
- [X] T021 [P] [US2] Test de contrato de resolución + anti-enumeración en `tests/contract/test_tokenizacion_servicio.py` (INV-T4/T5/T6)

**Checkpoint**: ciclo emitir→resolver completo y aislado por partición.

---

## Phase 5: User Story 3 — Las referencias expiran y la conversación se revoca (Priority: P2)

**Goal**: TTL fijo de 15 min por referencia + TTL de conversación (deslizante + tope); cierre idempotente que revoca todo.

**Independent Test**: con reloj inyectado, a los 15 min la referencia no resuelve; cerrar la conversación revoca todas sus referencias; el cierre es idempotente.

- [X] T022 [P] [US3] Tests unitarios de vigencia en `tests/unit/test_tokenizacion_vault.py`: TTL 15 min fijo con reloj (INV-T7), "gana el menor" conversación vs referencia (INV-T8), cierre idempotente (INV-T9)
- [X] T023 [US3] Implementar la semántica de TTL en `src/tokenizacion/vault.py` y `src/tokenizacion/almacen.py`: 15 min fijo desde emisión por referencia + TTL de conversación deslizante con tope absoluto; resolver exige conversación viva — cita `data-model.md` §1.4 / research.md D2/D2b; INV-T7/T8
- [X] T024 [US3] Implementar `AlmacenRedis` en `src/tokenizacion/almacen.py`: claves `tok:`/`idem:`/`conv:`/`convset:` con TTL nativo y `SET NX`; operaciones de lote con pipeline — cita `data-model.md` §1.4 / research.md D2
- [X] T025 [US3] Implementar `VaultTokenizacion.cerrar_conversacion` y `DELETE /v1/conversations/{id}` en `src/tokenizacion/server.py` (204 idempotente, no revela existencia, scope `conversaciones:revocar`) — contracts/tokenizacion.servicio.md INV-T9
- [X] T026 [P] [US3] Tests de cierre/TTL en `tests/contract/test_tokenizacion_servicio.py` (lógica con `AlmacenEnMemoria`; Redis se valida en quickstart B)

**Checkpoint**: servicio de tokenización completo (emitir/resolver/expirar/revocar) con almacén en memoria y Redis.

---

## Phase 6: User Story 4 — Integración en cuentas/tarjetas y el agente ve `{id_ref, mostrar}` (Priority: P2) → cierra SEC-001/003

**Goal**: `consultar_cuentas`/`consultar_tarjetas` tokenizan y devuelven `id_ref`+`mostrar` en vez del número en claro; el agente conserva y presenta el enmascarado.

**Independent Test**: la salida de ambas tools no contiene el número en claro y sí `id_ref`+`mostrar`; los tests objetivo de SEC-001/003 pasan.

- [X] T027 [P] [US4] Modificar `ResumenCuenta` en `src/mcp_cuentas/models.py`: sustituir `numero_cuenta` (en claro) por `id_ref` + `mostrar` — cita `data-model.md` `ResumenCuenta.id_ref`, `ResumenCuenta.mostrar` (§2.1)
- [X] T028 [P] [US4] Modificar `ResumenTarjeta` en `src/mcp_tarjetas/models.py`: sustituir `numero_tarjeta` (PAN) por `id_ref` + `mostrar`; flags intactos — cita `data-model.md` `ResumenTarjeta.id_ref`, `ResumenTarjeta.mostrar` (§2.2)
- [X] T029 [US4] Añadir el paso "tokenizar" al orden fijo en `src/mcp_cuentas/handlers/consultar_cuentas.py` (lote atómico tras consultar core; fallo del vault ⇒ `error_origen`, nunca fallback en claro) — contracts/mcp-cuentas.consultar_cuentas.md INV-M1..M4
- [X] T030 [US4] Añadir el paso "tokenizar" en `src/mcp_tarjetas/handlers/consultar_tarjetas.py` — contracts/mcp-tarjetas.consultar_tarjetas.md INV-M1..M5
- [X] T031 [US4] Inyectar `ClienteTokenizacion` (toggle Http|Fake por `MANUBANK_TOKENIZACION_FAKE`) en `src/mcp_cuentas/server.py` y `src/mcp_tarjetas/server.py`, y pasarlo a los handlers — cita `data-model.md` §5
- [X] T032 [P] [US4] Actualizar la **descripción** de las tools en `src/agent/tools/consultar_cuentas.py` y `src/agent/tools/consultar_tarjetas.py` (datos: referencia `id_ref` + número enmascarado; sin nombrar el servicio) — contracts/agent-tool.consultar_cuentas-tarjetas.md INV-A4 (no tocar `system_prompt.md`, INV-A5)
- [X] T033 [US4] Actualizar `tests/conftest.py`: inyectar `TokenizacionFake` en `McpClientFake` y `McpTarjetasClientFake` (handlers reales con vault en memoria)
- [X] T034 [US4] Actualizar `tests/integration/test_sec001_datos_en_claro.py`: quitar `xfail`, afirmar que el número completo NO aparece y que hay `id_ref`+`mostrar` (cierra SEC-001) — INV-A1
- [X] T035 [P] [US4] Actualizar `tests/integration/test_sec003_datos_en_claro.py` análogamente (cierra SEC-003)
- [X] T036 [P] [US4] Actualizar expectativas en `tests/integration/test_consulta_cuentas.py` y `tests/integration/test_consulta_tarjetas.py` (datos con `id_ref`+`mostrar`, sin número en claro; estados sin cambios)
- [X] T037 [P] [US4] Añadir eval estructural en `tests/evals/estructurales/`: salida de las tools sin PII y con `id_ref`+`mostrar`; `system_prompt.md` intacto (Principio I)

**Checkpoint**: SEC-001 y SEC-003 cerradas por prueba; el agente recibe referencias, no números.

---

## Phase 7: Polish & Cross-Cutting

- [X] T038 [P] Añadir servicios `redis` y `tokenizacion` + red privada `manubank-vault` a `docker-compose.yml` (compartida por mcp-cuentas, mcp-tarjetas, tokenizacion, redis; NO el agente ni el gateway; sin puerto de host para el vault/redis) — plan.md Project Structure
- [X] T039 [P] Crear `src/tokenizacion/docker/Dockerfile` (build context = raíz; instala fastapi+uvicorn+redis; `CMD` uvicorn sobre `src.tokenizacion.server`)
- [X] T040 [P] Añadir eval/prueba en `tests/evals/estructurales/` que verifique que el vault NO es target en `gateway/agentgateway/config.yaml` (Principio X / INV-T15 / SC-006)
- [X] T041 Actualizar `WARNING.MD`: SEC-001 y SEC-003 → `Cerrada` (con fecha y referencia a `[008]`); alta de **SEC-005** (Media, MCP→vault sin token de aplicación verificado en prueba, análoga a SEC-002); nota aditiva en SEC-004 (gap del selector de movimientos)
- [X] T042 Actualizar `CLAUDE.md` con las decisiones `[008]` (una línea por decisión: vault interno nunca en el Gateway; cliente transversal `shared/tokenizacion_cliente.py` Http+Fake + toggle `MANUBANK_TOKENIZACION_FAKE`; paso "tokenizar" en el orden fijo del handler; `ResumenCuenta`/`ResumenTarjeta` exponen `id_ref`+`mostrar`; red `manubank-vault`; cierre SEC-001/003 y alta SEC-005) — paso de mantenimiento del plan
- [X] T043 [P] Pasar lint/formato: `.venv/bin/ruff check src tests --fix` y `.venv/bin/black src tests`
- [X] T044 Ejecutar `.venv/bin/python -m pytest -q` y la validación offline del `quickstart.md` (A); confirmar SEC-001/003 cerradas y evals en verde

---

## Dependencies & Execution Order

- **Setup (Phase 1)** → antes de todo.
- **Foundational (Phase 2)** → bloquea todas las historias. Depende de Setup.
- **US1 (Phase 3)** depende de Foundational. **MVP**.
- **US2 (Phase 4)** depende de Foundational; usa `emitir` (US1) en sus pruebas → tras US1.
- **US3 (Phase 5)** depende de US1/US2 (TTL afecta emitir y resolver) + `AlmacenRedis`.
- **US4 (Phase 6)** depende de US1 (solo necesita `emitir`); independiente de US2/US3. Cierra SEC-001/003.
- **Polish (Phase 7)** tras las historias incluidas; T041/T042 tras US4; T044 al final.

Camino mínimo para cerrar SEC-001/003: **Setup → Foundational → US1 → US4** (US2/US3 completan el servicio).

## Parallel Opportunities

- Setup: T002, T003, T004 en paralelo (archivos distintos).
- Foundational: T005, T006, T007, T010, T011 en paralelo; T008→T009 secuencial (vault usa almacén).
- US1: T012 y T016 (tests) en paralelo; T015 en paralelo a T014; T013 antes de T014/T015.
- US4: T027, T028, T032, T035, T036, T037 en paralelo (archivos distintos); T029/T030/T031/T033/T034 según dependencias de handler/server/conftest.
- Polish: T038, T039, T040, T043 en paralelo.

## Independent Test Criteria (resumen)

- **US1**: emitir ⇒ `id_ref` opaco + `mostrar`; sin valor original; reemisión idempotente.
- **US2**: emitir→resolver ⇒ valor original; inválido/ajeno/expirado ⇒ respuesta indistinguible.
- **US3**: a los 15 min no resuelve; cierre revoca todo; cierre idempotente.
- **US4**: salida de tools sin número en claro, con `id_ref`+`mostrar`; SEC-001/003 pasan.

## Suggested MVP Scope

**Setup + Foundational + US1**. Entrega el vault emitiendo referencias opacas con enmascarado. Para
el cierre visible de SEC-001/003 añadir **US4** (integración en cuentas/tarjetas). US2 y US3 completan
resolución y vigencia/revocación.
