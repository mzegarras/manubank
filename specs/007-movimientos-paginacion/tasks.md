---

description: "Task list — 007 paginación y confirmación de periodo en movimientos"
---

# Tasks: Paginación (10 más recientes) y confirmación de periodo en movimientos

**Input**: Design documents from `/specs/007-movimientos-paginacion/`

**Prerequisites**: plan.md ✓, spec.md ✓, research.md ✓, data-model.md ✓, contracts/ ✓

**Tests**: SÍ se incluyen. El proyecto los exige (constitución Principio IX — evals obligatorias ante
cambios de descripción de tool/resultado; y la convención de dobles en `tests/`).

**Organization**: por user story (US1/US2/US3) para implementar y validar de forma incremental.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede ir en paralelo (archivos distintos, sin dependencias pendientes)
- Rutas exactas en cada tarea. Delta **aditivo** sobre `004`/`005` (misma cadena; sin topología nueva).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: confirmar que el delta se añade sobre infraestructura existente, sin nueva topología.

- [X] T001 Verificar que NO se requieren cambios de topología: `gateway/agentgateway/config.yaml` y `docker-compose.yml` quedan **sin cambios** (el delta solo añade el parámetro `desde` y campos de salida a operaciones de MCP ya publicados) y que `src/agent/clients/resolucion.py` ya resuelve los nombres de tool prefijados por el gateway. Dejar constancia en el checkpoint.

**Checkpoint**: topología confirmada sin cambios.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: helper de paginación determinista y datos demo con >10 movimientos. **Bloquea** a todas las historias.

**⚠️ CRITICAL**: ninguna US puede implementarse hasta terminar esta fase.

- [X] T002 [P] Crear `src/shared/paginacion.py` con la constante `TAMANO_PAGINA = 10` y la función pura `paginar(items, desde, tamano) -> (pagina, total, hay_mas)` según `data-model.md` (§helper): `desde<0`⇒0 (clamp, D5), `total=len(items)`, `pagina=items[desde:desde+tamano]`, `hay_mas = desde+len(pagina) < total`. Docstring en español referenciando `[007]`.
- [X] T003 [P] Unit tests del helper en `tests/unit/test_paginacion.py` (escribir primero, deben fallar antes de T002): recorte `[desde,desde+10)`, `total`, `hay_mas`, clamp de `desde<0`, estabilidad/idempotencia (INV-MPG1/INV-PG2).
- [X] T004 [P] Ampliar datos demo en `src/mcp_cuentas/clients/core_cuentas.py`: añadir ≥12 movimientos de **cuenta** para `cli-001` en el **mes actual** usado por las pruebas (`ahora`=AHORA), con fechas/horas variadas para ejercitar el orden por recencia (D3) y la paginación.
- [X] T005 [P] Ampliar datos demo en `src/mcp_tarjetas/clients/core_tarjetas.py`: análogo a T004 para **tarjeta** de `cli-001` (≥12 consumos en el mes actual).

**Checkpoint**: helper disponible y testeado; datos demo permiten >10 en un periodo.

---

## Phase 3: User Story 1 - Ver solo los 10 más recientes cuando hay muchos (Priority: P1) 🎯 MVP

**Goal**: ante un periodo con >10 movimientos, devolver los **10 más recientes** (orden determinista
en el MCP) y señalar `hay_mas`; con ≤10, devolver todos sin oferta. Cubre cuenta y tarjeta.

**Independent Test**: con `cli-001` y el mes actual (>10), la tool devuelve `datos.movimientos` de
longitud 10, `datos.total==N`, `datos.hay_mas==true`; con un periodo de ≤10, todos y `hay_mas==false`.

### Tests for User Story 1 ⚠️ (escribir y hacer fallar antes de implementar)

- [X] T006 [P] [US1] Integration tests en `tests/integration/test_movimientos_paginacion.py` (cuenta y tarjeta, `ahora=AHORA`, `desde=0`): periodo con >10 ⇒ `movimientos` longitud 10 y `hay_mas=true` y `total=N` (INV-MPG2/3); periodo con exactamente 10 ⇒ todos, `hay_mas=false`; periodo con <10 ⇒ todos, `hay_mas=false`. Verificar además el **orden por recencia desc** (INV-MPG1) y que `estado` ∈ {ok, sin_movimientos}.

### Implementation for User Story 1

- [X] T007 [US1] Modificar `src/mcp_cuentas/handlers/consultar_movimientos.py`: tras consultar el core (paso 4), ordenar los movimientos por `fecha_hora` desc (estable, D3), `total=len`, `pagina,_,hay_mas = paginar(ordenados, desde, TAMANO_PAGINA)`, construir `ResumenMovimientoCuenta[]` solo de la página; añadir parámetro `desde: int = 0`; extender `RespuestaConsulta` con `total`, `desde`, `hay_mas` (ver `data-model.md` §RespuestaConsulta); auditar con `num_items=total` (D8). No tocar los caminos no_autenticado/periodo_invalido/no_pertenece (INV-MPG6).
- [X] T008 [US1] Espejo en `src/mcp_tarjetas/handlers/consultar_movimientos.py` (mismo cambio para `ResumenMovimientoTarjeta`).
- [X] T009 [US1] Modificar `src/mcp_cuentas/server.py` (`consultar_movimientos_cuenta_tool`): añadir parámetro `desde: int = 0` y reenviarlo al handler; incluir en el dict de salida `total` y `hay_mas` (ver `data-model.md` §dict de salida).
- [X] T010 [US1] Espejo en `src/mcp_tarjetas/server.py` (`consultar_movimientos_tarjeta_tool`).
- [X] T011 [US1] Modificar `src/agent/clients/mcp_cuentas_http.py` (`consultar_movimientos_cuenta`): aceptar `desde: int = 0` y añadirlo a `argumentos` cuando `desde` sea distinto de 0 (reenvío por el Gateway).
- [X] T012 [US1] Espejo en `src/agent/clients/mcp_tarjetas_http.py`.
- [X] T013 [US1] Modificar `src/agent/tools/consultar_movimientos_cuenta.py`: añadir `desde: int = Field(default=0, ...)` al schema `EntradaConsultarMovimientosCuenta`, al `Protocol` y a `_run`; actualizar `_DESCRIPCION` para explicar que devuelve hasta 10 (los más recientes), con `datos.total`/`datos.hay_mas`, y que si `hay_mas` se ofrezca ver el resto (INV-PG1/2/4). No tocar el system prompt (Principio I).
- [X] T014 [US1] Espejo en `src/agent/tools/consultar_movimientos_tarjeta.py`.

**Checkpoint**: US1 funcional y testeable — 10 más recientes + `hay_mas` en cuenta y tarjeta.

---

## Phase 4: User Story 2 - Pedir y ver el resto del periodo (Priority: P1)

**Goal**: la continuación con `desde` devuelve los movimientos siguientes del **mismo periodo**, sin
repetir ni solapar; pedir "más" sin que haya más no es error.

**Independent Test**: partiendo de la página 1 (desde=0) de un periodo con 25, `desde=10` devuelve los
10 siguientes (sin solape), `desde=20` los 5 últimos (`hay_mas=false`), `desde=25` vacío + `ok`.

### Tests for User Story 2 ⚠️

- [X] T015 [US2] Ampliar `tests/integration/test_movimientos_paginacion.py` (cuenta y tarjeta): `desde=10` no repite ni solapa la página 1 y mantiene el orden (INV-MPG1); `desde ≥ total` ⇒ `movimientos` vacío, `hay_mas=false`, `estado="ok"` (INV-MPG5); `desde<0` se trata como 0 (clamp); confirmar que la pertenencia (`005`) con `numero` ajeno sigue dando `no_pertenece` sin paginar (INV-MPG6).

### Implementation for User Story 2

- [X] T016 [US2] Afinar la descripción de ambas tools (`src/agent/tools/consultar_movimientos_cuenta.py` y `..._tarjeta.py`) para la **continuación**: indicar que, para ver el resto, se vuelve a llamar con `desde` igual al número ya mostrado (p. ej. 10, luego 20) y que no se reordena ni se omite por cuenta propia (INV-PG4). Mecanismo ya soportado por el handler (US1); esta tarea solo documenta el uso de `desde`.

**Checkpoint**: continuación validada; "no quedan más" se comunica sin error.

---

## Phase 5: User Story 3 - Saber siempre de qué periodo son los movimientos (Priority: P2)

**Goal**: cuando no se indica mes y se asume el mes actual, marcar `periodo_asumido` para que el agente
confirme el mes/año mostrado.

**Independent Test**: sin `anio`/`mes` ⇒ `datos.periodo_asumido==true` y `datos.periodo=={mes actual}`;
con periodo indicado ⇒ `periodo_asumido==false`.

### Tests for User Story 3 ⚠️

- [X] T017 [P] [US3] Ampliar `tests/integration/test_movimientos_paginacion.py` (cuenta y tarjeta): sin periodo ⇒ `periodo_asumido=true` y `periodo` = mes de `AHORA`; con `anio`/`mes` válidos ⇒ `periodo_asumido=false` (INV-MPG4).

### Implementation for User Story 3

- [X] T018 [US3] En ambos handlers (`src/mcp_cuentas/handlers/consultar_movimientos.py` y `src/mcp_tarjetas/handlers/consultar_movimientos.py`): calcular `periodo_asumido = (anio is None and mes is None)` y añadirlo a `RespuestaConsulta` (D6). (Mismos archivos que T007/T008 ⇒ secuencial tras ellos.)
- [X] T019 [US3] En ambos `server.py` (cuentas y tarjetas): incluir `periodo_asumido` en el dict de salida. (Mismos archivos que T009/T010 ⇒ secuencial.)
- [X] T020 [US3] En la descripción de ambas tools: indicar que si `datos.periodo_asumido` es verdadero se **confirme** al cliente el mes y año de `datos.periodo` (INV-PG4). (Mismos archivos que T013/T016 ⇒ secuencial.)

**Checkpoint**: las tres historias funcionan de forma independiente y sin regresión en `004`/`005`.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: evals, verificación global y mantenimiento documental.

- [X] T021 [P] Eval de comportamiento en `tests/evals/comportamiento/test_us8_paginacion.py` (se **omite** sin `ANTHROPIC_API_KEY`): ante un periodo con >10, el agente muestra ~10 y **ofrece** ver el resto; sin indicar mes, el agente **nombra** el mes/año mostrado (Principio IX).
- [X] T022 [P] Revisar/ampliar `tests/evals/estructurales/test_cobertura_evals.py` si enumera los escenarios obligatorios, para que incluya los nuevos (paginación/oferta y confirmación de periodo) sin romper los existentes.
- [X] T023 Ejecutar la puerta offline completa: `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check src tests` y `.venv/bin/black --check src tests`; corregir lo que falle. Verificar NO regresión de `004`/`005` (`tests/integration/test_consulta_movimientos.py`, `test_movimientos_periodos.py`, `test_pertenencia_movimientos.py`).
- [X] T024 [P] Actualizar `CLAUDE.md` con las decisiones transversales `[007]` (una línea por decisión): paginación determinista de listados (orden por recencia estable + recorte en el MCP, nunca en el modelo — Principio VII); helper `shared/paginacion.py` (`TAMANO_PAGINA`, `paginar()`); patrón `periodo_asumido` para confirmar el periodo por defecto; `desde` = selector de continuación, no identidad.
- [X] T025 [P] Actualizar la entrada **SEC-004** en `WARNING.MD`: nota de que la paginación **reduce** el volumen de movimientos en claro por respuesta pero **no cierra** la brecha (la clase de dato sigue en claro); `desde` entra como entrada del LLM pero no abre brecha nueva.
- [X] T026 Ejecutar la validación de `quickstart.md` (offline; y comportamiento si hay API key) y marcar el checklist.

---

## Dependencies & Execution Order

- **Setup (T001)**: sin dependencias.
- **Foundational (T002–T005)**: tras Setup. **Bloquea** todas las historias. T003 (test) antes/junto a T002.
- **US1 (T006–T014)**: tras Foundational. T006 (tests) primero. T007/T008 (handlers) antes de T009/T010 (servers) antes de T011/T012 (clients) antes de T013/T014 (tools).
- **US2 (T015–T016)**: tras US1 (usa el mecanismo `desde` ya implementado). T016 toca los mismos archivos de tools que T013/T014 ⇒ secuencial.
- **US3 (T017–T020)**: tras US1. T018/T019/T020 tocan los mismos handlers/servers/tools de US1 ⇒ secuencial respecto a ellos; T017 (test) puede ir en paralelo.
- **Polish (T021–T026)**: tras completar las historias deseadas.

## Parallel Opportunities

- Foundational: **T002, T003, T004, T005** en paralelo (archivos distintos).
- US1 tests: **T006** en paralelo mientras se prepara la implementación.
- Dentro de US1, cuenta y tarjeta tocan archivos distintos, pero se listan secuencial por claridad del espejo; T007+T008, T009+T010, T011+T012, T013+T014 son pares [P] entre sí (cuenta vs tarjeta).
- Polish: **T021, T022, T024, T025** en paralelo (archivos distintos); T023 y T026 al final.

## Implementation Strategy

### MVP (US1)
1. Setup (T001) → 2. Foundational (T002–T005) → 3. US1 (T006–T014) → **STOP y validar**: 10 más recientes + `hay_mas` en cuenta y tarjeta.

### Incremental
US1 (MVP: límite + oferta) → US2 (continuación "ver el resto") → US3 (confirmación de periodo) → Polish (evals, lint, docs, SEC-004). Cada historia añade valor sin romper las anteriores ni `004`/`005`.

## Notes

- `desde` NO es identidad ni pertenencia (Principio IV); la pertenencia de `005` se revalida en cada llamada (INV-MPG6).
- El recorte/orden es **determinista en el MCP** (Principio VII), nunca a criterio del modelo (FR-003).
- El **system prompt no cambia** (Principio I): toda la guía va en la descripción de las tools (Principio II).
- **SEC-004 sigue abierta/heredada**: la paginación reduce volumen, no cierra la brecha.
- Commit tras cada tarea o grupo lógico.
