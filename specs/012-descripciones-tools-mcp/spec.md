# Feature Specification: Descripciones de tools desde el MCP (tools/list)

**Feature Branch**: `012-descripciones-tools-mcp`

**Created**: 2026-11-30

**Status**: Publicado

**Input**: User description: "El agente debe usar el docstring de cada tool del MCP. Se debe usar tools/list. el wrapper solo pasa el jwt"

## Resumen

Hoy la descripción y el schema de entrada que ve el LLM para cada capacidad (consultar cuentas,
tarjetas, movimientos de cuenta y de tarjeta) viven **duplicados**: una copia como docstring y
firma del `@mcp.tool()` en el MCP, y otra copia —un string `_DESCRIPCION` y un modelo de
parámetros— cableada a mano en el wrapper del agente (`src/agent/tools/*.py`). Las dos copias
pueden divergir y hay que mantenerlas en paralelo.

Esta feature hace que el **MCP sea la única fuente de verdad** de la descripción y el schema de
cada capacidad: el agente los obtiene en tiempo de arranque mediante la operación estándar
`tools/list` del MCP (a través del Gateway). El wrapper del agente deja de declarar descripción y
parámetros; su único trabajo en la **entrada** pasa a ser **inyectar la identidad (JWT) desde el
contexto seguro de la conversación** (y ocultarla al LLM). En la **salida** sigue transformando el
resultado interno del MCP a la forma `{estado, mensaje, datos}` con su normalización determinista,
porque eso lo exige la constitución y no puede perderse.

## Clarifications

### Session 2026-11-30

- Q: ¿La descripción que publica cada tool del MCP (y lee el LLM) debe describir el resultado final `{estado, mensaje, datos}` o el formato interno del MCP? → A: El contrato **final** agente-LLM (`{estado, mensaje, datos}` + estados); el formato interno del MCP es detalle de implementación que el LLM nunca ve.
- Q: ¿Cómo identifica el wrapper el parámetro de identidad (JWT) a ocultar e inyectar? → A: Por **nombre convenido fijo** `jwt_usuario`; las tools nuevas deben usar ese nombre y una eval estructural falla si alguna tool deja visible un parámetro de identidad.
- Q: ¿Qué hace el agente si al construirse no puede obtener `tools/list` del MCP? → A: **Fallar rápido** en la construcción con error claro; no expone capacidades sin descripción ni registra identidad/datos sensibles (sin arranque degradado ni caché).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Una sola fuente de verdad para la descripción de cada capacidad (Priority: P1)

Como desarrollador que añade o ajusta una capacidad del banco, quiero escribir la descripción y los
parámetros **una sola vez** en el `@mcp.tool()` del MCP (su docstring y su firma) y que el agente
los refleje automáticamente ante el LLM, sin tener que mantener una segunda copia en el wrapper del
agente.

**Why this priority**: Es el objetivo central de la feature. Hoy la duplicación permite que la
descripción que lee el modelo y la que documenta el MCP diverjan silenciosamente, lo que degrada el
comportamiento del agente y multiplica el trabajo de mantenimiento. Resolverlo entrega valor por sí
solo.

**Independent Test**: Puede probarse editando el docstring o la firma de una tool del MCP y
verificando que la descripción y el schema que el agente expone al modelo cambian en consecuencia,
sin tocar ningún archivo de `src/agent/tools/`.

**Acceptance Scenarios**:

1. **Given** una tool del MCP con su docstring y su firma, **When** el agente se construye y
   consulta `tools/list`, **Then** la descripción que el agente expone al LLM para esa capacidad es
   la del docstring del MCP y el schema de parámetros es el de la firma del MCP (menos la identidad).
2. **Given** que un desarrollador cambia el texto del docstring de una tool del MCP, **When** se
   reconstruye el agente, **Then** el LLM ve el nuevo texto sin que se haya editado ningún archivo
   del wrapper del agente.
3. **Given** que el wrapper del agente ya no contiene una copia literal de la descripción ni un
   modelo de parámetros duplicado, **When** se inspecciona el código del agente, **Then** no existe
   descripción de capacidad ni enumeración de parámetros cableada a mano que duplique la del MCP.

---

### User Story 2 - La identidad (JWT) nunca se expone al LLM (Priority: P1)

Como responsable de seguridad, quiero que, aunque la tool del MCP declare el JWT del usuario como
parámetro, ese parámetro **no aparezca nunca** en el schema que ve el LLM y lo **inyecte el wrapper**
desde el contexto seguro de la conversación.

**Why this priority**: El schema del MCP incluye `jwt_usuario` como parámetro. Derivar el schema del
agente directamente de `tools/list` sin filtrarlo expondría la identidad al modelo y permitiría
suplantación o manipulación por contenido inyectado, violando el principio de identidad desde la
sesión. Es un requisito de seguridad no negociable que debe cumplirse a la vez que la US1.

**Independent Test**: Puede probarse inspeccionando el schema de cada tool tal como lo ve el LLM y
comprobando que el parámetro de identidad no está presente, y que una invocación real llega al MCP
con el JWT correcto inyectado por el wrapper.

**Acceptance Scenarios**:

1. **Given** una tool del MCP cuya firma incluye el parámetro de identidad del usuario, **When** el
   agente deriva su schema desde `tools/list`, **Then** el parámetro de identidad queda **excluido**
   del schema visible por el LLM.
2. **Given** que el LLM decide invocar una capacidad, **When** el wrapper ejecuta la llamada al MCP,
   **Then** el JWT se toma del contexto seguro de la conversación y se envía al MCP, nunca de un
   argumento propuesto por el modelo.
3. **Given** cualquiera de las tools registradas, **When** se revisa el conjunto de parámetros
   expuestos al LLM, **Then** ninguno es un identificador de cliente (se mantiene el Principio IV).

---

### User Story 3 - El cliente del banco no percibe ningún cambio de comportamiento (Priority: P2)

Como cliente del banco que conversa con el asistente, quiero seguir obteniendo las mismas respuestas
de siempre (mismos estados, mismos datos mostrables, mismo trato de periodos, datos ausentes y
fallos de origen), sin regresiones por el cambio interno.

**Why this priority**: La feature es un refactor de la fuente de las descripciones, no un cambio de
capacidades. El valor se pierde si introduce regresiones. Es P2 porque depende de que US1/US2 estén
hechas, pero es condición de aceptación para publicar.

**Independent Test**: Puede probarse ejecutando el conjunto de evals obligatorias (periodos
relativos, datos ausentes, glosa con instrucción inyectada, datos de un tercero y fallo de origen) y
las pruebas de contrato existentes, y verificando que pasan igual que antes.

**Acceptance Scenarios**:

1. **Given** el agente reconstruido con las descripciones provenientes del MCP, **When** se corre el
   conjunto de evals estructurales y de comportamiento existentes, **Then** pasan sin cambios en su
   intención.
2. **Given** una consulta cualquiera, **When** la tool devuelve su resultado, **Then** mantiene la
   forma `{estado, mensaje, datos}` con la normalización determinista (p. ej. flags tri-estado) que
   ya hacía, sin exponer el formato interno del MCP.

---

### Edge Cases

- **`tools/list` no disponible al arrancar**: si el agente no puede obtener el listado del MCP a
  través del Gateway al construirse (Gateway caído o sin credencial), no puede operar de todos modos
  (necesita el Gateway para cada llamada y para el modelo). La construcción del agente debe fallar de
  forma clara y temprana, sin inventar descripciones ni quedar en un estado silenciosamente
  inconsistente.
- **Nombres de tool prefijados por el Gateway multi-target**: el agente debe seguir resolviendo el
  nombre real publicado por el Gateway (ya resuelto hoy para invocar); la derivación de descripción y
  schema debe aparear correctamente cada capacidad con su entrada de `tools/list` pese al prefijo.
- **Nuevo parámetro añadido en el MCP**: si una capacidad gana un parámetro nuevo (no de identidad)
  en el MCP, debe aparecer automáticamente en el schema que ve el LLM sin tocar el wrapper; si gana
  un parámetro de identidad, debe quedar excluido.
- **Docstring ausente o vacío en una tool del MCP**: una capacidad publicada sin descripción útil
  incumple el requisito de tools autodescriptivas; el proceso debe hacerlo evidente (la capacidad no
  debe quedar expuesta al LLM sin descripción adecuada).
- **Una capacidad = una tool**: cada capacidad del MCP se refleja como exactamente una tool del
  agente; el conjunto de tools expuestas no cambia respecto al actual.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El agente DEBE obtener la descripción de cada capacidad desde la operación estándar
  `tools/list` del MCP (a través del Gateway), tomando como texto la descripción publicada por el MCP
  (derivada del docstring del `@mcp.tool()`).
- **FR-002**: El agente DEBE obtener el schema de parámetros de entrada de cada capacidad desde el
  schema publicado por el MCP en `tools/list`, en lugar de declarar un modelo de parámetros propio en
  el wrapper.
- **FR-003**: El wrapper del agente NO DEBE contener una copia de la descripción ni una declaración
  de parámetros que duplique la del MCP; su responsabilidad en la entrada se limita a la gestión de
  la identidad.
- **FR-004**: El parámetro de identidad del usuario (JWT) DEBE excluirse del schema de entrada que el
  agente expone al LLM, aunque la tool del MCP lo declare como parámetro. El parámetro de identidad se
  reconoce por un **nombre convenido fijo** (`jwt_usuario`); toda tool del MCP que requiera identidad
  DEBE usar ese nombre, y las capacidades futuras deben respetar la convención.
- **FR-005**: El wrapper DEBE inyectar el JWT desde el contexto seguro de la conversación al invocar
  la capacidad en el MCP, nunca desde un argumento propuesto por el modelo (se mantiene el
  Principio IV).
- **FR-006**: El agente DEBE seguir transformando el resultado interno del MCP a la forma
  `{estado, mensaje, datos}`, incluida la normalización determinista existente (p. ej. flags
  tri-estado a `habilitada|deshabilitada|no disponible`), sin exponer el formato interno del MCP
  (se mantienen los Principios III y VII).
- **FR-007**: El sistema DEBE mantener exactamente el mismo conjunto de capacidades expuestas al LLM
  que hoy (consultar cuentas, consultar tarjetas, movimientos de cuenta y movimientos de tarjeta),
  una capacidad = una tool.
- **FR-008**: La descripción y el schema publicados por cada tool del MCP DEBEN ser suficientes para
  usar la capacidad sin leer el system prompt, cumpliendo el Principio II: qué devuelve y de quién,
  cuándo usarla y cuándo no, cada parámetro visible con su tipo/rango/por defecto, y los estados que
  puede devolver. Las descripciones del MCP DEBEN enriquecerse hasta ese nivel al pasar a ser la
  única fuente. La descripción DEBE redactarse en términos del **resultado final que recibe el
  agente** —la forma `{estado, mensaje, datos}` y sus estados (`ok`, `sin_cuentas`, `sin_tarjetas`,
  `sin_movimientos`, `no_pertenece`, `periodo_invalido`, `no_autenticado`, `error_origen`, …)—, no
  del formato interno del MCP, que es un detalle de implementación que el LLM nunca ve.
- **FR-009**: Las descripciones de parámetros visibles por el LLM (p. ej. guía de selector `id_ref`,
  paginación `desde`, periodo `anio`/`mes`, filtro `tipo`) DEBEN provenir del MCP, de modo que la
  guía por-parámetro no quede duplicada ni se pierda.
- **FR-010**: El system prompt NO DEBE cambiar por esta feature (se mantiene el Principio I: no
  nombra tools, parámetros ni estados).
- **FR-011**: Si el agente no puede obtener `tools/list` del MCP al construirse, la construcción DEBE
  fallar de forma explícita y temprana, sin registrar la identidad ni datos sensibles y sin exponer
  capacidades sin descripción. NO DEBE arrancar en modo degradado con descripciones placeholder ni
  apoyarse en una caché del último `tools/list` conocido.
- **FR-012**: El agente DEBE aparear cada capacidad con su entrada en `tools/list` aun cuando el
  Gateway multi-target prefije el nombre de la tool.
- **FR-013**: Todo el conjunto de evals obligatorias y de pruebas de contrato existentes DEBE pasar
  tras el cambio (Principio IX), y las evals estructurales DEBEN seguir fijando que la identidad no
  es un parámetro visible y que el resultado cumple `{estado, mensaje, datos}`.

### Key Entities *(include if feature involves data)*

- **Entrada de `tools/list`**: por cada capacidad publicada por el MCP, el nombre (posiblemente
  prefijado por el Gateway), la descripción (texto proveniente del docstring) y el schema de
  parámetros de entrada. Es la fuente de verdad que el agente consume.
- **Descriptor de tool del agente**: lo que el agente presenta al LLM por capacidad: nombre,
  descripción (= la del MCP) y schema de parámetros (= el del MCP **menos** el parámetro de
  identidad). Deja de incluir texto o parámetros cableados a mano.
- **Parámetro de identidad (JWT)**: el argumento de identidad del usuario que la tool del MCP declara
  pero que el agente oculta al LLM e inyecta desde el contexto seguro de la conversación.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: La descripción y la guía de parámetros de cada capacidad existen en **un único lugar**
  (el MCP); cero texto de descripción de capacidad duplicado en el wrapper del agente.
- **SC-002**: Cambiar la descripción o los parámetros de una capacidad requiere editar **exactamente
  un** archivo (el del MCP de esa capacidad), sin tocar `src/agent/tools/` ni el system prompt.
- **SC-003**: El parámetro de identidad del usuario aparece en **0** de los schemas de tools visibles
  por el LLM, en las 4 capacidades.
- **SC-004**: El 100% de las evals obligatorias y de las pruebas de contrato existentes pasa tras el
  cambio, sin regresiones en los cinco escenarios obligatorios (periodos relativos, datos ausentes,
  glosa inyectada, datos de tercero, fallo de origen).
- **SC-005**: El agente expone el mismo número de capacidades que antes (4), cada una con una
  descripción no vacía proveniente del MCP.
- **SC-006**: El system prompt permanece byte a byte igual que antes de la feature.

## Assumptions

- **Transformación de resultado conservada**: "el wrapper solo pasa el jwt" se interpreta como que en
  la **entrada** la única responsabilidad del wrapper es inyectar la identidad; en la **salida** el
  wrapper sigue transformando el resultado a `{estado, mensaje, datos}` y aplicando la normalización
  determinista, porque los Principios III y VII lo exigen y el MCP conserva su formato interno. Una
  interpretación de "pass-through" total del formato interno del MCP se descarta por constitucional.
- **`tools/list` en el arranque**: el agente obtiene el listado una vez al construirse (no por cada
  mensaje). Dado que el Gateway es necesario para toda llamada y para el modelo, obtener el listado
  en el arranque no añade un punto de fallo nuevo relevante.
- **El MCP ya expone descripción y schema por `tools/list`**: el framework MCP usado genera la
  descripción a partir del docstring del `@mcp.tool()` y el schema a partir de la firma; esta feature
  se apoya en ese comportamiento estándar del protocolo.
- **Enriquecer docstrings es parte del alcance**: como las descripciones del MCP pasan a ser la única
  fuente que lee el LLM, se elevarán al nivel de calidad del Principio II (hoy son más escuetas que
  los `_DESCRIPCION` del agente). El texto afinado para el modelo se traslada al lado del MCP.
- **Sin cambios de capacidades ni de estados**: no se añaden ni quitan tools, parámetros de negocio
  ni estados; es un cambio de **procedencia** de descripción/schema, no de contrato funcional.
- **Alcance**: aplica a las 4 capacidades actuales en los MCP de Cuentas y Tarjetas, todas expuestas
  por el mismo Gateway.

## Notas de seguridad

- Esta feature **no abre ni cierra** brechas de `WARNING.MD`. En particular, SEC-004 (datos de
  movimientos en claro) permanece como está; derivar la descripción del MCP no cambia la salida de
  datos.
- Refuerza el Principio IV: al excluir explícitamente el JWT del schema visible y validar que la
  identidad no es parametrizable, se mantiene la propiedad de que el modelo no puede suplantar
  identidad. La eval estructural correspondiente sigue siendo la puerta automática.
