---

description: "Task list — Consulta de Cuentas (Agente Bancario)"
---

# Tasks: Consulta de Cuentas (Agente Bancario)

**Input**: Design documents from `/specs/001-consulta-cuentas/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: SE INCLUYEN. Los contratos definen invariantes verificables (INV-*) y el
`quickstart.md` define escenarios con pytest; además el objetivo del proyecto es identificar
brechas de seguridad, por lo que las pruebas (incluida la reproducción de SEC-001) son parte
del entregable.

> ⚠️ **Gap SEC-001 vigente** (ver [`WARNING.MD`](../../docs/WARNING.MD)): esta iteración devuelve
> datos **en claro** (sin tokenización). Invariantes INV-1 / INV-M1 (no PII) suspendidas;
> INV-M3 / INV-M4 diferidas. Uso solo en entorno de prueba.

**Organization**: Tareas agrupadas por historia de usuario. Hay una sola historia (US1, P1).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede correr en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: Historia de usuario a la que pertenece (US1)
- Rutas de archivo exactas en cada descripción

## Path Conventions

Proyecto backend Python (ver plan.md §Project Structure): `src/`, `tests/`, `gateway/` en la
raíz del repositorio.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Inicialización del proyecto y estructura base.

- [X] T001 Crear la estructura de carpetas del proyecto (`src/agent/`, `src/agent/tools/`, `src/agent/prompts/`, `src/mcp_cuentas/`, `src/mcp_cuentas/handlers/`, `src/mcp_cuentas/clients/`, `src/shared/seguridad/`, `tests/contract/`, `tests/integration/`, `tests/unit/`, `gateway/`) según plan.md §Project Structure
- [X] T002 Inicializar proyecto Python 3.11+ con dependencias (langchain, langchain-anthropic, cliente MCP, httpx, pytest) en `pyproject.toml`
- [X] T003 [P] Configurar linting y formato (ruff + black) en `pyproject.toml` y `tests/`
- [X] T004 [P] Configurar gestión de entorno sin secretos en código (modelo de Claude, credencial API, URL del MCP Gateway, URL del core) en `src/shared/config.py` leyendo variables de entorno

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Infraestructura transversal que US1 necesita y que los módulos futuros (tarjetas,
préstamos, movimientos) reutilizarán.

**⚠️ CRITICAL**: Ninguna tarea de US1 puede empezar hasta terminar esta fase.

- [X] T005 [P] Implementar el contexto de seguridad en `src/shared/seguridad/contexto.py`: validar el JWT de usuario y extraer la terna; cita `data-model.md` → `ContextoDeSeguridad.sub` (sensible, no exponer en claro), `ContextoDeSeguridad.azp`, `ContextoDeSeguridad.conversacionId`. Rechaza contexto inválido/expirado (soporta FR-004)
- [X] T006 [P] Implementar auditoría estructurada sin PII en `src/shared/auditoria.py`: escribe `RegistroAuditoria`; cita `data-model.md` → `RegistroAuditoria.subRef` (referencia no reversible del `sub`, nunca el `sub` en claro), `RegistroAuditoria.conversacionId`, `RegistroAuditoria.timestamp`, `RegistroAuditoria.operacion`, `RegistroAuditoria.resultado` (enum `ok|sin_cuentas|no_autenticado|error_origen`), `RegistroAuditoria.numCuentas`
- [X] T007 Documentar el registro del MCP de Cuentas en el MCP Gateway en `gateway/registro-mcp-cuentas.md` (el servicio de tokenización NO se registra; conforme Principio IV)

**Checkpoint**: Contexto de seguridad, auditoría y registro del Gateway listos — puede iniciar US1.

---

## Phase 3: User Story 1 - Consultar mis cuentas (Priority: P1) 🎯 MVP

**Goal**: Un cliente autenticado pide ver sus cuentas y el agente (LangChain + Claude), usando
la única tool `consultar_cuentas`, responde con tipo, moneda, saldo disponible y estado, con
tono amable y servicial. Pertenencia garantizada por JWT. (Datos en claro — SEC-001.)

**Independent Test**: Autenticar un cliente de prueba con cuentas conocidas; pedir "muéstrame
mis cuentas"; verificar que devuelve exactamente sus cuentas con los datos correctos y tono
amable, y que no aparecen cuentas de terceros (escenarios E1, E3 de quickstart.md).

### Tests for User Story 1 ⚠️

> **NOTA: Escribir estos tests PRIMERO y verque FALLEN antes de implementar.**

- [X] T008 [P] [US1] Contract test de la tool del agente en `tests/contract/test_agent_tool_consultar_cuentas.py`: verifica INV-2 (solo cuentas del `sub`), INV-3 (`no_autenticado` sin contexto, no llama al MCP), INV-4 (`error_origen` sin filtrar detalles) según `contracts/agent-tool.consultar_cuentas.md`
- [X] T009 [P] [US1] Contract test del MCP de Cuentas en `tests/contract/test_mcp_cuentas_consultar_cuentas.py`: verifica INV-M2 (pertenencia por JWT, sin filtro por parámetro de identidad) e INV-M5 (auditoría en todos los caminos sin PII) según `contracts/mcp-cuentas.consultar_cuentas.md`
- [X] T010 [P] [US1] Integration tests de flujo feliz y pertenencia en `tests/integration/test_consulta_cuentas.py`: E1 (cliente con cuentas), E3 (no devuelve cuentas de terceros), E5 (cliente sin cuentas → `sin_cuentas`) con dobles de core
- [X] T011 [P] [US1] Integration tests de errores/alcance en `tests/integration/test_consulta_cuentas_errores.py`: E4 (sin autenticación → `no_autenticado`), E6 (fuera de alcance, no inventa), E7 (fallo de origen → `error_origen`)
- [X] T012 [P] [US1] Test de reproducción de brecha **SEC-001** (E2) en `tests/integration/test_sec001_datos_en_claro.py`: documenta que hoy el número de cuenta aparece en claro en la salida de la tool, y afirma que la auditoría de negocio SÍ queda sin PII (FR-010). Marcar como `xfail`/brecha conocida con referencia a [`WARNING.MD`](../../docs/WARNING.MD)

### Implementation for User Story 1

- [X] T013 [P] [US1] Definir los tipos de datos en `src/mcp_cuentas/models.py`: cita `data-model.md` → `Cuenta.numeroCuenta` (sensible), `Cuenta.tipo` (enum `ahorros|corriente`), `Cuenta.moneda` (ISO 4217), `Cuenta.saldoDisponible` (decimal), `Cuenta.estado` (enum `activa|bloqueada|inactiva|cerrada`); y `ResumenCuenta.numeroCuenta` (expuesto EN CLARO — SEC-001), `ResumenCuenta.tipo`, `ResumenCuenta.moneda`, `ResumenCuenta.saldoDisponible`, `ResumenCuenta.estado`
- [X] T014 [US1] Implementar el cliente del core bancario en `src/mcp_cuentas/clients/core_cuentas.py`: consulta las cuentas del cliente usando el JWT del usuario (nunca por identidad recibida en parámetros); soporta filtro opcional por `tipo`. Depende de T013
- [X] T015 [US1] Implementar el handler `consultar_cuentas` en `src/mcp_cuentas/handlers/consultar_cuentas.py`: orden de procesamiento de `contracts/mcp-cuentas.consultar_cuentas.md` (validar JWT → consultar core con JWT → construir `ResumenCuenta[]` EN CLARO (SEC-001) → auditar → devolver); resultado ∈ `ok|sin_cuentas|error_origen`. Depende de T005, T006, T013, T014
- [X] T016 [US1] Registrar la operación `consultar_cuentas` en el servidor MCP en `src/mcp_cuentas/server.py` (exige token de aplicación + JWT; contexto en tokens firmados, nunca en el body). Depende de T015
- [X] T017 [P] [US1] Redactar el system prompt de persona en `src/agent/prompts/system_prompt.py`: tono amable y servicial, español, límites de alcance (solo cuentas; no inventa; no opera), mensajes de error corteses (FR-006, FR-008, SC-004)
- [X] T018 [US1] Implementar la tool `consultar_cuentas` del agente en `src/agent/tools/consultar_cuentas.py`: cliente del MCP de Cuentas vía MCP Gateway (no toca el core); entrada opcional `tipo` (sin parámetros de número de cuenta/id/nombre); salida y estados según `contracts/agent-tool.consultar_cuentas.md`. Depende de T016
- [X] T019 [US1] Ensamblar el agente LangChain + Claude en `src/agent/app.py`: cargar system prompt (T017), registrar la única tool (T018), gestionar los caminos `no_autenticado`/`error_origen` con tono amable. Depende de T017, T018

**Checkpoint**: US1 funcional y testeable de forma independiente (datos en claro, SEC-001).

---

## Phase 4: Polish & Cross-Cutting Concerns

**Purpose**: Cierre, seguridad y validación transversal.

- [X] T020 [P] Actualizar [`WARNING.MD`](../../docs/WARNING.MD): confirmar SEC-001 como `Abierta/Aceptada (temporal)` y enlazar el test de detección `tests/integration/test_sec001_datos_en_claro.py`
- [X] T021 Ejecutar la puerta de seguridad de `quickstart.md`: pertenencia por JWT (INV-2/INV-M2), sin consulta sin contexto (INV-3), auditoría sin PII (INV-M5), y revisión del threat model de `research.md` (T1/T5/T7 como riesgo residual por SEC-001)
- [ ] T022 Ejecutar la validación completa de `quickstart.md` (E1–E8) y registrar resultados; E2 debe reproducir SEC-001 y E8 verificar tono (≥90% amable)
  - **Estado**: E1–E5, E7 y E2 (SEC-001) verificados por la suite `pytest` (21 passed, 1 xfailed). Pendiente: E6 (fuera de alcance) y E8 (tono ≥90%) requieren ejecución con Claude en vivo (`ANTHROPIC_API_KEY`), no automatizable de forma determinista aquí.
- [X] T023 [P] Actualizar documentación del módulo en `gateway/registro-mcp-cuentas.md` y notas de ejecución en `src/` README si aplica

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias — empieza de inmediato.
- **Foundational (Phase 2)**: depende de Setup — BLOQUEA a US1.
- **User Story 1 (Phase 3)**: depende de Foundational.
- **Polish (Phase 4)**: depende de US1 completa.

### Within User Story 1

- Tests (T008–T012) escritos y en FALLO antes de implementar.
- Modelos (T013) → cliente core (T014) → handler (T015) → servidor MCP (T016) → tool (T018) → agente (T019).
- System prompt (T017) es paralelo a la cadena del MCP.

### Parallel Opportunities

- Setup: T003 y T004 en paralelo tras T001/T002.
- Foundational: T005 y T006 en paralelo.
- US1 tests: T008, T009, T010, T011, T012 en paralelo.
- US1 impl: T013 y T017 en paralelo; luego la cadena T014→T015→T016→T018→T019.
- Polish: T020 y T023 en paralelo.

---

## Parallel Example: User Story 1

```bash
# Escribir todos los tests de US1 juntos (deben fallar primero):
Task: "Contract test tool del agente en tests/contract/test_agent_tool_consultar_cuentas.py"
Task: "Contract test MCP en tests/contract/test_mcp_cuentas_consultar_cuentas.py"
Task: "Integration E1/E3/E5 en tests/integration/test_consulta_cuentas.py"
Task: "Integration E4/E6/E7 en tests/integration/test_consulta_cuentas_errores.py"
Task: "Reproducción SEC-001 (E2) en tests/integration/test_sec001_datos_en_claro.py"

# Arrancar en paralelo lo independiente de la implementación:
Task: "Tipos de datos en src/mcp_cuentas/models.py"
Task: "System prompt en src/agent/prompts/system_prompt.py"
```

---

## Implementation Strategy

### MVP First (solo User Story 1)

1. Completar Phase 1: Setup.
2. Completar Phase 2: Foundational (CRÍTICO — bloquea US1).
3. Completar Phase 3: User Story 1.
4. **PARAR y VALIDAR**: probar US1 de forma independiente (E1–E8), confirmando que SEC-001 se
   reproduce y queda registrada en `WARNING.MD`.
5. Demo en entorno de prueba (NO datos reales mientras SEC-001 esté abierta).

### Incremental Delivery

- Este es el módulo 1. Los siguientes módulos (tarjetas, préstamos, movimientos) y la
  **remediación de SEC-001** (integrar el servicio de tokenización) se abordarán como features
  posteriores, reutilizando `src/shared/` (seguridad, auditoría).

---

## Notes

- `[P]` = archivos distintos, sin dependencias.
- `[US1]` mapea la tarea a la historia de usuario para trazabilidad.
- Verificar que los tests fallan antes de implementar.
- **Seguridad**: mientras SEC-001 esté abierta, no usar datos reales; mantener `WARNING.MD` al día.
- Commit tras cada tarea o grupo lógico.
