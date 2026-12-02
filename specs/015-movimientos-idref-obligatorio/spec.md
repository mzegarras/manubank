# Feature Specification: `id_ref` obligatorio en las consultas de movimientos

**Feature Branch**: `015-movimientos-idref-obligatorio`

**Created**: 2026-12-02

**Status**: Publicado

**Input**: User description: "el id_ref es obligatorio en todas las consultas de movimientos de tarjetas y cuentas."

## Contexto del proyecto *(no normativo, orienta el alcance)*

La feature `009-movimientos-idref` introdujo el selector **opcional** `id_ref` en las tools de
movimientos (de cuenta y de tarjeta): si el agente lo indica, el MCP lo resuelve contra el servicio
de tokenización, valida pertenencia y acota la consulta a ese producto; si **no** lo indica, se
devuelven los movimientos de **todos** los productos del cliente en el periodo (herencia de
`005`/`007`).

Ese camino "sin selector = todos los productos" tiene dos inconvenientes observados en producción:

1. **Superficie de datos innecesaria hacia el LLM**: una sola llamada puede volcar al contexto del
   agente los movimientos de todos los productos del cliente, cuando casi siempre se necesita uno.
   Agrava SEC-004 (la salida de movimientos sigue en claro): cuantos más movimientos, más glosa y más
   referencias en claro expuestas por respuesta.
2. **Flujo poco trazable**: el agente puede responder preguntas sobre movimientos sin haber listado
   antes los productos, de modo que la traza no refleja un recorrido verificable
   (listar producto → consultar sus movimientos).

Este feature **cierra ese camino**: el `id_ref` pasa a ser **obligatorio** en ambas tools de
movimientos. Toda consulta de movimientos queda **acotada a un único producto** cuya referencia el
agente obtuvo en una consulta previa de cuentas/tarjetas. No existe ya forma de consultar movimientos
sin especificar el producto. Esto **endurece** la frontera de datos (menos PII por respuesta, blast
radius acotado a un producto) y hace el flujo listar→consultar **verificable** en la traza.

Nota de frontera (Principio X): la resolución del `id_ref` sigue ocurriendo **en el MCP** (en su
handler), no en la tool del lado del agente; la tool solo transporta el `id_ref` al MCP. Sin cambios
respecto a `009` en ese punto.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Para ver movimientos hay que señalar un producto concreto (Priority: P1)

El cliente pide "mis movimientos". El agente, que no tiene aún ninguna referencia de producto,
**primero** lista las cuentas (o tarjetas) del cliente —cada una con su número **enmascarado**
(`masked`) y su referencia opaca (`id_ref`)— y, apoyándose en lo que el cliente quiera ver, invoca la
tool de movimientos pasando **obligatoriamente** el `id_ref` de ese producto. El MCP resuelve el
`id_ref` (uso interno), valida pertenencia y devuelve los movimientos de ese producto. No hay manera
de pedir movimientos sin indicar un producto.

**Why this priority**: Es el núcleo del feature: toda consulta de movimientos queda acotada a un
producto con referencia previa. Reduce la PII por respuesta y hace el recorrido verificable.

**Independent Test**: Invocar la tool de movimientos **sin** `id_ref` y verificar que el esquema de la
herramienta lo rechaza como argumento requerido (el `id_ref` figura como obligatorio en la definición
que ve el agente); invocarla **con** un `id_ref` válido del cliente y verificar que devuelve solo los
movimientos de ese producto.

**Acceptance Scenarios**:

1. **Given** que el cliente pide los movimientos de una de sus cuentas, **When** el agente lista las
   cuentas y luego invoca movimientos con el `id_ref` de esa cuenta, **Then** el MCP resuelve el
   `id_ref`, valida pertenencia y devuelve los movimientos de esa cuenta.
2. **Given** el mismo flujo para tarjetas, **When** se indica el `id_ref` de una tarjeta, **Then** se
   devuelven los movimientos de esa tarjeta.
3. **Given** la definición de las tools de movimientos que ve el agente, **When** se inspecciona su
   esquema de parámetros, **Then** `id_ref` aparece como **requerido** (no opcional) en ambas.

---

### User Story 2 - "¿Tengo cargos duplicados?" se resuelve producto a producto (Priority: P1)

El cliente pregunta si tiene cargos duplicados en sus cuentas y tarjetas. Como ya no existe la
consulta agregada "todos los productos en una llamada", el agente **lista** sus cuentas y sus tarjetas
para obtener las referencias y luego consulta los movimientos **de cada producto** usando su `id_ref`.
Con esos resultados compara y responde. El recorrido (listar → consultar por producto) queda reflejado
en la traza.

**Why this priority**: Es el caso que motivó el cambio. Garantiza que una pregunta transversal se
resuelve con un recorrido explícito y acotado por producto, en vez de un volcado único de todos los
movimientos.

**Independent Test**: Simular la pregunta de duplicados con un cliente que tiene varias cuentas y
tarjetas; verificar que cada consulta de movimientos lleva un `id_ref` y que no hay ninguna consulta
de movimientos sin selector.

**Acceptance Scenarios**:

1. **Given** un cliente con 2 cuentas y 1 tarjeta, **When** pide revisar duplicados, **Then** el flujo
   obtiene referencias (listando productos) y realiza una consulta de movimientos **por cada** `id_ref`,
   sin ninguna consulta agregada.
2. **Given** que el agente no ha listado productos todavía, **When** intenta consultar movimientos,
   **Then** no dispone de ningún `id_ref` válido que pasar y debe listar productos primero.

---

### User Story 3 - Referencia ausente o que no resuelve: respuesta indistinguible (Priority: P2)

Si llega una consulta de movimientos **sin** `id_ref` (pese a ser requerido) o con un `id_ref` que no
resuelve —inexistente, de otra conversación/cliente, de otro tipo de producto, o **expirado**—, el MCP
responde de forma **indistinguible** entre esos casos, sin consultar el core y sin revelar la causa,
reutilizando el estado **`no_pertenece`** ya existente (sin estados nuevos). El agente puede ofrecer
volver a consultar los productos para obtener referencias frescas.

**Why this priority**: Defensa en profundidad y coherencia anti-enumeración con `005`/`009`. Evita
abrir una vía para distinguir referencias válidas de ajenas o ausentes.

**Independent Test**: Invocar el handler con `id_ref` vacío/ausente, con uno inventado y con uno de
otra conversación; verificar que las respuestas son **iguales** (mismo estado y mensaje) y que no se
consulta el core.

**Acceptance Scenarios**:

1. **Given** una consulta de movimientos con `id_ref` ausente o vacío, **When** llega al MCP, **Then**
   la respuesta es `no_pertenece` indistinguible, sin consultar el core.
2. **Given** un `id_ref` inexistente, de otra conversación o expirado, **When** se usa, **Then** la
   respuesta es la misma que en el caso ausente (indistinguible), sin detalles de la causa.

---

### Edge Cases

- **`id_ref` ausente/vacío**: ya no implica "todos los productos"; se trata como referencia que no
  resuelve ⇒ `no_pertenece` indistinguible, sin tocar el core.
- **`id_ref` de otro tipo de producto**: un `id_ref` de tarjeta usado en la tool de movimientos de
  cuenta (o viceversa) no resuelve para ese tipo ⇒ respuesta indistinguible (sin cambios respecto a
  `009`).
- **Servicio de tokenización no disponible**: falla de origen genérica, sin exponer detalles ni el
  `id_ref` (sin cambios respecto a `009`).
- **Referencia expirada entre turnos**: una referencia válida en el turno anterior puede haber
  expirado (viven 15 min); resultado indistinguible y el agente puede re-consultar para refrescar.
- **Periodo inválido/futuro**: se resuelve igual que hoy (periodo inválido), con independencia del
  `id_ref`; la validación de periodo es previa y no depende del selector.
- **Pregunta transversal (duplicados, resumen de gastos)**: se resuelve con varias consultas, una por
  producto; no hay atajo agregado.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Las tools de movimientos (de cuenta y de tarjeta) MUST exigir el `id_ref` como parámetro
  **obligatorio**. En la **definición que ve el agente** (esquema de la herramienta, Principio II/XII),
  `id_ref` MUST figurar como **requerido**, no opcional. Esto **supersede** la opcionalidad de `009`
  (FR-001) y el default "sin selector = todos los productos" de `007`/`009` (FR-009).
- **FR-002**: El camino "todos los productos en una sola consulta" (sin selector) MUST quedar
  **eliminado** de estas tools: no existe forma de consultar movimientos sin especificar un producto
  por su `id_ref`.
- **FR-003**: La **descripción** de cada tool de movimientos MUST reflejar que el `id_ref` es
  obligatorio y que su valor proviene de una consulta previa de cuentas/tarjetas; para preguntas
  transversales (p. ej. duplicados), MUST indicar que se consulte **cada producto** por su `id_ref`. El
  **system prompt** MUST permanecer sin cambios (Principio I): no nombra tools ni parámetros.
- **FR-004**: Una consulta de movimientos cuyo `id_ref` esté **ausente/vacío** o **no resuelva**
  (inexistente, de otra conversación/cliente, de otro tipo, o expirado) MUST producir una respuesta
  **indistinguible** entre todos esos casos, sin consultar el core y sin revelar la causa, mapeándose
  al estado **`no_pertenece`** existente (sin estados nuevos, Principio III).
- **FR-005**: El resto del comportamiento de `009` MUST mantenerse intacto cuando se indica un `id_ref`
  válido: resolución **en el MCP** contra el servicio de tokenización (Principio X), validación de
  **pertenencia aguas arriba** del número resuelto, y falla de tokenización ⇒ falla de origen genérica.
- **FR-006**: La auditoría MUST seguir **sin PII**: nunca registra el `id_ref`, el número resuelto ni
  la glosa; mantiene `operacion`, `num_items` y `periodo` (YYYY-MM). El intento con `id_ref`
  ausente/que no resuelve se audita como `no_pertenece` sin el `id_ref`.
- **FR-007**: La forma de resultado MUST seguir siendo `{estado, mensaje, datos}` (Principio III) y
  **no** se introducen estados nuevos. El mensaje de `no_pertenece` sigue invitando a volver a
  consultar los productos (cubre ausente y expirado sin afirmar que el producto no exista).
- **FR-008**: La paginación y la confirmación de periodo de `007` MUST mantenerse **por producto**: una
  consulta de movimientos de un producto devuelve a lo sumo los 10 más recientes del periodo, con
  `total`/`hay_mas`/`desde` y `periodo_asumido`, sin cambios.

### Key Entities *(include if feature involves data)*

- **Selector `id_ref` (obligatorio)**: referencia opaca de un producto obtenida en una consulta previa.
  Sigue siendo un selector, nunca identidad ni prueba de propiedad; ahora su presencia es **requisito**
  para consultar movimientos.
- **Valor resuelto**: número real del producto obtenido al resolver el `id_ref`; vive solo dentro del
  MCP, se usa para pertenencia y consulta, nunca se expone al agente (sin cambios respecto a `009`).
- **Pertenencia**: membresía del número resuelto entre los productos del `sub` (del JWT), verificada
  aguas arriba (sin cambios).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El **100 %** de las consultas de movimientos (cuenta y tarjeta) requieren un `id_ref`:
  una invocación sin él es rechazada por el esquema de la herramienta, verificado por prueba estructural
  sobre la definición que ve el agente.
- **SC-002**: No existe ningún camino que devuelva movimientos de más de un producto en una sola
  consulta, verificado porque toda ruta de la tool exige y usa un `id_ref` concreto.
- **SC-003**: Ante un `id_ref` ausente/vacío, inexistente, de otra conversación o expirado, el **100 %**
  de las respuestas son **indistinguibles** entre sí (mismo estado `no_pertenece` y mismo mensaje),
  verificado por pruebas que comparan las respuestas, y en ninguna se consulta el core.
- **SC-004**: El **100 %** de los registros de auditoría de estas operaciones están libres del `id_ref`
  y del número resuelto (sin regresión respecto a `009`).
- **SC-005**: Una pregunta transversal ("¿tengo cargos duplicados?") se resuelve con **una consulta de
  movimientos por producto** (cada una con su `id_ref`) y **ninguna** consulta agregada, verificado en
  una eval de comportamiento.

## Assumptions

- **Supersede la opcionalidad de `009` y el default "todos" de `007`**: las tools de movimientos dejan
  de aceptar la ausencia de selector; el `id_ref` pasa a requerido. Las notas `005`/`007`/`009` que
  describen "sin `id_ref` = todos los productos" quedan superseded por este feature.
- **Mapeo defensivo del `id_ref` ausente/vacío → `no_pertenece`**: aunque el esquema lo marca requerido
  (el agente siempre debería enviarlo), el handler trata un `id_ref` ausente/vacío que llegue de todos
  modos como una referencia que no resuelve, para no abrir una señal distinta (anti-enumeración,
  Principio III). No se introduce un estado nuevo.
- **La capacidad agregada no se sustituye por una tool nueva**: este feature la **retira**; las
  preguntas transversales se resuelven con varias consultas (una por producto). Queda fuera de alcance
  cualquier endpoint de agregación.
- **Alcance = entrada (selector)**: igual que `009`, este feature **no** tokeniza la **salida** de
  movimientos (la referencia del producto y la **glosa** siguen en claro) ni sanea la glosa; **SEC-004
  permanece abierta**. Este feature la **mitiga parcialmente** (menos movimientos por respuesta) pero no
  la cierra.
- **La resolución ocurre en el MCP, no en el agente** (Principio X): sin cambios respecto a `009`.

## Dependencies

- `009-movimientos-idref`: selector `id_ref`, resolución en el MCP, pertenencia aguas arriba y mapeo a
  `no_pertenece`. Este feature **endurece** `009` (de opcional a obligatorio) reutilizando su
  maquinaria; no la reemplaza.
- `007-movimientos-paginacion`: paginación y confirmación de periodo, ahora **por producto** (intactas).
- `008-tokenizacion-pii`: emisión de `id_ref`/`masked` en las consultas de cuentas/tarjetas (fuente de
  las referencias que el agente debe obtener antes).
- `012-descripciones-tools-mcp`: la descripción y el esquema de cada tool son la fuente de verdad (el
  MCP), donde se declara `id_ref` como requerido.
