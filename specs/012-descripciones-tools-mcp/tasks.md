# Tasks: Descripciones de tools desde el MCP (tools/list)

**Input**: Design documents from `/specs/012-descripciones-tools-mcp/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: SÍ se incluyen tareas de prueba. En este proyecto las evals son la **puerta automática**
(Principio IX) ante cambios de descripción/schema/resultado; además hay que adaptar contract/unit tests
que importaban los modelos estáticos que esta feature elimina.

**Organization**: por user story (US1/US2/US3 de `spec.md`), tras una fase foundational que entrega la
maquinaria compartida (helpers, API genérica del cliente, builder dinámico, dobles de test).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: paralelizable (archivos distintos, sin dependencias pendientes)
- **[Story]**: US1/US2/US3 (solo en fases de user story)

## Path Conventions

Single project: `src/`, `tests/` en la raíz (ver `plan.md` → Project Structure).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: no se necesita inicialización nueva; el proyecto y el toolchain ya existen.

- [X] T001 Verificar entorno y baseline verde antes de tocar nada: `.venv/bin/python -m pytest -q` y
  `.venv/bin/ruff check src tests` desde la raíz; anotar cualquier test ya rojo para no confundir
  regresiones de esta feature.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: maquinaria transversal que TODAS las user stories usan (helpers, cliente genérico, builder,
dobles de test). Describe la fuente única y la exclusión de identidad a nivel mecánico.

**⚠️ CRITICAL**: ninguna user story puede completarse hasta terminar esta fase.

- [X] T002 [P] Crear `src/shared/esquema_tool.py` con `descripcion_desde_docstring(texto) -> str`
  (`textwrap.dedent` + `strip`) y `excluir_identidad(input_schema: dict, *, nombre: str = "jwt_usuario")
  -> dict` que devuelve una copia profunda sin `properties[nombre]` y sin `nombre` en `required`, sin
  mutar el original. Nombre de identidad fijo `jwt_usuario` por convención (ver `data-model.md`
  → "Parámetro de identidad (`jwt_usuario`)"). Ref: `research.md` D4/D8.

- [X] T003 [P] Definir el DTO `DefinicionTool` (`name`, `description`, `input_schema`) como dataclass en
  `src/agent/clients/definicion.py`, según `data-model.md` → `DefinicionTool` (los tres campos; `name`
  posiblemente prefijado por el Gateway, `input_schema` incluye `jwt_usuario` en `properties`+`required`).

- [X] T004 Añadir a `src/agent/clients/mcp_cuentas_http.py` los métodos genéricos
  `listar_tools() -> list[DefinicionTool]` (hace `session.list_tools()`, mapea a `DefinicionTool`,
  **memoiza** por instancia) e `invocar(nombre_base: str, argumentos: dict) -> dict` (resuelve el nombre
  con `resolucion.resolver_nombre_tool`, `call_tool`, mapea `isError`→`error_origen`, extrae dict; fallo
  de transporte ⇒ `{"resultado": "error_origen", ...}`). Ref: `research.md` D3; contrato `INV-A7/A8`.

- [X] T005 Replicar los métodos genéricos `listar_tools()`/`invocar()` en
  `src/agent/clients/mcp_tarjetas_http.py` (mismo patrón que T004).

- [X] T006 Eliminar de ambos clientes HTTP los métodos tipados por capacidad
  (`consultar_cuentas`/`consultar_movimientos_cuenta`/`consultar_tarjetas`/`consultar_movimientos_tarjeta`)
  una vez que `invocar()` los cubre; ajustar imports. (Se hace tras T004/T005 para no romper a medias.)

- [X] T007 Crear el builder genérico `src/agent/tools/fabrica.py`:
  `construir_tool_mcp(cliente, *, nombre_base: str, capacidad: str, nombre_agente: str, jwt_usuario:
  str | None) -> StructuredTool`. Obtiene la `DefinicionTool` de `cliente.listar_tools()` apareando por
  sufijo de `nombre_base`; `description = descripcion_desde_docstring(def.description)`;
  `args_schema = excluir_identidad(def.input_schema)`; `func(**kwargs)` →
  `a_resultado(capacidad, cliente.invocar(nombre_base, {**kwargs, "jwt_usuario": jwt_usuario or ""}))`.
  `capacidad` ∈ `{cuentas, tarjetas, movimientos}` (ver `data-model.md` → `EspecCapacidad.capacidad`).
  Si la descripción queda vacía tras normalizar ⇒ error (no exponer sin descripción). Ref: `research.md`
  D2/D5; contrato `INV-A1/A2/A4/A5`.

- [X] T008 Actualizar los dobles de `tests/conftest.py` (`McpClientFake`, `McpTarjetasClientFake`):
  añadir `listar_tools()` que importa el MCP real (`src.mcp_cuentas.server.mcp` /
  `src.mcp_tarjetas.server.mcp`) y devuelve sus definiciones vía `mcp.list_tools()` (ejecutado
  sincrónicamente con anyio), e `invocar(nombre_base, argumentos)` que despacha a los handlers actuales.
  Mantener el core/tokenización fake. Ref: `research.md` D7 (sin red; el código del agente NO importa el
  MCP, solo el de test).

**Checkpoint**: helpers + cliente genérico + builder + dobles listos; las user stories pueden avanzar.

---

## Phase 3: User Story 1 — Una sola fuente de verdad (Priority: P1) 🎯 MVP

**Goal**: la descripción y el schema de cada capacidad viven SOLO en el MCP y el agente los refleja desde
`tools/list`; editar un docstring del MCP cambia lo que ve el LLM sin tocar `src/agent/tools/`.

**Independent Test**: editar el docstring de una tool del MCP y comprobar que `tool.description` del agente
cambia, sin modificar ningún archivo de `src/agent/tools/` (quickstart §2–§3).

- [X] T009 [P] [US1] Reescribir los docstrings de `src/mcp_cuentas/server.py`
  (`consultar_cuentas_tool`, `consultar_movimientos_cuenta_tool`) a nivel Principio II describiendo el
  **contrato final** `{estado, mensaje, datos}` y sus estados (`ok`, `sin_cuentas`/`sin_movimientos`,
  `no_pertenece`, `periodo_invalido`, `no_autenticado`, `error_origen`), qué devuelve y de quién, cuándo
  usar/cuándo no. Quitar del docstring la línea/documentación de `jwt_usuario` (pasarla a comentario `#`
  si se quiere conservar). Trasladar la guía de `tipo`/`anio`/`mes`/`id_ref`/`desde` desde los
  `_DESCRIPCION`/Field del agente a `Annotated[..., Field(description=...)]` de cada parámetro
  no-identidad. Ref: contrato `INV-M1/M2/M3/M4`; `research.md` D1.

- [X] T010 [P] [US1] Reescribir análogamente los docstrings de `src/mcp_tarjetas/server.py`
  (`consultar_tarjetas_tool` —incluye la mención de los flags `compras_internet`/`compras_extranjero`
  tri-estado ya como texto en el contrato final— y `consultar_movimientos_tarjeta_tool`), con los mismos
  criterios de T009 y `Field(description=...)` por parámetro no-identidad.

- [X] T011 [US1] Convertir `src/agent/tools/consultar_cuentas.py` en routing puro: eliminar
  `_DESCRIPCION` y el modelo `EntradaConsultarCuentas`; dejar las constantes de `EspecCapacidad`
  (`nombre_agente="consultar_cuentas"`, `nombre_base_mcp="consultar_cuentas_tool"`,
  `capacidad="cuentas"`) y `construir_tool(cliente, *, jwt_usuario)` delegando en
  `fabrica.construir_tool_mcp(...)`. Ref: `data-model.md` → `EspecCapacidad` (fila cuentas); FR-003.

- [X] T012 [P] [US1] Misma conversión en `src/agent/tools/consultar_tarjetas.py`
  (`capacidad="tarjetas"`, base `consultar_tarjetas_tool`).

- [X] T013 [P] [US1] Misma conversión en `src/agent/tools/consultar_movimientos_cuenta.py`
  (`capacidad="movimientos"`, base `consultar_movimientos_cuenta_tool`): eliminar
  `EntradaConsultarMovimientosCuenta` y `_DESCRIPCION`.

- [X] T014 [P] [US1] Misma conversión en `src/agent/tools/consultar_movimientos_tarjeta.py`
  (`capacidad="movimientos"`, base `consultar_movimientos_tarjeta_tool`).

- [X] T015 [US1] Ajustar `src/agent/app.py` (`construir_agente`): construir las 4 tools vía los
  `construir_tool(...)` ya refactorizados; garantizar que la obtención de `listar_tools()` ocurre al
  construir y que un fallo **aborta** la construcción (fail-fast, sin degradado ni caché). Mantener el
  cableado del LLM Gateway intacto. Ref: contrato `INV-A7`; `research.md` D6.

**Checkpoint US1**: el agente registra 4 tools con descripción/schema provenientes del MCP; editar un
docstring se refleja (quickstart §2–§3).

---

## Phase 4: User Story 2 — La identidad (JWT) nunca se expone al LLM (Priority: P1)

**Goal**: aunque el MCP declare `jwt_usuario`, no aparece en el schema visible por el LLM y lo inyecta el
wrapper desde el contexto seguro.

**Independent Test**: inspeccionar `tool.args` de las 4 tools y verificar que no está `jwt_usuario`; una
invocación real llega al MCP con el JWT inyectado (quickstart §4).

- [X] T016 [US2] Verificar en `fabrica.construir_tool_mcp` (T007) que `excluir_identidad` se aplica
  siempre y que `func` inyecta `jwt_usuario` desde el contexto (no desde kwargs del LLM); cubrir el caso
  `jwt_usuario=None` → se envía `""` y el handler responde `no_autenticado`. Ref: contrato `INV-A3/A5`;
  `data-model.md` → "Parámetro de identidad".

- [X] T017 [P] [US2] Añadir la eval estructural
  `tests/evals/estructurales/test_principio_iv_identidad.py`: construye las 4 tools del agente con dobles
  inertes y falla si alguna expone `jwt_usuario` (o cualquier nombre de una lista de identidad) en
  `tool.args`. Puerta automática del Principio IV. Ref: contrato `INV-A3`.

- [X] T018 [P] [US2] Actualizar los contract tests del agente para el schema dinámico:
  `tests/contract/test_agent_tool_consultar_cuentas.py`,
  `tests/contract/test_agent_tool_consultar_tarjetas.py`,
  `tests/contract/test_agent_tool_consultar_movimientos.py`: dejar de importar `Entrada*`; afirmar sobre
  `tool.args` que `jwt_usuario` está ausente y que los parámetros de negocio esperados (p. ej. `tipo`,
  `id_ref`, `desde`, `anio`, `mes`) están presentes con `description`. Mantener las aserciones de
  comportamiento (estados/datos con fakes). Ref: contratos `INV-A1/A2/A3`.

**Checkpoint US2**: `jwt_usuario` ausente en los 4 schemas; identidad inyectada; eval IV verde.

---

## Phase 5: User Story 3 — Sin regresión para el cliente del banco (Priority: P2)

**Goal**: mismos estados, datos, periodos, datos ausentes, glosa inyectada y fallo de origen que antes.

**Independent Test**: correr evals obligatorias + pruebas de contrato/integración y verificar que pasan
igual que antes (quickstart §1).

- [X] T019 [P] [US3] Adaptar los unit tests que importaban los modelos estáticos eliminados
  (`tests/unit/test_tools_movimientos_idref.py` y cualquier otro que use `Entrada*`/`_DESCRIPCION`) al
  schema dinámico (`tool.args`), preservando su intención.

- [X] T020 [US3] Correr el set completo de evals estructurales
  (`tests/evals/estructurales/`): I (prompt no nombra tools/estados), III (forma `{estado,mensaje,datos}`),
  IV (nueva), VII (flags), X (gateway), XI (auditoría) y corregir lo que rompa manteniendo el diseño.

- [X] T021 [US3] Correr integración y contrato completos (`tests/integration/`, `tests/contract/`),
  incluidos SEC-001/003 (no exposición) y SEC-004 (sigue `xfail`, intacta), movimientos id_ref/periodos/
  paginación; corregir regresiones.

- [X] T022 [US3] Añadir un test de **fail-fast de construcción** (p. ej. en
  `tests/integration/test_construccion_agente.py`): `construir_agente` con un cliente cuyo
  `listar_tools()` lanza ⇒ se propaga la excepción y no se obtiene un agente con tools sin descripción.
  Ref: contrato `INV-A7`.

**Checkpoint US3**: `pytest -q` verde; cinco escenarios obligatorios sin regresión (SC-004).

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T023 [P] Verificar SC-006: `git diff -- src/agent/prompts/system_prompt.md` vacío (el prompt no
  cambió, Principio I/FR-010).

- [X] T024 [P] Verificar SC-001/SC-002: `grep -rn "_DESCRIPCION" src/agent/tools/` no devuelve nada y no
  quedan modelos `Entrada*` de parámetros duplicando el MCP; confirmar que cambiar una descripción toca
  solo el archivo del MCP.

- [X] T025 Actualizar `CLAUDE.md` con las decisiones transversales de `[012]` (una línea por decisión):
  descripción/schema de cada tool del agente provienen de `tools/list` del MCP (docstring +
  `Field(description=...)`); el wrapper solo inyecta `jwt_usuario` y transforma a `{estado,mensaje,datos}`
  con `a_resultado`; identidad por nombre fijo `jwt_usuario` excluida del schema del LLM (eval IV);
  fail-fast al construir si no hay `tools/list`; helper transversal `src/shared/esquema_tool.py`; cliente
  MCP genérico `listar_tools()`/`invocar()`. Solo info reutilizable por futuras features.

- [X] T026 [P] `.venv/bin/ruff check src tests` (con `--fix` si procede) y
  `.venv/bin/black src tests`; dejar el árbol limpio.

- [X] T027 Ejecutar el `quickstart.md` de la feature (pasos §2–§5) como validación manual de aceptación.

---

## Dependencies & Execution Order

- **Setup (T001)** → **Foundational (T002–T008)** bloquean todo lo demás.
  - T002, T003 en paralelo. T004→T005 (patrón), T006 tras T004/T005. T007 depende de T002/T003/(T004-006).
    T008 depende de T003 (DTO) y del patrón `invocar`.
- **US1 (T009–T015)**: T009/T010 (MCP) y T011–T014 (agente) pueden ir en paralelo entre archivos
  distintos, pero T015 (`app.py`) y la verificación dependen de T007/T008 y de los cuatro módulos.
- **US2 (T016–T018)**: T016 confirma el builder (Foundational); T017/T018 en paralelo, dependen de US1.
- **US3 (T019–T022)**: tras US1+US2. T020/T021 pueden solaparse; T022 independiente.
- **Polish (T023–T027)**: al final; T023/T024/T026 en paralelo.

## Parallel Opportunities

- Foundational: `T002`, `T003` juntos.
- US1: `T009`, `T010`, `T012`, `T013`, `T014` (archivos distintos) juntos; `T011` toca el mismo patrón
  pero es archivo propio (también [P] salvo por revisión conjunta con `fabrica`).
- US2: `T017`, `T018` juntos.
- Polish: `T023`, `T024`, `T026` juntos.

## Implementation Strategy

- **MVP = US1** (fuente única) + la maquinaria Foundational: ya entrega el valor central (sin duplicación).
  US2 es P1 y debe acompañar a US1 por seguridad (identidad), pero su guarantía nace del builder común, así
  que el incremento US1→US2 es pequeño.
- Entregar incrementalmente: Foundational → US1 (reflejo desde MCP) → US2 (identidad oculta + eval) →
  US3 (regresión verde) → Polish (CLAUDE.md, lint, quickstart).
