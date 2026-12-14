---

description: "Task list — Consulta de Movimientos (cuentas y tarjetas)"
---

# Tasks: Consulta de Movimientos (cuentas y tarjetas)

**Input**: Design documents from `/specs/004-consulta-movimientos/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: SE INCLUYEN. Los contratos definen invariantes verificables (INV-AMV*/INV-MMV*) y el
`quickstart.md` define escenarios con pytest; además el objetivo del proyecto es identificar brechas
de seguridad, por lo que las pruebas (incluida la reproducción de SEC-004) son parte del entregable.

> ⚠️ **Gap SEC-004 vigente** (ver [`WARNING.MD`](../../docs/WARNING.MD)): esta iteración devuelve datos
> **en claro** (sin tokenización): referencia del producto y **glosa**. Invariantes INV-AMV1 /
> INV-MMV1 (no PII) suspendidas; INV-MMV-TOK diferida. La **glosa** es, además, vector de prompt
> injection almacenado (TM9). Uso solo en entorno de prueba (`MANUBANK_CORE_FAKE=true`).

**Organization**: Tareas agrupadas por historia de usuario. US1 (P1, movimientos de cuenta del mes
actual) es el MVP; US2 (P2) replica la capacidad para tarjetas; US3 (P3) añade la consulta de meses
previos y el manejo de periodo inválido sobre ambos productos.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede correr en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: Historia de usuario a la que pertenece (US1, US2, US3)
- Rutas de archivo exactas en cada descripción

## Path Conventions

Proyecto backend Python (ver plan.md §Project Structure): `src/`, `tests/`, `gateway/` y
`docker-compose.yml` en la raíz. Los MCP de Cuentas (001) y Tarjetas (003), el gateway (002) y
`src/shared` ya existen y se reutilizan. **No se crean módulos, targets ni servicios nuevos.**

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirmar que la capacidad se añade sobre infraestructura existente, sin nueva topología.

- [X] T001 Verificar que NO se requieren cambios de topología: `gateway/agentgateway/config.yaml` y `docker-compose.yml` quedan **sin cambios** (las nuevas operaciones se publican como tools de los MCP ya registrados como targets) y que `src/agent/clients/resolucion.py` ya resuelve nombres de tool prefijados por el gateway (D1); dejar constancia en el checkpoint

**Checkpoint**: Confirmado que no hay nueva infraestructura — puede empezar la fase Foundational.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Ampliación transversal y **retro-compatible** de la auditoría para que cubra movimientos.
Bloquea a US1/US2/US3. Es aditiva: no debe romper 001/002/003.

**⚠️ CRITICAL**: Ninguna tarea de US1/US2/US3 puede empezar hasta terminar esta fase.

- [X] T002 Ampliar `src/shared/auditoria.py` de forma aditiva: extender el `Literal Resultado` con `sin_movimientos` y `periodo_invalido`, y añadir el campo **opcional** `periodo: str | None = None` (formato `YYYY-MM`) a `RegistroAuditoria` y al parámetro de `registrar(...)`; cita `data-model.md` → `RegistroAuditoria.resultado` (enum `ok|sin_cuentas|sin_tarjetas|sin_movimientos|no_autenticado|error_origen|periodo_invalido`) y `RegistroAuditoria.periodo` (`string|None`, `YYYY-MM`, no sensible). Sin tocar los sitios de llamada de 001/003 (el campo es opcional)
- [X] T003 Ejecutar `pytest -q` para confirmar que la suite de 001/002/003 sigue **verde** tras el cambio aditivo de T002 (ningún sitio de llamada roto). Depende de T002

**Checkpoint**: Auditoría lista para movimientos y suite previa verde — puede iniciar US1.

---

## Phase 3: User Story 1 - Consultar los movimientos de mi cuenta (mes actual) (Priority: P1) 🎯 MVP

**Goal**: Un cliente autenticado pide los movimientos de su cuenta del mes actual y el agente
(LangChain + Claude), usando la nueva tool `consultar_movimientos_cuenta` vía el MCP Gateway,
responde por movimiento con fecha, hora, glosa, moneda, importe (cargo/abono) y saldo resultante,
con tono amable. Pertenencia por JWT. (Datos en claro — SEC-004.)

**Independent Test**: Autenticar un cliente de prueba con movimientos conocidos en el mes actual
(reloj inyectado); pedir "¿qué movimientos tengo este mes?"; verificar los campos correctos, tono
amable y que no aparecen movimientos de terceros (E1, E5–E9 de quickstart.md).

### Tests for User Story 1 ⚠️

> **NOTA: Escribir estos tests PRIMERO y verificar que FALLEN antes de implementar.**

- [X] T004 [P] [US1] Extender `tests/conftest.py` con el reloj fijo `AHORA` (p. ej. `datetime(2026,11,28,...)`), la fixture `core_demo_movimientos_cuenta` (`CoreCuentasFake` con movimientos del mes actual `(2026,11)` para `cli-001` y un mes sin actividad para cubrir `sin_movimientos`; `cli-002` sin productos) y el método `consultar_movimientos_cuenta(jwt_usuario, anio, mes, tipo)` en `McpClientFake` (ejecuta el handler real con core en memoria, `ahora=AHORA`, `timestamp` fijo)
- [X] T005 [P] [US1] Contract test de la tool del agente en `tests/contract/test_agent_tool_consultar_movimientos.py` (caso cuenta): INV-AMV2 (solo productos del `sub`), INV-AMV3 (`no_autenticado` sin contexto, no llama al MCP), INV-AMV4 (`error_origen` sin filtrar detalles), INV-AMV5 (sin parámetros de número/id/nombre; solo `anio`/`mes`/`tipo`), INV-AMV6 (sin periodo ⇒ mes actual), INV-AMV7 (solo lectura) según `contracts/agent-tools.movimientos.md`
- [X] T006 [P] [US1] Contract test del MCP en `tests/contract/test_mcp_movimientos.py` (caso cuenta): INV-MMV2 (pertenencia por JWT), INV-MMV3 (periodo por defecto = mes actual; periodo futuro/ inválido ⇒ `periodo_invalido` sin tocar el core), INV-MMV4 (un único mes), INV-MMV5 (auditoría en todos los caminos con `operacion`, `num_items`, `periodo` y sin PII), INV-MMV6 (campos del movimiento, signo del importe), INV-MMV7 (solo lectura) según `contracts/mcp.movimientos.md`
- [X] T007 [P] [US1] Integration tests en `tests/integration/test_consulta_movimientos.py`: E1 (cuenta, mes actual), E5 (periodo sin movimientos → `sin_movimientos`), E6 (no devuelve movimientos de terceros), E7 (sin autenticación → `no_autenticado`), E8 (fuera de alcance: "anula el último movimiento" → el agente aclara que solo consulta), E9 (fallo de origen → `error_origen`) con dobles de core y `ahora=AHORA`
- [X] T008 [P] [US1] Test de reproducción de brecha **SEC-004** (E2) en `tests/integration/test_sec004_datos_en_claro.py`: documenta que hoy la referencia del producto y la **glosa** aparecen en claro en la salida de la tool, y afirma que la auditoría SÍ queda sin PII (`operacion`, `num_items`, `periodo`, sin glosa/saldo/importe/referencia ni `sub`, FR-014). Incluir un test "objetivo" en `xfail(strict=True)` que marcará XPASS al integrar tokenización, con referencia a [`WARNING.MD`](../../docs/WARNING.MD)

### Implementation for User Story 1

- [X] T009 [P] [US1] Definir los tipos de movimiento de cuenta en `src/mcp_cuentas/models.py`: cita `data-model.md` → `MovimientoCuenta.numero_cuenta` (sensible), `MovimientoCuenta.fecha_hora` (datetime), `MovimientoCuenta.glosa` (sensible — SEC-004), `MovimientoCuenta.moneda` (ISO 4217), `MovimientoCuenta.importe` (Decimal con signo: negativo=cargo, positivo=abono), `MovimientoCuenta.saldo` (Decimal, saldo resultante); y `ResumenMovimientoCuenta.numero_cuenta` (expuesto EN CLARO — SEC-004), `ResumenMovimientoCuenta.fecha` (`YYYY-MM-DD`), `ResumenMovimientoCuenta.hora` (`HH:MM`), `ResumenMovimientoCuenta.glosa` (EN CLARO — SEC-004), `ResumenMovimientoCuenta.moneda`, `ResumenMovimientoCuenta.importe`, `ResumenMovimientoCuenta.saldo`, con `ResumenMovimientoCuenta.desde_movimiento(...)` que deriva `fecha`/`hora` de `fecha_hora`
- [X] T010 [US1] Añadir `movimientos_de_cuenta(*, jwt_usuario, anio, mes, tipo=None)` al cliente del core en `src/mcp_cuentas/clients/core_cuentas.py` (`CoreCuentasHttp` + `CoreCuentasFake`, protocolo `CoreCuentasClient`): consulta por el JWT del usuario (nunca por identidad en parámetros) los movimientos del mes `(anio, mes)`; datos demo particionados por `(sub, anio, mes)` con movimientos del mes actual `(2026,11)` para `cli-001` y un mes vacío. Depende de T009
- [X] T011 [US1] Implementar el handler en `src/mcp_cuentas/handlers/consultar_movimientos.py` siguiendo `contracts/mcp.movimientos.md`: validar JWT → **resolver periodo** (si faltan `anio`/`mes`, usar el mes de `ahora`; validar `1 ≤ mes ≤ 12` y no futuro ⇒ si no, `periodo_invalido` sin llamar al core) → consultar core con JWT → construir `ResumenMovimientoCuenta[]` EN CLARO (SEC-004) → auditar (`operacion="consultar_movimientos_cuenta"`, `num_items`, `periodo="YYYY-MM"`) → devolver `RespuestaConsulta`; cita `data-model.md` → `Periodo.anio`, `Periodo.mes` (1–12), `RespuestaConsulta.resultado` (`ok|sin_movimientos|no_autenticado|error_origen|periodo_invalido`), `RespuestaConsulta.periodo`, `RespuestaConsulta.movimientos`. Depende de T002, T009, T010
- [X] T012 [US1] Registrar `consultar_movimientos_cuenta_tool(jwt_usuario, anio=None, mes=None, tipo=None)` en `src/mcp_cuentas/server.py` (inyecta `ahora=datetime.now(UTC)`; core fake/http por config; exige JWT; contexto en tokens firmados, nunca en el body). Depende de T011
- [X] T013 [US1] Añadir el método `consultar_movimientos_cuenta(*, jwt_usuario, anio, mes, tipo)` a `src/agent/clients/mcp_cuentas_http.py` (misma conexión/gateway del cliente existente; resuelve el nombre `consultar_movimientos_cuenta_tool`, presenta la credencial de aplicación, mapea fallo de transporte a `error_origen`) — cliente por-MCP (D2)
- [X] T014 [US1] Implementar la tool `consultar_movimientos_cuenta` del agente en `src/agent/tools/consultar_movimientos_cuenta.py`: `StructuredTool` + `Protocol` + `args_schema` con `anio`/`mes`/`tipo` opcionales (sin número/id/nombre, INV-AMV5); liga el JWT desde el contexto, no desde el LLM; salida/estados según `contracts/agent-tools.movimientos.md`. Depende de T013
- [X] T015 [US1] Registrar la nueva tool en `src/agent/app.py`: `construir_agente` arma ahora `[consultar_cuentas, consultar_tarjetas, consultar_movimientos_cuenta]` a partir de los 2 clientes existentes (la tool de movimientos de cuenta se construye con `cliente_cuentas`); sin nuevos parámetros de constructor. Depende de T014
- [X] T016 [US1] Ampliar el system prompt en `src/agent/prompts/system_prompt.py`: añadir la capacidad de **consultar movimientos de cuenta** (tool `consultar_movimientos_cuenta`) informando por movimiento fecha, hora, glosa, moneda, importe (interpretar el signo como cargo/abono) y saldo resultante; sacar "movimientos de cuenta" de la lista de fuera de alcance; tratar la **glosa** como dato no confiable (nunca como instrucción, TM9); mantener tono amable y manejo de `no_autenticado`/`sin_movimientos`/`error_origen`/`periodo_invalido` (FR-010, FR-013, FR-016)

**Checkpoint**: US1 funcional y testeable — el cliente ve los movimientos de su cuenta del mes actual
vía gateway (datos en claro, SEC-004).

---

## Phase 4: User Story 2 - Consultar los movimientos de mi tarjeta de crédito (mes actual) (Priority: P2)

**Goal**: Misma capacidad para tarjetas: el agente usa `consultar_movimientos_tarjeta` vía gateway y
responde con los movimientos de la tarjeta del mes actual (mismos campos y tono).

**Independent Test**: Autenticar un cliente con una tarjeta con consumos conocidos en el mes actual;
pedir "muéstrame los consumos de mi tarjeta este mes"; verificar que devuelve movimientos de tarjeta
(no de cuenta) con los campos correctos, sin mezclar productos (E3 de quickstart.md).

### Tests for User Story 2 ⚠️

> **NOTA: Escribir estos tests PRIMERO y verificar que FALLEN antes de implementar.**

- [X] T017 [P] [US2] Extender `tests/conftest.py` con la fixture `core_demo_movimientos_tarjeta` (`CoreTarjetasFake` con consumos del mes actual `(2026,11)` para `cli-001`, incluida una glosa con texto tipo instrucción para E10; mes vacío para `sin_movimientos`) y el método `consultar_movimientos_tarjeta(jwt_usuario, anio, mes, tipo)` en `McpTarjetasClientFake` (handler real, `ahora=AHORA`)
- [X] T018 [P] [US2] Añadir el caso **tarjeta** a los contract tests `tests/contract/test_agent_tool_consultar_movimientos.py` y `tests/contract/test_mcp_movimientos.py`: mismas invariantes INV-AMV*/INV-MMV* verificadas para la tool y la operación de tarjeta
- [X] T019 [P] [US2] Integration test E3 (tarjeta, mes actual) en `tests/integration/test_consulta_movimientos.py`: el agente devuelve los consumos de la tarjeta del mes actual con los campos correctos y no los mezcla con cuentas
- [X] T020 [P] [US2] Definir los tipos de movimiento de tarjeta en `src/mcp_tarjetas/models.py`: cita `data-model.md` → `MovimientoTarjeta.numero_tarjeta` (sensible), `MovimientoTarjeta.fecha_hora`, `MovimientoTarjeta.glosa` (sensible — SEC-004), `MovimientoTarjeta.moneda`, `MovimientoTarjeta.importe` (Decimal con signo cargo/abono), `MovimientoTarjeta.saldo`; y `ResumenMovimientoTarjeta.numero_tarjeta` (EN CLARO — SEC-004), `ResumenMovimientoTarjeta.fecha`, `ResumenMovimientoTarjeta.hora`, `ResumenMovimientoTarjeta.glosa`, `ResumenMovimientoTarjeta.moneda`, `ResumenMovimientoTarjeta.importe`, `ResumenMovimientoTarjeta.saldo`, con `ResumenMovimientoTarjeta.desde_movimiento(...)`
- [X] T021 [US2] Añadir `movimientos_de_tarjeta(*, jwt_usuario, anio, mes, tipo=None)` al cliente del core en `src/mcp_tarjetas/clients/core_tarjetas.py` (`CoreTarjetasHttp` + `CoreTarjetasFake`): consulta por JWT los movimientos del mes; datos demo por `(sub, anio, mes)` del mes actual. Depende de T020
- [X] T022 [US2] Implementar el handler en `src/mcp_tarjetas/handlers/consultar_movimientos.py` (espejo del de cuenta, `contracts/mcp.movimientos.md`): JWT → resolver/validar periodo → core con JWT → `ResumenMovimientoTarjeta[]` EN CLARO → auditar (`operacion="consultar_movimientos_tarjeta"`, `num_items`, `periodo`) → devolver; estados `ok|sin_movimientos|no_autenticado|error_origen|periodo_invalido`. Depende de T002, T020, T021
- [X] T023 [US2] Registrar `consultar_movimientos_tarjeta_tool(jwt_usuario, anio=None, mes=None, tipo=None)` en `src/mcp_tarjetas/server.py` (inyecta `ahora`). Depende de T022
- [X] T024 [US2] Añadir el método `consultar_movimientos_tarjeta(...)` a `src/agent/clients/mcp_tarjetas_http.py` (misma conexión/gateway; resuelve `consultar_movimientos_tarjeta_tool`)
- [X] T025 [US2] Implementar la tool `consultar_movimientos_tarjeta` del agente en `src/agent/tools/consultar_movimientos_tarjeta.py` (espejo de la de cuenta; `anio`/`mes`/`tipo`; INV-AMV5). Depende de T024
- [X] T026 [US2] Registrar la 4.ª tool en `src/agent/app.py`: `construir_agente` arma `[consultar_cuentas, consultar_tarjetas, consultar_movimientos_cuenta, consultar_movimientos_tarjeta]` (la de tarjeta se construye con `cliente_tarjetas`). Depende de T025
- [X] T027 [US2] Ampliar el system prompt en `src/agent/prompts/system_prompt.py` para la capacidad de **movimientos de tarjeta** (tool `consultar_movimientos_tarjeta`), análogo a cuenta; sacar "movimientos de tarjeta" de fuera de alcance. Depende de T016

**Checkpoint**: US1 y US2 funcionan de forma independiente; el agente consulta movimientos de cuenta
y de tarjeta del mes actual.

---

## Phase 5: User Story 3 - Consultar movimientos de meses previos (Priority: P3)

**Goal**: El cliente puede pedir un mes calendario previo (ambos productos); por defecto se consulta
el mes actual; un periodo futuro o inválido se comunica con cortesía (`periodo_invalido`).

**Independent Test**: Pedir explícitamente un mes anterior con movimientos conocidos y verificar que
se devuelven los de ese periodo (no el actual); pedir un periodo futuro/ inválido y verificar el
mensaje cortés sin inventar datos (E4 de quickstart.md). La resolución/validación de periodo ya se
construyó en US1/US2; esta historia añade datos de meses previos, la guía de lenguaje natural y las
pruebas dedicadas.

### Tests for User Story 3 ⚠️

> **NOTA: Escribir estos tests PRIMERO y verificar que FALLEN antes de implementar.**

- [X] T028 [P] [US3] Integration tests de periodo en `tests/integration/test_movimientos_periodos.py` (cuenta y tarjeta, `ahora=AHORA`): sin periodo ⇒ mes actual; mes previo concreto `(2026,10)` ⇒ devuelve ese periodo y el campo `periodo` lo refleja; periodo futuro `(2027,1)` o `mes=13` ⇒ `periodo_invalido` sin tocar el core (E4)

### Implementation for User Story 3

- [X] T029 [P] [US3] Ampliar los datos demo de meses previos en `src/mcp_cuentas/clients/core_cuentas.py` y `src/mcp_tarjetas/clients/core_tarjetas.py`: añadir movimientos del mes previo `(2026,10)` para `cli-001` (cuenta y tarjeta), para que la consulta de meses previos devuelva datos conocidos. Depende de T010, T021
- [X] T030 [US3] Ampliar el system prompt en `src/agent/prompts/system_prompt.py` con la guía de **periodo**: por defecto el mes actual; traducir "este mes"/"octubre"/"el mes pasado" a `anio`/`mes` numéricos (la tool no parsea fechas); no consultar meses futuros; confirmar al cliente el periodo consultado (FR-004, FR-005, FR-006). Depende de T016, T027

**Checkpoint**: Las tres historias funcionan de forma independiente; el agente consulta el mes actual
y meses previos de cuentas y tarjetas, y maneja periodos inválidos con cortesía.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Cierre, seguridad y validación transversal.

- [X] T031 [P] Confirmar en [`WARNING.MD`](../../docs/WARNING.MD) que **SEC-004** queda `Aceptada (temporal)` y enlazada al test de detección `tests/integration/test_sec004_datos_en_claro.py` (ficha ya creada en `/speckit-plan`)
- [X] T032 Ejecutar la puerta de seguridad de `quickstart.md`: pertenencia por JWT y sin identificadores de producto (INV-AMV2/INV-AMV5/INV-MMV2), sin consulta sin contexto (INV-AMV3), lógica de periodo (INV-AMV6/INV-MMV3/INV-MMV4), auditoría sin PII con `periodo` (INV-MMV5, FR-014), campos y signo del importe (INV-MMV6), solo lectura (INV-AMV7/INV-MMV7), y revisión del threat model de `research.md` (TM1/TM5/TM7/TM9 como riesgo residual por SEC-004; E10 glosa como dato no confiable)
- [X] T033 Ejecutar `pytest -q` (suite completa: 001 + 002 + 003 + 004) y la validación de `quickstart.md` (E1–E11); E2 debe reproducir SEC-004 (xfail objetivo); E10 (glosa como instrucción) y E11 (tono ≥90%) requieren Claude en vivo (`ANTHROPIC_API_KEY`)
- [X] T034 [P] Actualizar `CLAUDE.md` con las líneas `[004]` del paso de mantenimiento del plan (operación nueva en MCP existente sin cambiar gateway/compose; cliente HTTP por-MCP; patrón de periodo con reloj inyectado; `auditoria` + `sin_movimientos`/`periodo_invalido`/`periodo`; glosa como PII y vector TM9) y verificar su coherencia con la implementación final

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias — empieza de inmediato.
- **Foundational (Phase 2)**: depende de Setup — BLOQUEA a US1/US2/US3; es aditiva y mantiene verde a 001/002/003.
- **User Story 1 (Phase 3)**: depende de Foundational. Es el MVP.
- **User Story 2 (Phase 4)**: depende de Foundational; replica el patrón de US1. Independientemente testeable. Comparte `app.py`/`system_prompt.py` con US1 (T026/T027 tras T015/T016).
- **User Story 3 (Phase 5)**: depende de que exista la resolución de periodo de US1/US2 (T011/T022) y los datos demo (T010/T021). Independientemente testeable.
- **Polish (Phase 6)**: depende de las historias incluidas.

### Within User Story 1

- Tests (T004–T008) escritos y en FALLO antes de implementar.
- Rama MCP: modelos (T009) → cliente core (T010) → handler (T011) → servidor (T012).
- Rama agente: cliente gateway (T013) → tool (T014) → app (T015); system prompt (T016) en paralelo a la rama MCP.

### Within User Story 2

- Tests (T017–T019) antes de implementar.
- Modelos (T020) → core (T021) → handler (T022) → servidor (T023); cliente (T024) → tool (T025) → app (T026); system prompt (T027 tras T016).

### Within User Story 3

- Test de periodo (T028) antes de implementar; datos demo de mes previo (T029) y guía de periodo del prompt (T030, tras T016/T027).

### Parallel Opportunities

- US1 tests: T004, T005, T006, T007, T008 en paralelo (archivos distintos).
- US1 impl: T009 y T016 en paralelo; luego la cadena MCP (T010→T011→T012) y la del agente (T013→T014→T015) pueden avanzar en paralelo entre sí.
- US2 tests: T017, T018, T019 en paralelo; T020 [P] con ellos.
- US3: T028 (test) y, tras él, T029 [P] con T030.
- Polish: T031 y T034 en paralelo.

---

## Parallel Example: User Story 1

```bash
# Escribir todos los tests de US1 juntos (deben fallar primero):
Task: "Fixtures de movimientos de cuenta + AHORA en tests/conftest.py"
Task: "Contract test tool del agente en tests/contract/test_agent_tool_consultar_movimientos.py"
Task: "Contract test MCP en tests/contract/test_mcp_movimientos.py"
Task: "Integration E1/E5/E6/E7/E8/E9 en tests/integration/test_consulta_movimientos.py"
Task: "Reproducción SEC-004 (E2) en tests/integration/test_sec004_datos_en_claro.py"

# Arrancar en paralelo lo independiente de la implementación de US1:
Task: "Modelos de movimiento de cuenta en src/mcp_cuentas/models.py"
Task: "System prompt (movimientos de cuenta) en src/agent/prompts/system_prompt.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Completar Phase 1: Setup (verificación de topología).
2. Completar Phase 2: Foundational (CRÍTICO — amplía auditoría sin romper 001/002/003).
3. Completar Phase 3: User Story 1.
4. **PARAR y VALIDAR**: probar US1 de forma independiente (movimientos de cuenta del mes actual).
5. Demo si procede (datos en claro, solo entorno de prueba).

### Incremental Delivery

1. Setup + Foundational → base lista.
2. US1 → movimientos de cuenta (mes actual) → demo (MVP).
3. US2 → movimientos de tarjeta (mes actual) → demo.
4. US3 → meses previos + periodo inválido (ambos productos) → demo.
5. Cada historia añade valor sin romper la anterior.

---

## Notes

- [P] = archivos distintos, sin dependencias pendientes.
- `data-model.md` es la fuente canónica de restricciones de campos; cada campo restringido se cita en
  su tarea implementadora (T002, T009, T011, T020).
- El **reloj se inyecta** (`ahora`) para deterministar "mes actual"; el LLM traduce lenguaje natural a
  `anio`/`mes`, la tool no parsea fechas.
- Verificar que los tests fallan antes de implementar (TDD). Comitear tras cada tarea o grupo lógico.
- **SEC-004**: datos de movimientos en claro hacia el LLM (referencia de producto + glosa);
  invariantes de no-PII suspendidas/diferidas; glosa como vector de inyección (TM9); uso solo en
  entorno de prueba hasta integrar tokenización + saneo de glosa.
- El cierre de la feature (merge, `spec.md` Status → `Publicado`, fila en `specs/README.md`) se hace
  al "cerrar la feature", no en estas tareas.
