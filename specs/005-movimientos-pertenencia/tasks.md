---

description: "Task list — Selección de producto y validación de pertenencia en movimientos"
---

# Tasks: Selección de producto y validación de pertenencia en movimientos

**Input**: Design documents from `/specs/005-movimientos-pertenencia/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: SE INCLUYEN. Los contratos definen invariantes verificables (INV-AP*/INV-MP*) y el
`quickstart.md` define escenarios con pytest. Siendo el eje de la feature la **autorización por
pertenencia** (objetivo rector del proyecto), las pruebas del camino adversarial (producto ajeno /
inexistente, indistinguibilidad, auditoría sin número) son parte indispensable del entregable.

> ⚠️ **Gap SEC-004 vigente** (ver [`WARNING.MD`](../../docs/WARNING.MD)): los movimientos siguen viajando
> **en claro** (sin tokenización). Novedad de `005`: el `numero` del producto entra además como
> **entrada** del LLM (mismo dato) → nota aditiva a SEC-004, no abre brecha nueva (research.md D6).
> Uso solo en entorno de prueba (`MANUBANK_CORE_FAKE=true`).

**Organization**: Tareas agrupadas por historia de usuario. **US1 (P1)** = selección por número +
pertenencia para **cuentas** (MVP: ya incluye el bloqueo de productos ajenos). **US2 (P2)** = espejo
para **tarjetas**. **US3 (P1)** = garantía de seguridad transversal (indistinguibilidad ajeno/
inexistente y auditoría del intento, sobre ambos productos).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede correr en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: Historia de usuario (US1, US2, US3)
- Rutas de archivo exactas en cada descripción

## Path Conventions

Proyecto backend Python (ver plan.md §Project Structure): `src/`, `tests/`, `gateway/` y
`docker-compose.yml` en la raíz. Los MCP de Cuentas (001), Tarjetas (003), el gateway (002), la
consulta de movimientos (004) y `src/shared` ya existen y se reutilizan. **No se crean módulos,
targets ni servicios nuevos**; el único archivo nuevo es `src/shared/identificadores.py`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirmar que la capacidad es un cambio aditivo sobre la cadena de `004`, sin nueva
topología.

- [X] T001 Verificar que NO se requieren cambios de topología: `gateway/agentgateway/config.yaml` y `docker-compose.yml` quedan **sin cambios** (el `numero` es un parámetro más de operaciones de MCP ya publicados) y que `src/agent/clients/resolucion.py` ya resuelve nombres de tool prefijados por el gateway (D1); dejar constancia en el checkpoint

**Checkpoint**: Confirmado que no hay nueva infraestructura — puede empezar la fase Foundational.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Primitivas transversales **aditivas** que usan todas las historias: el nuevo resultado
de auditoría y el normalizador de números. Bloquea a US1/US2/US3.

**⚠️ CRITICAL**: Ninguna tarea de US1/US2/US3 puede empezar hasta terminar esta fase.

- [X] T002 Ampliar `src/shared/auditoria.py` de forma aditiva: extender el `Literal Resultado` con `no_pertenece`; cita `data-model.md` → `RegistroAuditoria.resultado` (añade `no_pertenece` al enum existente). Sin tocar los sitios de llamada de 001/003/004 (cambio retro-compatible)
- [X] T003 [P] Crear `src/shared/identificadores.py` con `normalizar_numero(valor: str) -> str` (elimina espacios y guiones; sin coincidencias parciales); cita `data-model.md` → `SelectorDeProducto.numero` (normalización) y `ProductosDelUsuario.numeros` (comparación normalizada). Docstring en español
- [X] T004 Ejecutar `.venv/bin/python -m pytest -q` para confirmar que la suite de 001/002/003/004 sigue **verde** tras los cambios aditivos de T002/T003. Depende de T002, T003

**Checkpoint**: Auditoría y normalizador listos, suite previa verde — puede iniciar US1.

---

## Phase 3: User Story 1 - Movimientos de una cuenta que indico por su número (Priority: P1) 🎯 MVP

**Goal**: Un cliente autenticado indica el número de **su** cuenta y el agente responde con los
movimientos **solo de esa cuenta**; la pertenencia se valida aguas arriba con el JWT, de modo que un
número que no es suyo (ajeno o inexistente) devuelve `no_pertenece` sin datos. Sin número ⇒
comportamiento de `004`.

**Independent Test**: Autenticar a `cli-001` (dueño de una cuenta conocida con movimientos) e indicar
ese número ⇒ solo esos movimientos; indicar el número de `cli-003` o uno inexistente ⇒ `no_pertenece`
sin datos; omitir el número ⇒ todos sus productos (`004`).

### Tests for User Story 1 ⚠️ (escribir primero; deben FALLAR antes de implementar)

- [X] T005 [US1] Ampliar los dobles de prueba para pertenencia cruzada de cuentas: añadir un segundo titular `cli-003` dueño de una cuenta distinta (p. ej. `0022-2233-4455-5555`, con movimientos) en `CoreCuentasFake` (`src/mcp_cuentas/clients/core_cuentas.py` demo) y en los fixtures de `tests/conftest.py`; dar soporte al argumento `numero` en el doble `McpClientFake` de `tests/conftest.py`
- [X] T006 [P] [US1] Tests unitarios del handler de cuentas en `tests/unit/test_movimientos_cuenta_pertenencia.py`: (a) número propio con actividad ⇒ `ok` y **solo** esa cuenta; (b) número propio sin actividad en el periodo ⇒ `sin_movimientos`; (c) número de `cli-003` (ajeno) ⇒ `no_pertenece` sin movimientos; (d) número inexistente ⇒ `no_pertenece` **idéntico** a (c); (e) sin `numero` ⇒ comportamiento `004`; (f) número con espacios/guiones ⇒ normaliza y ⇒ `ok` (INV-MP1..MP7)
- [X] T007 [P] [US1] Test unitario en `tests/unit/test_core_cuentas.py`: `CoreCuentasFake.movimientos_de_cuenta(..., numero=...)` devuelve solo los movimientos de ese número (comparación normalizada)
- [X] T008 [P] [US1] Test unitario en `tests/unit/test_tools_agente.py`: `EntradaConsultarMovimientosCuenta` expone el campo opcional `numero` (INV-AP1) y `_run` lo reenvía al cliente

### Implementation for User Story 1

- [X] T009 [US1] En `src/mcp_cuentas/clients/core_cuentas.py` añadir el parámetro opcional `numero: str | None = None` a `movimientos_de_cuenta` en el `Protocol`, en `CoreCuentasHttp` (query param `numero`) y en `CoreCuentasFake` (filtrar `m.numero_cuenta` por `normalizar_numero`); cita `data-model.md` → `SelectorDeProducto.numero`. Depende de T003
- [X] T010 [US1] En `src/mcp_cuentas/handlers/consultar_movimientos.py` añadir el parámetro `numero: str | None` y el paso de **pertenencia** (orden JWT → periodo → pertenencia → movimientos → auditar → devolver): si `numero` está presente, resolver `core.cuentas_del_usuario(jwt_usuario=...)`, y si `normalizar_numero(numero)` no está entre sus números ⇒ auditar y devolver `no_pertenece` (sin consultar movimientos); si pertenece, pasar `numero` al core; cita `data-model.md` → `RespuestaConsulta.resultado` (`no_pertenece`) y `ProductosDelUsuario.numeros` (INV-MP1..MP6). Depende de T002, T003, T009
- [X] T011 [US1] En `src/mcp_cuentas/server.py` añadir `numero: str | None = None` a `consultar_movimientos_cuenta_tool` y reenviarlo al handler; actualizar el docstring (acepta número de cuenta opcional). Depende de T010
- [X] T012 [US1] En `src/agent/clients/mcp_cuentas_http.py` añadir `numero` a `consultar_movimientos_cuenta` e incluirlo en `argumentos` solo si viene informado. Depende de T011
- [X] T013 [US1] En `src/agent/tools/consultar_movimientos_cuenta.py` añadir el campo opcional `numero` a `EntradaConsultarMovimientosCuenta` (con `description` que guíe al LLM a pasarlo cuando el cliente nombre una cuenta), al `Protocol`, a `_run` y actualizar `_DESCRIPCION` (acepta número de cuenta opcional; identidad desde el contexto, no del LLM); cita `data-model.md` → `SelectorDeProducto.numero` (INV-AP1/AP2/AP4). Depende de T012
- [X] T014 [US1] Ejecutar `.venv/bin/python -m pytest tests/unit -k "cuenta or movimientos or tools" -q` y dejar verdes T006/T007/T008. Depende de T005–T013

**Checkpoint**: US1 funcional y testeable — el MVP ya entrega el bloqueo de cuentas ajenas.

---

## Phase 4: User Story 2 - Movimientos de una tarjeta que indico por su número (Priority: P2)

**Goal**: Espejo de US1 para **tarjetas**: el cliente indica el número de su tarjeta y recibe solo sus
movimientos; número ajeno/inexistente ⇒ `no_pertenece`.

**Independent Test**: Autenticar a `cli-001` (dueño de una tarjeta conocida con consumos) e indicar
ese número ⇒ solo esos consumos; indicar la tarjeta de `cli-003` o una inexistente ⇒ `no_pertenece`.

### Tests for User Story 2 ⚠️ (escribir primero; deben FALLAR antes de implementar)

- [X] T015 [US2] Ampliar los dobles para pertenencia cruzada de tarjetas: `cli-003` dueño de una tarjeta distinta (p. ej. `4222-...-5555`, con consumos) en `CoreTarjetasFake` (`src/mcp_tarjetas/clients/core_tarjetas.py` demo) y en los fixtures de `tests/conftest.py`
- [X] T016 [P] [US2] Tests unitarios del handler de tarjetas en `tests/unit/test_movimientos_tarjeta_pertenencia.py` (espejo de T006: ok propio / sin_movimientos / no_pertenece ajeno / no_pertenece inexistente idéntico / sin numero=004 / normalización)
- [X] T017 [P] [US2] Test unitario en `tests/unit/test_core_tarjetas.py`: `CoreTarjetasFake.movimientos_de_tarjeta(..., numero=...)` devuelve solo los movimientos de ese número (normalizado)
- [X] T018 [P] [US2] Test unitario en `tests/unit/test_tools_agente.py`: `EntradaConsultarMovimientosTarjeta` expone el campo opcional `numero` y `_run` lo reenvía

### Implementation for User Story 2

- [X] T019 [US2] En `src/mcp_tarjetas/clients/core_tarjetas.py` añadir `numero: str | None = None` a `movimientos_de_tarjeta` (`Protocol`, `CoreTarjetasHttp` query param, `CoreTarjetasFake` filtro normalizado por `numero_tarjeta`); cita `data-model.md` → `SelectorDeProducto.numero`. Depende de T003
- [X] T020 [US2] En `src/mcp_tarjetas/handlers/consultar_movimientos.py` añadir `numero` y el paso de pertenencia vía `core.tarjetas_del_usuario(...)` (espejo de T010); cita `data-model.md` → `RespuestaConsulta.resultado` (`no_pertenece`) y `ProductosDelUsuario.numeros`. Depende de T002, T003, T019
- [X] T021 [US2] En `src/mcp_tarjetas/server.py` añadir `numero: str | None = None` a `consultar_movimientos_tarjeta_tool` y reenviarlo. Depende de T020
- [X] T022 [US2] En `src/agent/clients/mcp_tarjetas_http.py` añadir `numero` a `consultar_movimientos_tarjeta`. Depende de T021
- [X] T023 [US2] En `src/agent/tools/consultar_movimientos_tarjeta.py` añadir el campo `numero` (Entrada, Protocol, `_run`, `_DESCRIPCION`); cita `data-model.md` → `SelectorDeProducto.numero`. Depende de T022
- [X] T024 [US2] Ejecutar `.venv/bin/python -m pytest tests/unit -k "tarjeta" -q` y dejar verdes T016/T017/T018. Depende de T015–T023

**Checkpoint**: US1 y US2 funcionan de forma independiente para cuentas y tarjetas.

---

## Phase 5: User Story 3 - Un producto ajeno queda bloqueado sin filtrar nada (Priority: P1)

**Goal**: Garantía de seguridad transversal: ajeno **e** inexistente son **indistinguibles**, no
filtran atributos y el intento se **audita sin número ni PII**, para cuentas y tarjetas. (La lógica
de `no_pertenece` se implementó en US1/US2; esta fase la **prueba y endurece** como objetivo rector.)

**Independent Test**: Como `cli-001`, pedir el producto de `cli-003` y uno inexistente (cuenta y
tarjeta) ⇒ respuestas idénticas sin datos; el log registra `no_pertenece` sin el número.

### Tests for User Story 3 ⚠️

- [X] T025 [P] [US3] Test de integración en `tests/integration/test_pertenencia_movimientos.py`: `cli-001` solicita la cuenta de `cli-003` ⇒ `no_pertenece` sin movimientos; ídem tarjeta (IDOR/BOLA, TP1, INV-MP2). Depende de US1 y US2
- [X] T026 [P] [US3] Test de **indistinguibilidad** en `tests/integration/test_pertenencia_movimientos.py`: para cuenta y tarjeta, la respuesta ante un número **ajeno** es idéntica a la de un número **inexistente** (mismo `resultado`, misma forma, sin atributos) (TP2, SC-002/SC-003)
- [X] T027 [P] [US3] Test de auditoría en `tests/integration/test_pertenencia_movimientos.py` (capturando el log `manubank.auditoria`): el intento `no_pertenece` registra `resultado=no_pertenece`, `num_items=0` y `periodo`, **sin** el número ni PII (INV-MP5, FR-009, SC-004)

### Implementation for User Story 3

- [X] T028 [US3] Si algún test de T025–T027 falla, endurecer la indistinguibilidad y/o la auditoría en `src/mcp_cuentas/handlers/consultar_movimientos.py` y `src/mcp_tarjetas/handlers/consultar_movimientos.py` (garantizar que `no_pertenece` nunca emite el número ni datos del recurso); re-ejecutar hasta verde. Depende de T025, T026, T027

**Checkpoint**: El objetivo de seguridad (pertenencia por selector) queda verificado en ambos productos.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Guía del agente, registro de brechas/decisiones y validación end-to-end.

- [X] T029 [P] Actualizar `src/agent/prompts/system_prompt.py`: en los dos puntos de movimientos, indicar que el cliente puede nombrar una cuenta/tarjeta concreta y que, en ese caso, se envía su número a la herramienta; añadir regla de redacción para `no_pertenece` (comunicar con amabilidad que no se encuentra ese producto asociado al cliente, **sin** afirmar si existe)
- [X] T030 [P] Actualizar `WARNING.MD`: nota **aditiva** en SEC-004 indicando que `005` acepta el número de producto como **entrada** del LLM (mismo dato en claro, solo entorno de prueba) y que la validación de pertenencia **mitiga** la relajación de INV-AMV5; **no** se abre SEC nueva (research.md D6)
- [X] T031 [P] Actualizar `CLAUDE.md` con las decisiones transversales `[005]` (una línea por decisión): selector `numero` = selector, nunca identidad; pertenencia aguas arriba con el JWT y resultado `no_pertenece` indistinguible de inexistente; helper `src/shared/identificadores.py`; supersesión de INV-AMV5 de `004`
- [X] T032 [P] Ejecutar `.venv/bin/ruff check src tests` y `.venv/bin/black src tests` (autocorregir)
- [X] T033 Ejecutar la suite completa `.venv/bin/python -m pytest -q` y validar los escenarios E1–E9 de `quickstart.md`. Depende de todas las anteriores

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias.
- **Foundational (Phase 2)**: tras Setup; **BLOQUEA** todas las historias (T002/T003 son prerequisito).
- **US1 (Phase 3)**: tras Foundational. MVP; entrega ya el bloqueo de cuentas ajenas.
- **US2 (Phase 4)**: tras Foundational. Independiente de US1 (archivos distintos del módulo tarjetas).
- **US3 (Phase 5)**: tras Foundational; sus **tests** dependen de US1 (parte cuenta) y US2 (parte
  tarjeta). Es P1 por criticidad de seguridad, pero valida código ya entregado en US1/US2.
- **Polish (Phase 6)**: tras completar las historias deseadas.

### Within Each User Story

- Fixtures/dobles (T005, T015) → tests (deben fallar) → implementación (core → handler → server →
  cliente HTTP → tool) → ejecución verde.

### Parallel Opportunities

- T003 ‖ (parte de) T002 en Foundational.
- US1 y US2 pueden desarrollarse **en paralelo** (módulos `mcp_cuentas` vs `mcp_tarjetas`, archivos
  distintos) una vez terminada la Foundational.
- Dentro de cada historia, los tests marcados [P] (T006/T007/T008; T016/T017/T018) corren en paralelo.
- En Polish, T029/T030/T031/T032 son [P] (archivos distintos); T033 va al final.

---

## Parallel Example: User Story 1

```bash
# Tras T005 (fixtures), lanzar los tests de US1 en paralelo (deben fallar):
Task: "Tests unitarios handler cuentas en tests/unit/test_movimientos_cuenta_pertenencia.py"
Task: "Test unitario core_cuentas numero en tests/unit/test_core_cuentas.py"
Task: "Test unitario tool cuenta expone numero en tests/unit/test_tools_agente.py"
```

---

## Implementation Strategy

### MVP First (User Story 1)

1. Phase 1 (Setup) → Phase 2 (Foundational: auditoría + normalizador).
2. Phase 3 (US1): selección por número + pertenencia para **cuentas**.
3. **STOP y VALIDAR**: una cuenta propia devuelve solo sus movimientos; una ajena/inexistente ⇒
   `no_pertenece`. El MVP ya cumple el objetivo de seguridad para cuentas.

### Incremental Delivery

1. Foundational listo.
2. US1 (cuentas) → validar → demo (MVP, incluye bloqueo de ajenas).
3. US2 (tarjetas) → validar → demo.
4. US3 → verificación adversarial transversal (indistinguibilidad + auditoría).
5. Polish → prompt, WARNING.MD, CLAUDE.md, quickstart.

---

## Notes

- `[P]` = archivos distintos, sin dependencias pendientes.
- Cambios **aditivos**: no romper 001/002/003/004 (T004 lo verifica tras la Foundational).
- `numero` es un **selector**: la identidad/pertenencia salen siempre del JWT (`sub`), nunca del
  número recibido (Principio III).
- `no_pertenece` ≠ `sin_movimientos`; ajeno ≡ inexistente (indistinguible).
- SEC-004 sigue abierta; la auditoría nunca registra el número ni datos del recurso.
- Commit tras cada tarea o grupo lógico.
