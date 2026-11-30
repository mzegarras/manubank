---

description: "Task list — 010 Masked configurable por regex y contrato en inglés"
---

# Tasks: Masked configurable por regex y contrato en inglés

**Input**: Design documents from `/specs/010-masked-regex-config/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: INCLUIDAS. El proyecto exige evals ante cambios de descripción de tool o de la forma del
resultado (Principio IX), y los `contracts/` citan archivos de prueba concretos (INV-T*/INV-M*/INV-A*).

**Organización**: por user story. US1 (P1, enmascarado configurable) es la MVP; US2 (P2, renombrado)
es aditiva e independiente.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede correr en paralelo (archivos distintos, sin dependencias)
- **[Story]**: US1 / US2
- Rutas exactas en cada tarea

## Path Conventions

Monorepo módulo-a-módulo: `src/<modulo>/`, `tests/{unit,contract,integration,evals}/` en la raíz.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Dependencia nueva para cargar el YAML de reglas.

- [X] T001 Añadir `pyyaml>=6` a `dependencies` en `pyproject.toml` (comentario `[010]`) y reinstalar el entorno: `.venv/bin/python -m pip install -e ".[dev]"`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Línea base verde antes de tocar nada (red de regresión).

**⚠️ CRITICAL**: Ninguna user story empieza hasta confirmar la base en verde.

- [X] T002 Establecer baseline de regresión: correr `.venv/bin/python -m pytest -q` y confirmar que todo pasa antes de los cambios (deja constancia del conteo).

**Checkpoint**: Base verde — se puede empezar US1.

---

## Phase 3: User Story 1 - Enmascarado configurable por regex por tipo (Priority: P1) 🎯 MVP

**Goal**: Generar el `masked` a partir de una regla **regex por tipo** definida en
`src/tokenizacion/mascaras.yaml` (con `por_defecto`), con un guardrail duro que nunca revela más de
los últimos 4 caracteres y carga fail-safe. Formato objetivo: tarjeta `**** ***** ***** 1232`,
cuenta `*** 8012`.

**Independent Test**: Editar una regla en `mascaras.yaml`, reiniciar, y ver el nuevo formato para ese
tipo sin tocar código ni afectar a otros tipos; una regla que revelaría de más degrada a `"***"`.

### Tests for User Story 1 ⚠️ (escribir primero; deben FALLAR antes de implementar)

- [X] T003 [P] [US1] Crear `tests/unit/test_enmascarado.py`: sustitución regex por tipo (INV-T3′), fallback `por_defecto` (INV-T17), guardrail que degrada regla insegura a `"***"` (INV-T16), carga desde YAML y fail-safe a defaults (INV-T18). Usa `ReglaMascara`/`MAX_REVELADO` de `data-model.md §2`.
- [X] T004 [US1] Actualizar `tests/unit/test_tokenizacion_vault.py::test_inv_t3_mostrar_solo_ultimos_4` al nuevo formato de tarjeta `**** ***** ***** 5678` (cuenta sigue `*** 1234`). El campo interno de `SalidaTok` sigue siendo `mostrar` (es interno, no contrato — ver `data-model.md §4`).

### Implementation for User Story 1

- [X] T005 [P] [US1] Crear `src/tokenizacion/mascaras.yaml` con una propiedad por tipo (`cuenta`, `tarjeta`, `cliente`) + `por_defecto`, cada una `{patron, reemplazo}`, según `data-model.md §3` (valores iniciales de la tabla).
- [X] T006 [US1] Reescribir `src/tokenizacion/enmascarado.py`: dataclass `ReglaMascara` (`data-model.md §2` — `ReglaMascara.patron`, `ReglaMascara.reemplazo`), `MASCARAS_POR_DEFECTO`, constantes `MAX_REVELADO=4` y `_MASCARA_SEGURA="***"`, `cargar_mascaras(ruta)` fail-safe, y `enmascarar(tipo, valor, *, mascaras=None)` con guardrail `_revela_de_mas` (degrada a `_MASCARA_SEGURA`). No registrar el valor en el warning (Principio XI).
- [X] T007 [US1] Añadir `mascaras_path: str | None` a `Config` y leer `MANUBANK_MASCARAS_PATH` en `src/shared/config.py` (`data-model.md §5` — `Config.mascaras_path`).
- [X] T008 [US1] En `src/tokenizacion/vault.py`: `VaultTokenizacion.__init__(..., mascaras: dict[str, ReglaMascara] | None = None)` con default `MASCARAS_POR_DEFECTO`; en `emitir` usar `enmascarar(item.tipo, item.valor, mascaras=self._mascaras)`.
- [X] T009 [US1] En `src/tokenizacion/server.py`: cargar `cargar_mascaras(_config.mascaras_path)` y pasarlo a `VaultTokenizacion(mascaras=...)` al construir el vault.
- [X] T010 [US1] Verificar US1 en verde: `.venv/bin/python -m pytest tests/unit/test_enmascarado.py tests/unit/test_tokenizacion_vault.py -q`.

**Checkpoint**: El `masked` es configurable por tipo con guardrail; MVP funcional e independiente.

---

## Phase 4: User Story 2 - Nomenclatura `type`/`value`/`masked` de punta a punta (Priority: P2)

**Goal**: Renombrar `tipo→type`, `valor→value`, `mostrar→masked` en el **contrato efectivo** del vault
y el campo `masked` que la capa del agente expone al LLM. Nombres internos de Python no-contrato
pueden quedar en español (mapeo en el borde — `data-model.md §4`, D5).

**Independent Test**: Emitir/resolver con el contrato nuevo y consultar cuentas/tarjetas desde el
agente; `grep` no encuentra `tipo`/`valor`/`mostrar` en el contrato ni en la capa del agente (SC-004).

### Tests for User Story 2 ⚠️ (actualizar primero; deben FALLAR antes de implementar)

- [X] T011 [P] [US2] Actualizar `tests/evals/estructurales/test_tokenizacion_salida.py` para asertar la clave `masked` (antes `mostrar`) y el formato por tipo (cuenta `*** `, tarjeta `**** `) — INV-A1′.
- [X] T012 [P] [US2] Actualizar contract tests a `masked`: `tests/contract/test_mcp_tarjetas_consultar_tarjetas.py` (set `{"**** ***** ***** 1234", "**** ***** ***** 9876"}`), `tests/contract/test_agent_tool_consultar_cuentas.py`, `tests/contract/test_agent_tool_consultar_tarjetas.py` — INV-M3′/INV-A1′.
- [X] T013 [P] [US2] Actualizar integration tests a `masked`: `tests/integration/test_consulta_tarjetas_flags.py`, `test_sec001_datos_en_claro.py`, `test_sec003_datos_en_claro.py`, `test_consulta_cuentas.py`, `test_consulta_tarjetas.py`.

### Implementation for User Story 2

- [X] T014 [US2] Renombrar campos del contrato en `src/tokenizacion/models.py` según `data-model.md §1`: `ItemEmitir.type`, `ItemEmitir.value`, `ItemEmitido.masked`, `SolicitudResolver.type`, `ItemResuelto.value`.
- [X] T015 [US2] En `src/tokenizacion/server.py`: leer `item.type`/`i.value`/`solicitud.type` y construir los dicts JSON `{ref, id_ref, masked}` (emitir) y `{token, value}` (resolver). (Mismo archivo que T009; secuencial tras US1.)
- [X] T016 [US2] En `src/shared/tokenizacion_cliente.py`: cuerpo de emisión `{ref, type, value}`, lectura `item["masked"]`; resolución `json={"type": ...}` y lectura `item["value"]`. El DTO interno `Tokenizado.mostrar` puede quedarse (interno, D5).
- [X] T017 [P] [US2] En `src/mcp_cuentas/models.py` renombrar `ResumenCuenta.mostrar → masked` (`data-model.md §4`) y ajustar el mapeo en `src/mcp_cuentas/handlers/consultar_cuentas.py` (`masked=tok.mostrar`).
- [X] T018 [P] [US2] En `src/mcp_tarjetas/models.py` renombrar `ResumenTarjeta.mostrar → masked` (`data-model.md §4`) y ajustar el mapeo en `src/mcp_tarjetas/handlers/consultar_tarjetas.py`.
- [X] T019 [P] [US2] Actualizar las **descripciones** de tool a `masked` (antes `mostrar`) en `src/agent/tools/consultar_cuentas.py` y `src/agent/tools/consultar_tarjetas.py`. NO tocar el system prompt (Principio I).
- [X] T020 [US2] Actualizar el docstring de `src/tokenizacion/__init__.py` para nombrar `masked`.
- [X] T021 [US2] Verificar US2 en verde: `.venv/bin/python -m pytest tests/contract tests/integration tests/evals -q`.

**Checkpoint**: Nomenclatura consistente de punta a punta; ambas stories funcionan.

---

## Phase 5: Polish & Cross-Cutting Concerns

- [X] T022 [P] Actualizar `CLAUDE.md` con las decisiones `[010]` (una línea por decisión), según el paso de mantenimiento de `plan.md`: contrato `type/value/masked` punta a punta; `masked` configurable por regex en `mascaras.yaml`; guardrail duro `MAX_REVELADO=4` (refuerza SEC-001/003).
- [X] T023 Correr la suite completa y el lint: `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check src tests`, `.venv/bin/black --check src tests` (quickstart §1 y §6).
- [X] T024 Ejecutar las validaciones de `quickstart.md` §2–§5 (formato por tipo, guardrail, fail-safe, nomenclatura) y confirmar SC-001..SC-005.
- [X] T025 [P] Verificación SC-004: `grep -rn "mostrar\|\\btipo\b\|\\bvalor\b" src/tokenizacion/models.py src/tokenizacion/server.py src/shared/tokenizacion_cliente.py src/mcp_cuentas/models.py src/mcp_tarjetas/models.py src/agent/tools/` no debe encontrar nombres antiguos de campo en el contrato ni en la capa del agente (el OpenAPI `tokenizacion.yaml` queda fuera, por diseño).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (T001)**: sin dependencias.
- **Foundational (T002)**: tras Setup; bloquea las stories.
- **US1 (P1, T003–T010)**: tras Foundational. MVP independiente.
- **US2 (P2, T011–T021)**: tras Foundational; independiente de US1 salvo que ambas tocan
  `server.py` (T009 vs T015) — secuenciar esos dos. Se recomienda US1 antes (MVP-first) para que el
  formato por tipo ya esté cuando los evals de US2 asertan formato.
- **Polish (T022–T025)**: tras completar US1 y US2.

### Within Each User Story

- Tests primero (deben fallar) → implementación → verificación verde.
- US1: `mascaras.yaml`/`config` → `enmascarado` → `vault` → `server`.
- US2: `models` → `server`/`cliente` (contrato) → consumidores (MCP) → agente → docstring.

### Parallel Opportunities

- US1: T003 y T005 en paralelo (archivos nuevos distintos).
- US2: T011/T012/T013 (tests, archivos distintos) en paralelo; T017/T018/T019 (cuentas/tarjetas/
  tools, archivos distintos) en paralelo.
- T022 y T025 en paralelo en Polish.

---

## Parallel Example: User Story 2

```bash
# Tests de US2 (archivos distintos) en paralelo:
Task: "Actualizar evals test_tokenizacion_salida.py a masked"
Task: "Actualizar contract tests a masked"
Task: "Actualizar integration tests a masked"

# Implementación de consumidores/agente (archivos distintos) en paralelo:
Task: "ResumenCuenta.masked + handler cuentas"
Task: "ResumenTarjeta.masked + handler tarjetas"
Task: "Descripciones de tool a masked"
```

---

## Implementation Strategy

### MVP First (US1)

1. T001 Setup → T002 baseline verde.
2. US1 completa (T003–T010): enmascarado configurable + guardrail + fail-safe.
3. **STOP & VALIDATE**: quickstart §2–§4. Entrega valor (formato configurable) aun sin el renombrado.

### Incremental Delivery

1. Setup + Foundational.
2. US1 → validar → (MVP).
3. US2 → validar (nomenclatura punta a punta).
4. Polish (CLAUDE.md, suite, quickstart, SC-004).

---

## Notes

- `[P]` = archivos distintos, sin dependencias.
- `SalidaTok.mostrar`/`EntradaTok.tipo`/`Tokenizado.mostrar` son **internos** (no contrato): pueden
  quedarse en español; el mapeo a `type`/`value`/`masked` ocurre en el borde (server/handler/cliente)
  — evita sombrear el builtin `type` y acota el blast radius (D5).
- `MAX_REVELADO=4` NO es configurable desde el YAML (guardrail real, no parámetro).
- Verifica que los tests fallan antes de implementar; commitea por tarea o grupo lógico.
