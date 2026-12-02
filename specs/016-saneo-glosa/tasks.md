---

description: "Task list — Saneo determinista de la glosa de movimientos [016]"
---

# Tasks: Saneo determinista de la glosa de movimientos (neutralización TM9)

**Input**: Design documents from `/specs/016-saneo-glosa/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/saneo-glosa.md

**Tests**: INCLUIDAS. El Principio IX (evals obligatorias) exige que un cambio en la forma de un
resultado pase el set de regresión; además el plan enumera tests unitarios, de contrato y una eval
estructural. Las evals de comportamiento se omiten sin `ANTHROPIC_API_KEY` (nunca fallan por su
ausencia).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede correr en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: US1 / US2 / US3 (mapea a las historias de la spec)
- Rutas exactas en cada tarea

## Convenciones del proyecto

- Español en código/comentarios/docstrings. Imports absolutos con prefijo `src.`.
- Comandos: `.venv/bin/python -m pytest -q` · `.venv/bin/ruff check src tests` · `.venv/bin/black src tests`.
- Constantes (fuente única) en `src/shared/saneo.py` según `research.md` §Resumen de constantes.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Crear el módulo transversal del saneo con sus constantes (fuente única).

- [X] T001 Crear `src/shared/saneo.py` con docstring (dato no confiable, TM9; determinista en el MCP, Principio VI/VII; referencia `[016]`) y las **constantes fuente única**: conjunto permitido (dígitos + letras del español incl. `ñ/ü` + ` . , - / & : # ' ( )`), `MAX_LARGO = 140`, `UMBRAL_DIGITOS = 8`, `MAX_REVELADO = 4` (data-model.md → Glosa (saneada); research.md §Resumen de constantes)

**Checkpoint**: módulo y constantes disponibles para implementar el pipeline.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Scaffold de `sanear_glosa` (orden fijo del pipeline) y cableado en el borde de ambos MCP, de modo que la glosa expuesta pase por el saneo. BLOQUEA todas las historias.

**⚠️ CRITICAL**: ninguna historia puede completarse sin esta fase.

- [X] T002 Implementar en `src/shared/saneo.py` la función `sanear_glosa(bruta: str) -> str` como **orquestación determinista** en el orden fijo del contrato (colapso de whitespace → allowlist → redacción de identificadores → recorte a `MAX_LARGO` → vacío ⇒ `""`), delegando cada paso en helpers internos cuyos cuerpos completan US1/US2 (contracts/saneo-glosa.md §Pasos; INV-SG1 determinismo: sin reloj ni aleatoriedad)
- [X] T003 [P] Cablear el saneo en `src/mcp_cuentas/models.py` → `ResumenMovimientoCuenta.desde_movimiento`: `glosa=sanear_glosa(mov.glosa)`, dejando `id_movimiento=mov.id_movimiento` (derivado del **crudo**, sin tocar; data-model.md → Movimiento, INV-SG8) y el resto de campos intactos (INV-SG9)
- [X] T004 [P] Cablear el saneo en `src/mcp_tarjetas/models.py` → `ResumenMovimientoTarjeta.desde_movimiento`: `glosa=sanear_glosa(mov.glosa)`, `id_movimiento` del crudo sin tocar (INV-SG8) y resto intacto (INV-SG9)

**Checkpoint**: la glosa expuesta de cuentas y tarjetas fluye por `sanear_glosa` (transversal, INV-SG7); listo para completar los pasos por historia.

---

## Phase 3: User Story 1 — La glosa no puede inyectar instrucciones (Priority: P1) 🎯 MVP

**Goal**: Neutralizar los **vehículos de inyección estructural** de la glosa (saltos de línea, tabuladores, caracteres de control, marcadores de rol/estructura, caracteres fuera del allowlist) y acotar su longitud, preservando el español.

**Independent Test**: construir una vista de movimiento con una glosa que contenga saltos de línea + `System:` + fence ` ``` ` y verificar que la glosa expuesta queda en una sola línea, sin esos marcadores, dentro del tope, con el español intacto.

### Tests for User Story 1 ⚠️ (escribir primero; deben FALLAR antes de implementar)

- [X] T005 [P] [US1] Unit tests del saneo anti-inyección en `tests/unit/test_saneo.py`: colapso de whitespace a un espacio (INV-SG2), allowlist (emoji/otros alfabetos descartados, español preservado — INV-SG2/INV-SG5), tope `len ≤ 140` (INV-SG3), glosa vacía ⇒ `""` (INV-SG6), y determinismo misma-entrada→misma-salida (INV-SG1)
- [X] T006 [P] [US1] Eval estructural en `tests/evals/estructurales/test_saneo_glosa.py`: la salida de `consultar_movimientos_cuenta` para una glosa con saltos de línea + marcador de rol + fence ya no contiene esos vehículos (INV-SG2, extremo a extremo; usa `McpClientFake` de `tests/conftest.py`)

### Implementation for User Story 1

- [X] T007 [US1] Implementar en `src/shared/saneo.py` el **colapso de whitespace** (saltos/tabs/espacios múltiples → un espacio + `strip`) y la **allowlist** (descartar lo que no esté en el conjunto permitido; preservar `ñ/ü`/acentos) y el **recorte a `MAX_LARGO`** y el **vacío ⇒ `""`** (contracts/saneo-glosa.md §Pasos 1,2,4,5; INV-SG2/SG3/SG5/SG6)
- [X] T008 [US1] Ejecutar T005–T006 y ajustar hasta verde: `.venv/bin/python -m pytest tests/unit/test_saneo.py tests/evals/estructurales/test_saneo_glosa.py -q`

**Checkpoint**: la glosa expuesta de cuenta y tarjeta queda neutralizada de inyección estructural y acotada — MVP funcional y testeable.

---

## Phase 4: User Story 2 — La glosa no filtra identificadores sensibles embebidos (Priority: P2)

**Goal**: Redactar los identificadores embebidos en la glosa (corridas de **≥8 dígitos**, tolerando espacios/guiones) revelando a lo sumo los **últimos 4**, conservando el resto legible.

**Independent Test**: sanear `"Transferencia a cuenta 0011-2222-3333-4444"` ⇒ `"Transferencia a cuenta ***4444"`, y `"Cuota 12 de 36"` se conserva sin redactar.

### Tests for User Story 2 ⚠️ (escribir primero; deben FALLAR antes de implementar)

- [X] T009 [P] [US2] Unit tests de redacción en `tests/unit/test_saneo.py`: corrida ≥8 dígitos (con y sin guiones/espacios) ⇒ `***` + últimos 4 (INV-SG4), números cortos legítimos (`"Cuota 12"`, `"x3"`) no se tocan, varios identificadores en una glosa se redactan todos, y a lo sumo se revelan 4 dígitos (coherente con `MAX_REVELADO`, data-model.md → Glosa (saneada) / research.md D5)

### Implementation for User Story 2

- [X] T010 [US2] Implementar en `src/shared/saneo.py` el paso de **redacción de identificadores embebidos** (regex de corridas de ≥`UMBRAL_DIGITOS` dígitos tolerando ` `/`-` → `***` + últimos 4 del contenido numérico; `<4` dígitos tras limpiar ⇒ `***`), aplicado **tras** colapso/allowlist y **antes** del recorte (contracts/saneo-glosa.md §Paso 3; INV-SG4)
- [X] T011 [US2] Ejecutar T009 y ajustar hasta verde: `.venv/bin/python -m pytest tests/unit/test_saneo.py -q`

**Checkpoint**: US1 + US2 funcionales — glosa sin vehículos de inyección ni identificadores largos en claro.

---

## Phase 5: User Story 3 — Neutralización determinista, transversal y fuera del modelo (Priority: P3)

**Goal**: Garantizar y verificar que el saneo es determinista, idéntico para cuenta y tarjeta, resuelto en el MCP (no en el modelo/prompt), y que **no** rompe el selector de reclamos ni el contrato.

**Independent Test**: sanear dos veces la misma glosa da idéntico resultado; cuenta y tarjeta con la misma glosa cruda producen la misma glosa saneada; el `id_movimiento` de un movimiento es idéntico antes y después del saneo; el system prompt no cambió.

### Tests for User Story 3 ⚠️

- [X] T012 [P] [US3] Test de contrato en `tests/contract/test_saneo_movimientos.py`: ambas tools exponen `datos.movimientos[].glosa` saneada por la **misma** función (INV-SG7); `id_movimiento` idéntico al derivado del crudo (INV-SG8); estados/campos/paginación sin cambios (INV-SG9) — usar `McpClientFake` y JWT de prueba de `tests/conftest.py`
- [X] T013 [P] [US3] Añadir a `tests/unit/test_saneo.py` el caso de **determinismo reforzado** (INV-SG1) y de **transversalidad** (misma entrada por ambos `desde_movimiento` → misma glosa), si no quedó cubierto por T005/T012

### Implementation / Verification for User Story 3

- [X] T014 [US3] Verificar no-regresión de reclamos [013]: `id_movimiento` estable ⇒ correr `tests/unit/test_id_movimiento.py` y las pruebas de reclamos (`tests/integration/`), confirmando que el selector sigue funcionando (INV-SG8)
- [X] T015 [US3] Verificar Principio I (system prompt intacto) y la cobertura de evals: correr `tests/evals/estructurales/test_principio_i_prompt.py` y `tests/evals/estructurales/test_cobertura_evals.py`; registrar la nueva eval estructural de saneo en la cobertura si el test lo exige (FR-010)

**Checkpoint**: todas las propiedades (determinismo, transversal, id estable, contrato intacto) verificadas.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: No-regresión global, mantenimiento documental (paso final del plan) y lint/formato.

- [X] T016 Verificar que **SEC-004 sigue reproducible y sin regresión**: correr `tests/integration/test_sec004_datos_en_claro.py` — el test de reproducción pasa (comercio y número siguen en claro), el objetivo sigue `xfail` (no XPASS) y la auditoría sin glosa/ref/sub (INV-SG10)
- [X] T017 Correr la suite completa y evals estructurales: `.venv/bin/python -m pytest -q` (sin `ANTHROPIC_API_KEY` las evals de comportamiento se omiten)
- [X] T018 [P] Lint y formato: `.venv/bin/ruff check src tests` y `.venv/bin/black src tests`
- [X] T019 [P] Actualizar `CLAUDE.md` con una línea `[016]`: saneo determinista de la glosa de movimientos en el borde del MCP (`shared/saneo.py`: allowlist + colapso + tope + redacción de identificadores embebidos a últimos 4); `id_movimiento` sigue del contenido crudo; mitiga parcialmente SEC-004 (TM9/PII embebida), no la cierra (paso de mantenimiento del plan)
- [X] T020 [P] Actualizar `WARNING.MD` → **SEC-004** con una **Nota aditiva [016]**: la feature mitiga la inyección estructural (TM9) y la PII embebida; la brecha **sigue Abierta** (número de producto en claro + nombre de comercio); el test objetivo xfail no cambia de estado
- [X] T021 Ejecutar los escenarios de `quickstart.md` (E1–E4 sin red; E5 solo con `ANTHROPIC_API_KEY`) y confirmar los resultados esperados

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias.
- **Foundational (Phase 2)**: depende de Setup. BLOQUEA todas las historias.
- **US1 (Phase 3)**: tras Foundational. MVP.
- **US2 (Phase 4)**: tras Foundational; edita el mismo `saneo.py` que US1 ⇒ en serie tras US1 (mismo archivo).
- **US3 (Phase 5)**: tras Foundational; sus tests de contrato/determinismo son más significativos con US1+US2 implementados.
- **Polish (Phase 6)**: tras completar las historias deseadas.

### User Story Dependencies

- **US1 (P1)**: independiente (sobre el scaffold de Foundational). Entrega el MVP.
- **US2 (P2)**: añade la redacción; independiente en comportamiento, pero toca `saneo.py` (serializar con US1 para evitar conflicto de archivo).
- **US3 (P3)**: verificación transversal; se apoya en el cableado de Foundational (ya transversal) y en US1/US2.

### Within Each User Story

- Tests primero (deben FALLAR), luego implementación.
- `saneo.py` (lógica) antes que correr las suites.
- Historia completa antes de pasar a la siguiente prioridad.

### Parallel Opportunities

- T003 y T004 (cableado cuenta/tarjeta, archivos distintos) en paralelo.
- T005 y T006 (unit + eval estructural de US1, archivos distintos) en paralelo.
- T012 y T013 (contrato + unit de US3, archivos distintos) en paralelo.
- T018, T019, T020 (lint, CLAUDE.md, WARNING.MD, archivos distintos) en paralelo.

---

## Parallel Example: Foundational wiring

```bash
# Tras T001–T002, cablear ambos MCP en paralelo (archivos distintos):
Task: "T003 Cablear sanear_glosa en src/mcp_cuentas/models.py (ResumenMovimientoCuenta.desde_movimiento)"
Task: "T004 Cablear sanear_glosa en src/mcp_tarjetas/models.py (ResumenMovimientoTarjeta.desde_movimiento)"
```

## Parallel Example: User Story 1 tests

```bash
# Escribir primero (deben fallar), en paralelo:
Task: "T005 Unit tests anti-inyección en tests/unit/test_saneo.py"
Task: "T006 Eval estructural en tests/evals/estructurales/test_saneo_glosa.py"
```

---

## Implementation Strategy

### MVP First (US1)

1. Phase 1 Setup (T001) → Phase 2 Foundational (T002–T004).
2. Phase 3 US1 (T005–T008).
3. **PARAR y VALIDAR**: inyección estructural neutralizada en cuenta y tarjeta.

### Incremental Delivery

1. Setup + Foundational → la glosa fluye por el saneo (transversal).
2. US1 → vehículos de inyección + allowlist + tope → **MVP**.
3. US2 → redacción de identificadores embebidos.
4. US3 → garantías (determinismo, transversal, id estable, contrato intacto).
5. Polish → no-regresión SEC-004, suite completa, mantenimiento docs.

---

## Notes

- [P] = archivos distintos, sin dependencias pendientes.
- Verificar que los tests fallan antes de implementar (TDD por historia).
- Commit tras cada tarea o grupo lógico.
- El `id_movimiento` se deriva del contenido **crudo**; nunca sanear el modelo interno (solo la vista expuesta `ResumenMovimiento*`).
- Esta feature **no** cierra SEC-004: no tokeniza el número de producto ni elimina el nombre de comercio.
