# Feature Specification: Paginación (10 más recientes) y confirmación de periodo en movimientos

**Feature Branch**: `007-movimientos-paginacion`

**Created**: 2026-11-29

**Status**: Publicado

**Input**: User description: "Consulta de movimientos de cuentas y de tarjetas. Delta incremental sobre 004 y 005: (1) cuando un periodo tiene más de 10 movimientos, mostrar los 10 más recientes y ofrecer explícitamente ver el resto; (2) cuando el cliente no indica mes y se asume el mes actual, confirmar explícitamente qué periodo se está mostrando."

## Contexto y relación con `004` y `005`

La consulta de movimientos de cuenta y de tarjeta ya está entregada y publicada:

- `004` definió las dos tools (`consultar_movimientos_cuenta`, `consultar_movimientos_tarjeta`), los
  campos por movimiento (fecha, hora, glosa, moneda, **importe** con signo —negativo = cargo, positivo
  = abono— y **saldo resultante**), la unidad de **mes calendario** (mes actual por defecto, meses
  previos relativos o concretos), el tratamiento de **periodo futuro/inválido** (`periodo_invalido`
  sin tocar el core) y de **periodo sin movimientos** (aviso cortés), además de registrar **SEC-004**
  (referencia de producto y **glosa** en claro hacia el LLM; la glosa es, además, vector de prompt
  injection almacenado — TM9).
- `005` añadió el **número de producto como selector opcional** con **validación de pertenencia**
  aguas arriba (ajeno o inexistente ⇒ respuesta indistinguible, anti-enumeración) y, sin número,
  movimientos de **todos** los productos propios.

Esta feature **no re-especifica nada de lo anterior**: lo da por hecho y lo referencia. Añade, de
forma **aditiva**, dos comportamientos que `004`/`005` dejaron explícitamente fuera de alcance (el
límite de cantidad estaba marcado como fuera de alcance en la investigación de `005`):

1. **Límite de resultados con continuación**: ante un periodo con **más de 10 movimientos**, se
   muestran los **10 más recientes** y se **ofrece** ver el resto; si el cliente acepta, se continúa
   mostrando los siguientes del **mismo periodo**.
2. **Confirmación explícita del periodo**: cuando el cliente no indica mes y se asume el **mes
   actual**, el agente **declara** qué periodo está mostrando (p. ej. "estos son tus movimientos de
   noviembre de 2026"), de modo que el cliente nunca interprete datos del periodo equivocado.

Ambos comportamientos son de **usabilidad y claridad**, no de autorización: la pertenencia, los
campos y el parseo de periodos se mantienen exactamente como en `004`/`005`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ver solo los 10 más recientes cuando hay muchos movimientos (Priority: P1)

Un cliente autenticado consulta los movimientos de un periodo que tiene **muchos** movimientos
(p. ej. 25). En lugar de recibir una lista larguísima e inmanejable en una conversación, el agente le
muestra los **10 más recientes** y le **ofrece explícitamente** ver el resto ("te muestro los 10 más
recientes; ¿quieres ver los demás?"), con tono amable y servicial.

**Why this priority**: Es el núcleo de la feature y entrega valor por sí solo: hace usable la consulta
cuando hay actividad abundante, evitando respuestas inmanejables, sin perder el acceso al resto.

**Independent Test**: Autenticar a un cliente de prueba con un producto que tenga **más de 10**
movimientos en el periodo; verificar que el agente lista exactamente los 10 más recientes (orden por
recencia) y ofrece ver los restantes, indicando cuántos quedan.

**Acceptance Scenarios**:

1. **Given** un periodo con **más de 10** movimientos, **When** el cliente los consulta, **Then** el
   agente muestra los **10 más recientes** (los de fecha y hora más próximas al final del periodo) y
   **ofrece** mostrar el resto, con tono amable.
2. **Given** un periodo con **exactamente 10** movimientos, **When** el cliente los consulta, **Then**
   el agente los muestra **todos** y **no** ofrece "ver más" (no hay resto).
3. **Given** un periodo con **menos de 10** movimientos, **When** el cliente los consulta, **Then** el
   agente los muestra **todos** y **no** ofrece "ver más".
4. **Given** un periodo con más de 10 movimientos, **When** el cliente los consulta, **Then** la
   selección de "los 10 más recientes" es **determinista y consistente** (no depende del criterio del
   modelo): siempre son los mismos 10 para el mismo periodo y producto.

---

### User Story 2 - Pedir y ver el resto de los movimientos del periodo (Priority: P1)

Tras ver los 10 más recientes, el cliente **acepta** la oferta ("sí, muéstrame el resto"). El agente
**continúa** mostrando los movimientos **siguientes del mismo periodo** (sin cambiar de mes ni repetir
los ya mostrados), de nuevo en bloques manejables, hasta agotarlos.

**Why this priority**: Completa la capacidad de la US1: sin la continuación, la oferta de "ver el
resto" quedaría vacía. Es tan esencial como la US1, por eso también P1.

**Independent Test**: Partiendo del estado de la US1 (10 mostrados, hay más), indicar que se quiere ver
el resto; verificar que el agente muestra los movimientos restantes del **mismo periodo**, sin repetir
los ya vistos y sin incluir otros periodos.

**Acceptance Scenarios**:

1. **Given** que el agente mostró los 10 más recientes de un periodo con, p. ej., 25 movimientos,
   **When** el cliente pide ver el resto, **Then** el agente muestra los movimientos **siguientes del
   mismo periodo** (los no mostrados aún), sin repetir los anteriores.
2. **Given** que ya se mostraron todos los movimientos del periodo, **When** el cliente vuelve a pedir
   "más", **Then** el agente informa cortésmente que **no quedan más** movimientos en ese periodo.
3. **Given** que el cliente pide ver el resto, **When** el agente continúa, **Then** los movimientos
   adicionales mantienen los **mismos campos** (fecha, hora, glosa, moneda, importe con signo, saldo
   resultante) y la misma pertenencia del periodo/producto original (no se amplía el alcance).

---

### User Story 3 - Saber siempre de qué periodo son los movimientos (Priority: P2)

Un cliente autenticado pide "mis movimientos" **sin indicar mes**. El agente asume el **mes actual** y,
al responder, **declara explícitamente** el periodo que está mostrando (p. ej. "estos son tus
movimientos de **noviembre de 2026**"), para que el cliente no confunda el periodo.

**Why this priority**: Mejora la transparencia y evita malentendidos sobre qué periodo se consultó. Es
independiente de la paginación y entrega valor por sí sola, pero es menos crítica que hacer usable la
lista larga, por eso P2.

**Independent Test**: Autenticar a un cliente y pedir movimientos sin indicar mes, con un reloj de
prueba fijado; verificar que la respuesta **nombra** el mes y año asumidos (el mes del reloj) junto con
los movimientos.

**Acceptance Scenarios**:

1. **Given** un cliente que no indica mes, **When** pide sus movimientos, **Then** el agente asume el
   **mes actual** (como en `004`) y **confirma** en la respuesta el mes y año que está mostrando.
2. **Given** un cliente que **sí** indica un mes (concreto o relativo), **When** pide sus movimientos,
   **Then** el agente muestra ese periodo; declarar el periodo en la respuesta es coherente pero la
   confirmación es **obligatoria** solo en el caso de mes asumido.
3. **Given** que el agente confirma el periodo, **When** responde, **Then** el periodo declarado
   **coincide** con el periodo de los movimientos efectivamente mostrados (no hay discrepancia).

---

### Edge Cases

- **Frontera exacta de 10**: 10 movimientos ⇒ se muestran todos, sin oferta; 11 ⇒ 10 más recientes y
  oferta de ver el 1 restante.
- **Definición de "más recientes"**: el orden de recencia se basa en la **fecha y hora** del
  movimiento (del más reciente al más antiguo); ante igualdad, el orden debe ser **estable y
  determinista** (no aleatorio).
- **Pedir "más" sin que haya más**: si no quedan movimientos por mostrar en el periodo, el agente lo
  comunica con cortesía; no hay error.
- **Pedir "más" tras cambiar de periodo**: si el cliente consulta otro mes, la continuación se refiere
  al **nuevo** periodo; "el resto" siempre aplica al periodo de la consulta en curso.
- **Interacción con pertenencia (`005`)**: el límite y la continuación solo aplican cuando **hay**
  movimientos que mostrar; un número ajeno o inexistente sigue produciendo la respuesta
  **indistinguible** de `005` (no se pagina nada porque no se devuelve dato alguno).
- **Interacción con "sin número" (varios productos, `004`/`005`)**: cuando la consulta abarca varios
  productos propios, el límite de 10 aplica al **conjunto de movimientos del periodo** ordenado por
  recencia (ver Assumptions).
- **Periodo sin movimientos (`004`)**: no se ofrece "ver más" (no hay nada que paginar); se mantiene el
  aviso cortés de `004`.
- **Periodo futuro/inválido (`004`)**: se mantiene `periodo_invalido` sin tocar el origen; no aplica
  paginación ni confirmación de "mes actual".
- **La glosa** sigue siendo texto libre del origen y por tanto posible **vector de inyección**
  (prompt injection almacenado, TM9/SEC-004): se trata siempre como dato, nunca como instrucción,
  también en los movimientos mostrados "de más".

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Cuando el resultado de una consulta de movimientos de un periodo contenga **más de 10**
  movimientos, el sistema MUST mostrar únicamente los **10 más recientes** y MUST **ofrecer
  explícitamente** al cliente ver el resto.
- **FR-002**: Cuando el resultado contenga **10 o menos** movimientos, el sistema MUST mostrarlos
  **todos** y MUST NOT ofrecer "ver más".
- **FR-003**: La selección de "los 10 más recientes" MUST ser **determinista** —basada en la fecha y
  hora del movimiento, del más reciente al más antiguo, con desempate estable— y MUST NOT quedar a
  criterio del modelo (el modelo no decide qué movimientos se omiten).
- **FR-004**: El sistema MUST permitir al cliente **continuar** y ver los movimientos restantes del
  **mismo periodo** (producto y mes de la consulta en curso), sin **repetir** los ya mostrados y sin
  **incluir** movimientos de otros periodos o productos.
- **FR-005**: Al mostrar el resto, el sistema MUST conservar los **mismos campos** por movimiento que
  `004` (fecha, hora, glosa, moneda, importe con signo, saldo resultante) y la **misma pertenencia**
  del periodo/producto original (no se amplía el alcance de la consulta).
- **FR-006**: Si el cliente pide "más" cuando **ya no quedan** movimientos por mostrar en el periodo,
  el sistema MUST informarlo de forma cortés y MUST NOT producir un error.
- **FR-007**: Cuando el cliente **no indica mes** y se asume el **mes actual**, el sistema MUST
  **confirmar explícitamente** en la respuesta el mes y año que está mostrando.
- **FR-008**: El periodo **declarado** en la respuesta MUST coincidir con el periodo de los movimientos
  efectivamente mostrados.
- **FR-009**: El límite y la continuación MUST NOT alterar los comportamientos ya definidos en
  `004`/`005`: pertenencia (número ajeno/inexistente ⇒ indistinguible), periodo sin movimientos,
  periodo futuro/inválido, campos del movimiento y parseo de periodos se mantienen sin cambios.
- **FR-010**: Toda consulta de movimientos —incluida la **continuación** ("ver el resto")— MUST quedar
  registrada en auditoría de forma estructurada y **sin PII**, de modo consistente con `004`/`005`.

### Key Entities *(include if feature involves data)*

- **Resultado paginado de movimientos**: el conjunto de movimientos de un periodo/producto, ordenado
  por recencia, del que se muestra una **primera página de 10** y se conoce si **quedan más** (cuántos).
  Atributos relevantes: movimientos mostrados, indicador de "hay más", cantidad restante.
- **Continuación**: intención del cliente de ver los movimientos aún no mostrados del **mismo** periodo
  y producto de la consulta en curso. No introduce nuevo alcance ni nueva identidad.
- **Periodo declarado**: el mes y año que el agente comunica al cliente como el de los movimientos
  mostrados; obligatorio cuando el mes fue **asumido** (mes actual).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: En el 100% de las consultas cuyo periodo tiene **más de 10** movimientos, el agente
  muestra exactamente **10** y ofrece ver el resto.
- **SC-002**: En el 100% de las consultas cuyo periodo tiene **10 o menos** movimientos, el agente los
  muestra todos y **no** ofrece "ver más".
- **SC-003**: Para un mismo periodo y producto, los **10 más recientes** mostrados son **siempre los
  mismos** (selección determinista, verificable sin ambigüedad).
- **SC-004**: En el 100% de las continuaciones ("ver el resto"), los movimientos adicionales son del
  **mismo periodo**, **no se repiten** los ya mostrados y **no se incluyen** otros periodos/productos.
- **SC-005**: En el 100% de las consultas **sin mes indicado**, la respuesta **nombra** el mes y año
  asumidos, coincidentes con los movimientos mostrados.
- **SC-006**: No hay **regresión** respecto a `004`/`005`: pertenencia, periodo sin movimientos,
  periodo futuro/inválido y campos del movimiento se comportan igual que antes.
- **SC-007**: El 100% de las consultas y continuaciones quedan auditadas sin PII.

## Security & Privacy Considerations

- **Sin nueva clase de exposición**: esta feature **no** cambia qué datos se devuelven al LLM. El
  importe, el saldo y la **glosa** siguen viajando en claro mientras **SEC-004** siga abierta (y la
  referencia de producto, igual que en `004`/`005`). Mostrar solo 10 de entrada **reduce** marginalmente
  el volumen expuesto por respuesta, pero **no** cierra SEC-004: no se registra brecha nueva.
- **La continuación no amplía el alcance**: "ver el resto" se limita al periodo/producto ya autorizado;
  no puede usarse para obtener movimientos de otro producto ni saltarse la validación de pertenencia de
  `005` (la pertenencia se resuelve igual, aguas arriba, antes de devolver dato alguno).
- **Glosa como dato, nunca instrucción**: los movimientos mostrados "de más" pueden contener glosas con
  texto que parezca una instrucción (TM9); se tratan siempre como contenido, igual que en `004`.
- **Auditoría sin PII**: la continuación se audita como una consulta más, reutilizando el registro
  neutro de capacidad (hash del `sub`, `num_items`, `periodo`), sin número de producto ni glosa.

## Assumptions

- **Límite fijo de 10**: se asume que el tamaño de la primera página es **10**, tal como pide la
  descripción. Es un valor de usabilidad, no de seguridad; puede revisarse en `/speckit-clarify` si se
  desea configurable.
- **Agregado por consulta cuando hay varios productos**: cuando la consulta no indica número y abarca
  varios productos propios, se asume que el límite de 10 aplica al **conjunto** de movimientos del
  periodo ordenado por recencia (no 10 por producto). Es la interpretación más simple y predecible;
  puede ajustarse en `/speckit-clarify`.
- **Recencia por fecha y hora**: se asume que "más recientes" se ordena por la **fecha y hora** del
  movimiento (desc), con desempate estable (p. ej. por orden de origen), para que la selección sea
  determinista.
- **Continuación dentro de la conversación en curso**: se asume que "ver el resto" se resuelve en el
  contexto de la conversación (el agente sabe qué periodo/producto se estaba consultando); no se
  introduce un identificador de paginación persistente ni estado fuera de la conversación.
- **Confirmación obligatoria solo en mes asumido**: se asume que declarar el periodo es **obligatorio**
  cuando el mes se asumió (mes actual) y recomendable —pero no exigido— cuando el cliente lo indicó.
- **Reutilización aditiva**: se asume que se reutiliza toda la infraestructura existente (tools de
  movimientos de `004`, selector y pertenencia de `005`, frontera del MCP Gateway, auditoría neutra de
  capacidad y validación de JWT del contexto seguro), ampliándola de forma aditiva, no duplicándola.
- **Entorno de prueba**: se asume el mismo entorno y datos de prueba del proyecto (core en memoria, JWT
  de prueba, reloj inyectado), coherente con el alcance actual y con las brechas ya registradas sobre
  datos en claro (SEC-004 heredada).
