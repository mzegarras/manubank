---
description: "Task list — 023 El MCP de cuentas usa el core real (sin datos fake en ejecución)"
---

# Tasks: El MCP de cuentas usa el core real (sin datos fake en ejecución)

**Input**: Design documents from `/specs/023-mcp-cuentas-core-real/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/core-modo-datos.md, quickstart.md

**Tests**: SÍ se incluyen. `contracts/core-modo-datos.md` define invariantes verificables (INV-023-*) que
deben comprobarse por prueba; es coherente con la disciplina de evals del proyecto (Principio IX).

**Organization**: tareas agrupadas por user story (P1 → P2 → P3). El único cambio de código es el default
de configuración (Fase 2, bloqueante); el resto son pruebas de invariante y verificación.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede ejecutarse en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: US1/US2/US3 (solo en fases de user story)

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: no requiere inicialización nueva (entorno y dependencias ya existen de features previas).

- [X] T001 Verificar entorno: `.venv/bin/python -m pytest -q` en verde en la rama `023-mcp-cuentas-core-real` (línea base antes de cambios), confirmando que la suite corre sin red.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: el cambio de configuración del que dependen todas las user stories.

**⚠️ CRITICAL**: ninguna user story queda satisfecha hasta completar esta fase.

- [X] T002 Invertir el default del modo de datos y alinear el puerto del core en `src/shared/config.py`: `MANUBANK_CORE_FAKE` por defecto `"false"` y `MANUBANK_CORE_CUENTAS_URL` por defecto `http://localhost:9004` (ver `data-model.md` §1 → `core_fake`, `core_cuentas_url`). No cambiar nada más del archivo.

**Checkpoint**: el producto usa el core real por defecto; las user stories pueden verificarse.

---

## Phase 3: User Story 1 - El cliente ve sus datos reales del core, no datos demo (Priority: P1) 🎯 MVP

**Goal**: en ejecución, cuentas/movimientos/pagos provienen del core real; ante fallo del core el cliente
recibe `error_origen`, nunca datos de demostración.

**Independent Test**: con el default (modo real), `_construir_core()` devuelve el cliente HTTP; un core que
falla produce `error_origen` sin datos demo (ver `quickstart.md` Parte B).

### Tests for User Story 1 ⚠️ (escribir primero; T003/T004 deben fallar antes de T002 y pasar después)

- [X] T003 [P] [US1] Crear `tests/unit/test_config.py`: INV-023-1 — `cargar_config()` sin variables de entorno `MANUBANK_CORE_*` ⇒ `config.core_fake is False` y `config.core_cuentas_url` termina en `:9004` (ver `data-model.md` §1 → `core_fake`, `core_cuentas_url`; usar monkeypatch para limpiar el entorno).
- [X] T004 [P] [US1] Añadir a `tests/unit/test_config.py` INV-023-2 — con el entorno por defecto, `src.mcp_cuentas.server._construir_core()` devuelve una instancia de `CoreCuentasHttp`; con `MANUBANK_CORE_FAKE=true` explícito devuelve `CoreCuentasFake` (opt-in de prueba). Sin red (constructor perezoso).
- [X] T005 [P] [US1] Añadir prueba de contrato INV-023-3 (fail-closed) en `tests/contract/test_mcp_cuentas_consultar_cuentas.py`: con un doble de `CoreCuentasClient` que lanza `CoreNoDisponible`, la tool devuelve `estado == "error_origen"` (mensaje genérico, sin detalles técnicos) y **ningún** dato del conjunto demo. Reutilizar el patrón de `McpClientFake` de `tests/conftest.py`.

### Implementation for User Story 1

- [X] T006 [US1] Confirmar (sin cambios de código) que los handlers de lectura y de pago ya mapean `CoreNoDisponible → error_origen` y que `_construir_core()` es binario (fake XOR http, sin fallback). Si T005 revelara una ruta de fallback a fake, eliminarla; de lo contrario, no tocar handlers (INV-023-3).

**Checkpoint**: US1 funcional — el default sirve datos del core real y falla cerrado sin datos demo.

---

## Phase 4: User Story 2 - Las pruebas siguen corriendo offline con dobles (Priority: P2)

**Goal**: la suite completa pasa sin red ni servicios; el doble en memoria queda confinado a pruebas,
inyectado explícitamente (independiente del default).

**Independent Test**: `pytest -q` en verde sin servicios levantados; ninguna prueba alcanza el core real.

### Tests for User Story 2 ⚠️

- [X] T007 [US2] INV-023-5 — ejecutar la suite completa `.venv/bin/python -m pytest -q` sin red ni servicios y confirmar verde (las pruebas inyectan `CoreCuentasFake` directamente, no dependen del default invertido en T002).

### Implementation for User Story 2

- [X] T008 [US2] Verificar por inspección que ninguna prueba lee `MANUBANK_CORE_FAKE`/`core_fake` ni depende del default (`grep -rn "MANUBANK_CORE_FAKE\|core_fake" tests/` solo devuelve usos de inyección directa del doble). Documentar el resultado en el PR/commit; no se espera cambio de código.

**Checkpoint**: US1 y US2 verdes — modo real por defecto y pruebas offline intactas.

---

## Phase 5: User Story 3 - Verificación viva de punta a punta (Priority: P3)

**Goal**: con el stack levantado, cuentas/movimientos y una operación de pago se resuelven contra el core
real durable y el efecto persiste a un reinicio; el core caído ⇒ `error_origen`.

**Independent Test**: seguir `quickstart.md` Parte B y observar el efecto en el SQLite durable del core.

### Implementation for User Story 3

> **DIFERIDO (integración viva):** los pasos que conducen el **agente** requieren `ANTHROPIC_API_KEY`
> (ausente en el entorno de implementación), como la "integración viva" diferida de `019`/`021`. La
> **ruta de datos MCP↔core real** sí quedó **probada automáticamente** por `tests/integration/test_core_drop_in.py`
> (el cliente `CoreCuentasHttp` del MCP consulta cuentas/movimientos y ejecuta registrar/capturar/cancelar
> contra el core real por HTTP) y `tests/contract/test_core_cuentas_api.py` (contrato + SQLite). La parte
> verificable sin agente de T009 (INV-023-4, cableado del compose) está confirmada.

- [X] T009 [US3] Confirmado sin agente: `docker-compose.yml` mantiene `mcp-cuentas` con `MANUBANK_CORE_FAKE=false` + `MANUBANK_CORE_CUENTAS_URL=http://core-cuentas:9004` (INV-023-4, sin cambios). B.1/B.2 vía agente ⇒ **diferido** (requiere `ANTHROPIC_API_KEY`); la lectura MCP↔core real está cubierta por `test_core_drop_in.py`.
- [ ] T010 [US3] **DIFERIDO** (requiere `ANTHROPIC_API_KEY`): pago B.3 + durabilidad B.4 vía agente. La captura/idempotencia/durabilidad del core está cubierta por `test_core_drop_in.py` + `test_core_reservas.py`.
- [ ] T011 [US3] **DIFERIDO** (requiere `ANTHROPIC_API_KEY`): B.5 (core detenido ⇒ `error_origen`) vía agente. El fail-closed `CoreNoDisponible → error_origen` está cubierto por el test de contrato INV-023-3 (T005).

**Checkpoint**: US1/US2 verificadas automáticamente; US3 verificable por integración (data-path) con los
pasos agente-dirigidos diferidos a un entorno con `ANTHROPIC_API_KEY`.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: consistencia y cierre documental.

- [X] T012 [P] Confirmar sin cambios de contrato (INV-023-4): `git diff` vacío para `src/agent/prompts/system_prompt.md`, los schemas/docstrings de tools de `src/mcp_cuentas/` y `gateway/agentgateway/config.yaml`; las evals estructurales (Principios I/II/X) siguen verdes.
- [X] T013 [P] Lint y formato: `.venv/bin/ruff check src tests` y `.venv/bin/black src tests` sin hallazgos.
- [X] T014 Actualizar `CLAUDE.md` con la decisión transversal de esta feature (una línea, referencia `[023]`): el default del producto es el **core real**; `CoreCuentasFake` queda **confinado a pruebas** (opt-in `MANUBANK_CORE_FAKE=true`); sin fallback a fake (fail-closed ⇒ `error_origen`); SEC-017 sigue aceptada (tramo MCP→core relajado). Info transversal y relevante para futuras features (p. ej. el core de tarjetas).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (T001)**: sin dependencias.
- **Foundational (T002)**: depende de Setup; **BLOQUEA** todas las user stories (es el único cambio de código).
- **US1 (T003–T006)**: depende de T002. Es el MVP.
- **US2 (T007–T008)**: depende de T002; verificable tras US1.
- **US3 (T009–T011)**: depende de T002 (y del stack desplegado).
- **Polish (T012–T014)**: tras completar las user stories deseadas.

### Within User Story 1

- T003, T004, T005 ([P], archivos/aserciones distintas) se escriben primero y deben **fallar** antes de T002
  (o pasar inmediatamente después, ya que T002 es foundational y antecede en ejecución). T006 cierra la verificación.

### Parallel Opportunities

- T003, T004, T005 en paralelo (distintos archivos de prueba / aserciones).
- T012 y T013 en paralelo (verificación de diff vs lint).

---

## Parallel Example: User Story 1

```bash
# Pruebas de US1 en paralelo:
Task: "INV-023-1 default core real en tests/unit/test_config.py"
Task: "INV-023-2 _construir_core() devuelve CoreCuentasHttp en tests/unit/test_config.py"
Task: "INV-023-3 fail-closed error_origen en tests/contract/test_mcp_cuentas_consultar_cuentas.py"
```

---

## Implementation Strategy

### MVP First (User Story 1)

1. T001 (línea base verde) → T002 (invertir default, foundational).
2. T003–T006 (US1): core real por defecto + fail-closed sin datos demo.
3. **PARAR y VALIDAR**: US1 verificable por las pruebas de invariante.

### Incremental Delivery

1. Foundational (T002) listo.
2. US1 → suite verde → MVP.
3. US2 → confirmar offline intacta.
4. US3 → verificación viva con docker.
5. Polish → CLAUDE.md + lint + confirmación de no-regresión de contrato.

---

## Notes

- El único cambio de código es `src/shared/config.py` (T002). El resto son pruebas y verificación; el core
  real y su cableado ya existen (`021`).
- SEC-017 (tramo MCP→core relajado) permanece **aceptada**; no se cierra en esta feature (fuera de alcance).
- Alcance: solo `mcp-cuentas`. El uso de `CoreCuentasFake` por `src/mcp_reclamos/server.py` queda fuera.
- La actualización de `specs/README.md` y el estado `Publicado` se hacen al **cerrar la feature** (ritual
  de merge), no aquí.
