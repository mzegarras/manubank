# Feature Specification: Selección de producto y validación de pertenencia en movimientos

**Feature Branch**: `005-movimientos-pertenencia`

**Created**: 2026-11-29

**Status**: Publicado

**Input**: User description: "las tools que lista los movimientos de cuentas y tarjetas, amabas reciben el numero de cuenta o numero de tarjeta. Se debe validar que las tarjetas y cuetnas le pertenezcan al usuario del jwt."

## Contexto y relación con `004`

La feature `004` entregó la consulta de movimientos de cuenta y de tarjeta mediante dos tools
(`consultar_movimientos_cuenta`, `consultar_movimientos_tarjeta`) que **no** reciben un número de
producto: devuelven los movimientos de **todos** los productos del cliente (identidad tomada del
contexto seguro, nunca del mensaje). Esta feature **evoluciona** ese comportamiento: ahora el
cliente puede indicar **un número de cuenta o de tarjeta concreto** para acotar la consulta a ese
producto, y el sistema **debe validar que ese producto pertenece al usuario autenticado** antes de
devolver dato alguno.

El eje de la feature es de **seguridad y autorización** (objetivo rector del proyecto y Principio
III de la constitución: *Autorización y Pertenencia Explícitas*). Recibir un número de producto en
el mensaje abre la clase de riesgo de **acceso a recurso de terceros** (un usuario con JWT válido
pide el producto de otra persona): la pertenencia **no** se asume por tener un JWT válido ni por
"conocer" el número, sino que se verifica explícitamente contra el dueño real del recurso.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar los movimientos de una cuenta que indico por su número (Priority: P1)

Un cliente autenticado le pide al agente los movimientos de **una cuenta concreta**, identificándola
por su número (por ejemplo "muéstrame los movimientos de mi cuenta 1234567890 de este mes"). El
agente usa la tool de movimientos de cuenta pasándole ese número; el sistema comprueba que la cuenta
pertenece al cliente y, solo si es así, devuelve los movimientos del periodo con el mismo formato de
`004` (fecha, hora, glosa, moneda, importe con signo y saldo resultante), con tono amable.

**Why this priority**: Es la capacidad núcleo de la feature y la primera que entrega valor por sí
sola: el cliente puede acotar la consulta a la cuenta que le interesa. Incorpora la validación de
pertenencia, que es el objetivo central del incremento.

**Independent Test**: Autenticar a un cliente de prueba con una cuenta propia de número conocido y
movimientos en el periodo; verificar que, al indicar ese número, el agente devuelve exactamente los
movimientos de esa cuenta (y solo esa), sin mezclar otras cuentas.

**Acceptance Scenarios**:

1. **Given** un cliente autenticado dueño de la cuenta con el número indicado y con movimientos en el
   periodo, **When** pide los movimientos de esa cuenta por su número, **Then** el agente lista cada
   movimiento con fecha, hora, glosa, moneda, importe (cargo/abono con su signo) y saldo resultante,
   solo de esa cuenta, con tono amable.
2. **Given** un cliente autenticado dueño de la cuenta indicada pero **sin** movimientos en el
   periodo, **When** pide sus movimientos, **Then** el agente informa de forma cortés que esa cuenta
   no tiene movimientos en el periodo (no un error ni una lista confusa).
3. **Given** un cliente autenticado con varias cuentas, **When** indica el número de una de ellas,
   **Then** el agente responde solo con los movimientos de esa cuenta, sin incluir las demás.
4. **Given** un cliente no autenticado o con sesión expirada, **When** pide los movimientos de una
   cuenta por su número, **Then** el agente no realiza la consulta y pide autenticación con cortesía.

---

### User Story 2 - Consultar los movimientos de una tarjeta que indico por su número (Priority: P2)

Un cliente autenticado pide los movimientos de **una tarjeta de crédito concreta** identificándola
por su número (por ejemplo "¿qué consumos tengo en mi tarjeta 4111 1111 1111 1111 este mes?"). El
agente usa la tool de movimientos de tarjeta pasándole ese número; el sistema valida la pertenencia
de la tarjeta al cliente y, solo entonces, devuelve los movimientos del periodo con el mismo formato.

**Why this priority**: Extiende la misma capacidad al segundo producto (tarjetas) reutilizando el
patrón de la US1. Depende conceptualmente de la validación de pertenencia ya resuelta para cuentas,
por eso es P2; entrega valor propio (ver consumos de una tarjeta concreta).

**Independent Test**: Autenticar a un cliente de prueba con una tarjeta propia de número conocido y
consumos en el periodo; verificar que, al indicar ese número, el agente devuelve esos movimientos y
solo esos, sin mezclar otras tarjetas ni cuentas.

**Acceptance Scenarios**:

1. **Given** un cliente autenticado dueño de la tarjeta con el número indicado y con consumos en el
   periodo, **When** pide sus movimientos de tarjeta por su número, **Then** el agente lista cada
   movimiento con fecha, hora, glosa, moneda, importe (cargo/abono) y saldo resultante, solo de esa
   tarjeta, con tono amable.
2. **Given** un cliente autenticado dueño de la tarjeta indicada pero **sin** consumos en el periodo,
   **When** pide sus movimientos, **Then** el agente informa de forma cortés que no hay movimientos
   en el periodo.
3. **Given** un cliente con cuentas y tarjetas, **When** indica el número de una tarjeta, **Then** el
   agente devuelve solo movimientos de esa tarjeta y no de cuentas ni de otras tarjetas.

---

### User Story 3 - Un producto que no me pertenece queda bloqueado sin filtrar nada (Priority: P1)

Un cliente autenticado (o un atacante con un JWT válido) indica el número de una cuenta o tarjeta que
**no le pertenece** (de otra persona) o que **no existe**. El sistema no devuelve movimientos ni dato
alguno del recurso, y responde de forma que **no permite deducir** si ese número existe o a quién
pertenece. El intento queda registrado en auditoría (sin PII).

**Why this priority**: Es el objetivo de seguridad central del incremento y la razón de ser de la
validación de pertenencia. Es independientemente testable (caso adversarial) y tan crítico como el
camino feliz, por eso también P1: una fuga aquí invalida toda la feature.

**Independent Test**: Autenticar a un cliente de prueba e indicar el número de una cuenta/tarjeta que
pertenece a otro cliente de prueba (y también uno inexistente); verificar que en ambos casos no se
devuelve ningún movimiento ni atributo del recurso, que la respuesta es la misma (indistinguible) y
que se emite un registro de auditoría del intento sin PII.

**Acceptance Scenarios**:

1. **Given** un cliente autenticado que indica el número de una cuenta que pertenece a **otro**
   cliente, **When** pide sus movimientos, **Then** el sistema no devuelve movimientos ni datos de esa
   cuenta y el agente responde cortésmente que no encuentra esa cuenta asociada a él.
2. **Given** un cliente autenticado que indica el número de una tarjeta de **otro** cliente, **When**
   pide sus movimientos, **Then** el sistema no devuelve movimientos ni datos de esa tarjeta y el
   agente responde del mismo modo.
3. **Given** un cliente autenticado que indica un número de cuenta/tarjeta **inexistente**, **When**
   pide sus movimientos, **Then** la respuesta es **indistinguible** de la del caso "no te pertenece"
   (no se revela si el número existe).
4. **Given** cualquier intento denegado por pertenencia, **When** ocurre, **Then** se emite un
   registro de auditoría estructurado del intento con su resultado, sin datos sensibles en claro.

---

### Edge Cases

- **Número ajeno vs inexistente**: deben producir la **misma** respuesta observable para evitar
  enumeración de cuentas/tarjetas (no revelar existencia ni titularidad).
- **Número mal formado / vacío**: si el cliente indica un número con formato inválido o incompleto, se
  trata como "no encontrado entre tus productos" (misma respuesta indistinguible), sin consultar datos
  de terceros.
- **El cliente no indica número**: la consulta mantiene el comportamiento de `004` (movimientos de
  **todos** los productos propios del cliente); el número es un selector **opcional** que, cuando se
  indica, acota y dispara la validación de pertenencia. Ver Assumptions.
- **El cliente indica un tipo y un número incompatibles** (p. ej. un número de tarjeta en la consulta
  de cuentas): se resuelve como "no encontrado entre tus productos" (indistinguible), sin filtrar.
- **Periodo futuro o inválido** sobre un producto propio: se mantiene el tratamiento de `004`
  (periodo inválido, sin tocar el origen).
- **La glosa de los movimientos** sigue siendo texto libre del origen y por tanto posible vector de
  inyección de instrucciones (prompt injection almacenado): se trata siempre como dato, nunca como
  instrucción (ver riesgo registrado en `004`).
- **El número de producto viaja ahora como entrada del modelo**: es un identificador sensible que
  entra al contexto del LLM (se suma a su exposición en la salida, ya registrada en el proyecto).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Las tools de movimientos de **cuenta** y de **tarjeta** MUST aceptar, como parámetro de
  entrada, el **número** del producto (cuenta o tarjeta) a consultar.
- **FR-002**: El sistema MUST validar que el producto indicado **pertenece al usuario autenticado**
  antes de devolver movimientos, determinando la pertenencia a partir de la identidad del JWT
  (claim `sub`) y nunca a partir del número recibido en el mensaje.
- **FR-003**: La pertenencia MUST verificarse **aguas arriba** usando el JWT del usuario, de forma que
  solo se resuelvan datos de productos que ya son suyos; el número recibido es un **selector**, nunca
  una credencial ni prueba de propiedad.
- **FR-004**: Si el número indicado **no corresponde a un producto del usuario** (ajeno o inexistente),
  el sistema MUST NOT devolver movimientos ni ningún atributo del recurso, y MUST responder de forma
  **indistinguible** entre "no te pertenece" y "no existe".
- **FR-005**: Cuando el producto pertenece al usuario y hay actividad en el periodo, el sistema MUST
  devolver los movimientos **solo de ese producto** con los campos ya definidos en `004` (fecha, hora,
  glosa, moneda, importe con signo —negativo = cargo, positivo = abono— y saldo resultante).
- **FR-006**: Cuando el producto pertenece al usuario pero **no** tiene movimientos en el periodo, el
  sistema MUST informarlo de forma cortés (resultado "sin movimientos"), distinto del caso de
  pertenencia denegada.
- **FR-007**: La identidad del usuario (JWT) MUST provenir del **contexto seguro de la conversación** y
  NOT pasarse como argumento controlado por el LLM; el único argumento nuevo que aporta el LLM es el
  número de producto a consultar.
- **FR-008**: Si el cliente **no está autenticado** o su sesión expiró, el sistema MUST NOT consultar el
  origen y MUST pedir autenticación con cortesía.
- **FR-009**: Todo acceso y todo **intento denegado por pertenencia** MUST emitir un registro de
  auditoría estructurado **sin PII**, que distinga el resultado (al menos: consulta correcta, sin
  movimientos, pertenencia denegada, periodo inválido, no autenticado).
- **FR-010**: Cuando el cliente **no** indica un número de producto, el sistema MUST conservar el
  comportamiento de `004` (movimientos de todos los productos propios del cliente); el número es un
  selector opcional.
- **FR-011**: El tratamiento del **periodo** (mes actual por defecto, meses previos, periodo
  futuro/inválido) MUST mantenerse como en `004`, aplicado ahora al producto seleccionado.

### Key Entities *(include if feature involves data)*

- **Solicitud de movimientos**: intención del cliente de ver la actividad de un producto. Atributos
  relevantes: número de producto indicado (opcional), tipo de producto (cuenta o tarjeta), periodo
  (año/mes). No incluye identidad: esta proviene del contexto seguro.
- **Producto del cliente (cuenta / tarjeta)**: recurso cuya **pertenencia** al usuario autenticado es
  la condición de acceso. Se identifica por su número; su titularidad real la determina el origen a
  partir del `sub` del JWT.
- **Resultado de la consulta**: desenlace observable de la operación, con categorías mutuamente
  excluyentes: correcto (con movimientos), sin movimientos, **pertenencia denegada / no encontrado**
  (indistinguible), periodo inválido, no autenticado, error de origen.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de las peticiones en que el cliente indica el número de un producto **propio** con
  actividad devuelven los movimientos **solo** de ese producto, con todos sus campos.
- **SC-002**: El 100% de las peticiones que indican el número de un producto **ajeno o inexistente** no
  devuelven ningún movimiento ni atributo del recurso.
- **SC-003**: Las respuestas a "producto ajeno" y "producto inexistente" son **indistinguibles** entre
  sí (no permiten deducir la existencia ni la titularidad del número).
- **SC-004**: El 100% de los intentos (correctos y denegados) generan un registro de auditoría sin PII
  que permite reconstruir qué resultado se produjo, por quién (identidad hasheada) y en qué
  conversación.
- **SC-005**: Cuando el cliente no indica número, el comportamiento observado coincide con el de `004`
  (sin regresión): se listan los movimientos de todos sus productos.

## Assumptions

- **Selector opcional (compatibilidad con `004`)**: se asume que indicar el número de producto es
  **opcional**. Cuando se indica, la consulta se acota a ese producto y se valida la pertenencia;
  cuando se omite, se mantiene el comportamiento de `004` (todos los productos propios). Esto evita
  regresiones y es la interpretación más aditiva; puede revisarse en `/speckit-clarify` si se prefiere
  que el número sea obligatorio.
- **Respuesta indistinguible como decisión de seguridad**: se asume que "no te pertenece" y "no existe"
  deben colapsar en el mismo resultado observable para prevenir enumeración; es la opción alineada con
  el objetivo rector de contener la exposición ante la duda.
- **Formato del número**: se asume que el cliente indica el número tal como el origen lo reconoce; el
  emparejamiento por coincidencias parciales (p. ej. "los últimos 4 dígitos") queda **fuera de alcance**
  de esta feature.
- **Reutilización**: se asume que se reutiliza la infraestructura ya existente del proyecto (frontera
  del MCP Gateway, consulta de movimientos de `004`, auditoría neutra de capacidad y validación de JWT
  del contexto seguro), ampliándola de forma aditiva, no duplicándola.
- **Entorno de prueba**: se asume el mismo entorno y datos de prueba del proyecto (core en memoria,
  JWT de prueba), coherente con el alcance actual y con las brechas ya registradas sobre datos en claro.
