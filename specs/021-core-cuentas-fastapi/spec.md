# Feature Specification: Core de Cuentas (microservicio bancario independiente)

**Feature Branch**: `021-core-cuentas-fastapi`

**Created**: 2026-12-07

**Status**: Publicado

**Input**: User description: "Crear el core de cuentas como microservicio FastAPI independiente, con BD SQLite (cuentas por cliente). Funcionalidad: ver saldo por cuenta, ver movimientos por cuenta, crear intención de pago, aprobar pago con transaccionId. Es un módulo aparte; el MCP solo orquesta operaciones para el agente y no tiene lógica de negocio (la lógica vive en el core)."

## Resumen

Hasta hoy el "core bancario" no existe como servicio: vive solo como un cliente en el MCP de
cuentas (`CoreCuentasFake` en memoria para demo/pruebas, y `CoreCuentasHttp` apuntando a un backend
inexistente). Esta feature crea ese **core de cuentas real** como **módulo/servicio independiente**,
con su propia base de datos, dueño de **toda la lógica de negocio** (pertenencia, fondos, ciclo de
vida del pago, idempotencia). El MCP pasa a ser un simple orquestador: tokeniza, confirma con el
cliente y audita, pero **no decide nada de negocio**.

El core debe ser un **reemplazo directo** del simulado actual a nivel de **operaciones** (mismos
recursos, payloads y estados); activar el core real no debe tocar los handlers, los schemas de tools
ni el agente. La única excepción es el **transporte de credencial** del cliente `CoreCuentasHttp`, que
se eleva a token delegado (ver Clarifications).

## Clarifications

### Session 2026-12-07

- Q: ¿Cómo debe autenticar el core la petición que le llega del MCP de cuentas? → A: **Token delegado
  OBO audience-bound (Principio X puro)**. El MCP canjea un token delegado `aud=manubank-core` con
  scopes por capacidad y cadena de actor (`act`); el core lo verifica como resource server (firma,
  emisor, audiencia propia, vigencia y scope) **antes** de la lógica, fail-closed.
- Q: ¿La intención de pago (reserva) registrada en el core debe expirar por sí sola con un TTL propio?
  → A: **Sí; el core expira la reserva tras un TTL fijo**, independientemente del MCP; una reserva
  expirada no es capturable.
- Q: ¿La base de datos SQLite del core debe persistir entre reinicios o recrearse en cada arranque? →
  A: **Persistir en volumen entre reinicios (durable)**; la siembra ocurre solo si la BD está vacía,
  para no sobrescribir datos existentes.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar el saldo de mis cuentas (Priority: P1)

Como cliente autenticado, quiero conocer el saldo disponible de cada una de mis cuentas, para saber
de cuánto dispongo. El core resuelve mi identidad a partir de la credencial firmada que presenta el
llamante y devuelve **solo** mis cuentas (número, tipo, moneda, saldo, estado), nunca las de otro.

**Why this priority**: Es el caso de uso más simple y la base del módulo: establece la BD, la
resolución de identidad, el filtrado por titular y la frontera de red. Entregado solo, ya reemplaza
la parte de lectura de saldo del core simulado y es un MVP demostrable de punta a punta.

**Independent Test**: Sembrar la BD con un cliente que tiene dos cuentas y otro sin cuentas; consultar
el saldo con la credencial de cada uno y verificar que cada cliente ve exactamente sus cuentas (y el
cliente sin cuentas, un resultado vacío explícito), sin lógica de negocio del lado del MCP.

**Acceptance Scenarios**:

1. **Given** un cliente con dos cuentas (ahorros y corriente), **When** consulta su saldo, **Then**
   recibe ambas cuentas con su saldo disponible, moneda, tipo y estado, y ninguna cuenta ajena.
2. **Given** un cliente sin cuentas, **When** consulta su saldo, **Then** recibe un resultado vacío
   explícito (no un error).
3. **Given** un cliente que filtra por tipo de cuenta, **When** consulta, **Then** recibe solo las
   cuentas de ese tipo.
4. **Given** una petición sin credencial válida (ausente, expirada o con firma inválida), **When**
   llega al core, **Then** se rechaza sin acceder a los datos.

---

### User Story 2 - Consultar los movimientos de una cuenta (Priority: P2)

Como cliente autenticado, quiero ver los movimientos de mis cuentas en un mes determinado, para
revisar mis cargos y abonos. El core devuelve, por movimiento, fecha/hora, glosa, moneda, importe con
signo (negativo = cargo, positivo = abono), saldo resultante e identificador de transacción cuando
exista, acotable por tipo de cuenta y por número de cuenta propia.

**Why this priority**: Es la segunda capacidad de lectura y completa el panorama de consulta. Depende
de la misma base (identidad, pertenencia, BD) que US1 pero aporta valor independiente.

**Independent Test**: Sembrar movimientos de un cliente en un mes y dejar otro mes vacío; consultar
cada mes y verificar que se devuelven los del mes pedido con su signo y saldo, y que un mes sin
movimientos devuelve vacío explícito.

**Acceptance Scenarios**:

1. **Given** una cuenta con movimientos en el mes consultado, **When** se piden los movimientos de ese
   mes, **Then** se devuelven todos los del periodo con fecha/hora, glosa, moneda, importe con signo y
   saldo resultante.
2. **Given** un mes sin movimientos, **When** se consulta, **Then** se devuelve un resultado vacío
   explícito.
3. **Given** dos cargos duplicados (misma glosa, importe y cuenta, minutos de diferencia) con distinto
   identificador de transacción, **When** se consultan, **Then** se devuelven como dos movimientos
   distinguibles.
4. **Given** un número de cuenta que no pertenece al cliente, **When** se usa para acotar la consulta,
   **Then** no se exponen movimientos de esa cuenta.

---

### User Story 3 - Crear una intención de pago (Priority: P3)

Como cliente autenticado, quiero registrar una intención de pago desde una de mis cuentas hacia un
beneficiario por un importe dado, para dejar preparada la operación antes de autorizarla. El core
valida que la cuenta origen es mía y que hay fondos suficientes, **sin mover ni retener dinero**, y
devuelve una referencia de la intención.

**Why this priority**: Primera capacidad con efecto potencial; es la antesala del pago. Se valida de
forma independiente comprobando que el saldo no cambia al crearla.

**Independent Test**: Crear una intención sobre una cuenta propia con fondos suficientes y verificar
que se devuelve una referencia y que el saldo de la cuenta no cambia; repetir con fondos insuficientes
y verificar el resultado propio de "fondos insuficientes".

**Acceptance Scenarios**:

1. **Given** una cuenta origen propia con saldo suficiente, **When** se crea una intención de pago,
   **Then** el core devuelve una referencia de intención y el saldo de la cuenta **no** cambia.
2. **Given** una cuenta origen propia sin saldo suficiente, **When** se crea la intención, **Then** el
   core responde con un resultado propio de "fondos insuficientes", distinto de un fallo del core.
3. **Given** una misma intención identificada por el mismo `payment_id`, **When** se crea dos veces,
   **Then** la segunda devuelve la misma referencia sin registrar una segunda intención.
4. **Given** una cuenta origen que no pertenece al cliente, **When** se intenta crear la intención,
   **Then** se rechaza sin exponer si la cuenta existe o no.

---

### User Story 4 - Aprobar un pago con identificador de transacción (Priority: P4)

Como cliente autenticado (tras autorizar la operación), quiero aprobar una intención de pago existente
usando su `payment_id` y el identificador de transacción de la autorización, para que el core ejecute
el cargo. El core ejecuta **con la instrucción guardada** en la intención (origen, beneficiario,
importe, moneda, concepto), nunca con datos reenviados por el llamante, y devuelve un folio.

**Why this priority**: Es el único paso que mueve dinero; depende de US3 (una intención previa). Se
cierra al final porque exige el resto de la base y es la operación de mayor riesgo.

**Independent Test**: Partiendo de una intención creada, aprobarla con un identificador de transacción
válido y verificar que se devuelve un folio y que reintentarla con el mismo `payment_id` devuelve el
mismo folio sin un segundo cargo.

**Acceptance Scenarios**:

1. **Given** una intención de pago registrada y un identificador de transacción válido, **When** se
   aprueba, **Then** el core ejecuta el pago con la instrucción guardada y devuelve un folio.
2. **Given** una aprobación sin identificador de transacción (vacío/ausente), **When** llega al core,
   **Then** se rechaza sin ejecutar el cargo.
3. **Given** una intención ya aprobada, **When** se reintenta la aprobación con el mismo `payment_id`,
   **Then** se devuelve el mismo folio y no se ejecuta un segundo cargo (idempotencia).
4. **Given** una intención inexistente, ya cancelada o expirada, **When** se intenta aprobar, **Then**
   se responde con un resultado propio y no se ejecuta cargo.
5. **Given** que entre la creación y la aprobación la cuenta se quedó sin fondos (sin retención),
   **When** se aprueba, **Then** el core responde "fondos insuficientes" y no ejecuta el cargo.

---

### Edge Cases

- **Credencial inválida**: ausente, ilegible, con firma inválida, expirada o con audiencia/alcance
  incorrectos ⇒ rechazo fail-closed **antes** de tocar la BD o ejecutar lógica.
- **Pertenencia cruzada**: una cuenta ajena y una inexistente producen la **misma** respuesta
  (indistinguibles) para no permitir enumeración de cuentas.
- **Periodo sin datos**: un mes sin movimientos devuelve vacío explícito, no un error.
- **Fondos insuficientes**: tanto al crear la intención como al aprobar (puede haber una carrera
  porque no se retienen fondos) ⇒ resultado propio, no fallo técnico.
- **Doble envío / reintentos**: crear o aprobar con el mismo `payment_id` nunca duplica la intención ni
  el cargo (idempotencia por `payment_id`).
- **Manipulación de la instrucción**: aprobar reenviando un importe o beneficiario distintos no cambia
  lo que se ejecuta; el core usa siempre la instrucción guardada en la intención.
- **Cancelar una intención**: una intención no aprobada puede cerrarse; cerrarla de nuevo es inocuo; no
  hay importe que devolver porque no se retuvieron fondos.
- **Intención vencida (TTL del core)**: una intención no aprobada que supera su TTL pasa a estado
  terminal por sí sola; aprobarla después responde con un resultado propio y no ejecuta cargo.
- **Reinicio del servicio**: tras un reinicio, las cuentas, movimientos, reservas y pagos persistidos
  siguen disponibles (BD durable); la siembra no se repite si la BD ya tiene datos.
- **Core/BD no disponible**: se expone un fallo genérico de origen, sin filtrar detalles técnicos.

## Requirements *(mandatory)*

### Functional Requirements

**Identidad y autorización**

- **FR-001**: El core DEBE verificar, como **resource server**, un **token de usuario delegado** (OBO /
  token-exchange, RFC 8693) **audience-bound** a sí mismo (`aud=manubank-core`), con el **scope** de la
  capacidad invocada y la **cadena de actor** (`act`) que preserva al usuario (`sub`). La identidad del
  cliente se resuelve de ese token (no de un parámetro de negocio) y el core sirve **únicamente** los
  recursos cuyo titular coincide con ese `sub`.
- **FR-002**: El core DEBE rechazar **fail-closed** —sin acceder a la BD ni ejecutar lógica— todo token
  ausente, ilegible, con firma inválida, expirado, con **audiencia ajena** (emitido para otro servicio,
  prohibido el *passthrough*) o con **scope insuficiente** para la capacidad invocada.
- **FR-003**: La **pertenencia** se valida en el core por el titular. Una cuenta ajena y una inexistente
  DEBEN producir la **misma** respuesta (indistinguibles), sin revelar cuál es el caso.

**Consulta de saldo (US1)**

- **FR-004**: El core DEBE devolver, por cada cuenta del cliente, su número, tipo, moneda, saldo
  disponible y estado; y DEBE permitir filtrar por tipo de cuenta.
- **FR-005**: Un cliente sin cuentas DEBE obtener un **resultado vacío explícito**, no un error.

**Consulta de movimientos (US2)**

- **FR-006**: El core DEBE devolver los movimientos de las cuentas del cliente para un **mes calendario**
  (año + mes); cada movimiento incluye fecha/hora, glosa, moneda, **importe con signo** (negativo =
  cargo, positivo = abono), saldo resultante e identificador de transacción cuando exista.
- **FR-007**: La consulta de movimientos DEBE poder acotarse por tipo de cuenta y por número de cuenta
  **ya validado como propio**; un número ajeno no expone movimientos.
- **FR-008**: Un periodo sin movimientos DEBE devolver un **resultado vacío explícito**.

**Crear intención de pago (US3)**

- **FR-009**: El core DEBE permitir crear una **intención de pago** sobre una cuenta origen del cliente,
  indicando beneficiario, importe, moneda y concepto, identificada por un `payment_id` provisto por el
  llamante.
- **FR-010**: Al crear la intención, el core DEBE validar la **pertenencia** de la cuenta origen y la
  **suficiencia de fondos** (saldo disponible ≥ importe) **sin retener ni congelar** fondos.
- **FR-011**: Crear la intención **NO DEBE** mover dinero ni alterar el saldo de ninguna cuenta.
- **FR-012**: **Fondos insuficientes** DEBE ser un resultado propio, **distinto** de un fallo técnico del
  core.
- **FR-013**: La creación DEBE ser **idempotente** por `payment_id`: repetirla devuelve la misma
  referencia de intención, sin registrar una segunda.

**Aprobar/ejecutar el pago (US4)**

- **FR-014**: El core DEBE permitir aprobar una intención existente mediante su `payment_id` acompañado
  de un **identificador de transacción** (token de autorización) **no vacío**; sin él, la ejecución DEBE
  rechazarse.
- **FR-015**: La aprobación DEBE ejecutarse con la **instrucción guardada** en la intención (origen,
  beneficiario, importe, moneda, concepto); el core **NO DEBE** aceptar que el llamante reenvíe esos
  datos al aprobar.
- **FR-016**: La aprobación DEBE ser **idempotente** por `payment_id`: reintentar devuelve el **mismo
  folio** sin ejecutar un segundo cargo.
- **FR-017**: Al aprobar, el core DEBE **revalidar fondos** (puede haber carrera porque no se retienen) y,
  si ya no alcanzan, responder "fondos insuficientes" sin ejecutar el cargo.
- **FR-018**: Aprobar una intención **inexistente, ya cerrada/cancelada o expirada** DEBE devolver un
  resultado propio, sin ejecutar cargo. Una reserva **expirada no es capturable**.
- **FR-019**: Una aprobación exitosa DEBE devolver un **folio/comprobante** del pago ejecutado.

**Ciclo de vida de la intención**

- **FR-020**: El core DEBE permitir **cerrar/cancelar** una intención no aprobada; la operación es
  **idempotente** y terminal, y —al no haber fondos retenidos— no implica devolución de importe.
- **FR-020b**: El core DEBE **expirar** una intención no aprobada transcurrido un **TTL fijo** desde su
  creación, de forma autónoma (sin depender del MCP). Una reserva expirada pasa a un estado terminal no
  capturable; expirar es equivalente a cerrar a efectos de ejecución (no mueve dinero).

**Persistencia y datos**

- **FR-021**: Las cuentas de los clientes, sus movimientos, las intenciones de pago y los pagos ejecutados
  DEBEN **persistir** en el almacenamiento propio del core de forma **durable entre reinicios** (los
  datos sobreviven al reinicio del servicio).
- **FR-022**: El core DEBE **sembrar** datos de clientes de prueba equivalentes a los que usa hoy el
  entorno simulado, **solo si la base de datos está vacía**, de modo que los escenarios de demo existan
  al primer arranque sin sobrescribir datos ya persistidos en arranques posteriores.

**Frontera de confianza y arquitectura**

- **FR-023**: **Toda** la lógica de negocio (pertenencia, validación de fondos, ciclo de vida de la
  intención, idempotencia, cálculo de folio) DEBE residir en el **core**. El MCP **NO DEBE** contener
  reglas de negocio; solo orquesta (tokeniza, confirma, audita).
- **FR-024**: El core es un **servicio interno**: **NO DEBE** publicarse al agente a través del Gateway y
  solo DEBE ser accesible por **red privada** desde el MCP de cuentas (Principio X).
- **FR-025**: El core DEBE ser **compatible con el contrato de operaciones que el MCP de cuentas ya
  consume** (recursos, payloads y estados): consultar cuentas, consultar movimientos, **registrar
  reserva**, **capturar** por `payment_id` y **cancelar** reserva. Activar el core real **no DEBE**
  requerir cambios en los handlers del MCP, los schemas de tools ni el agente. **Única excepción**: el
  **transporte de credencial** del cliente del core (hoy reenvía el JWT de usuario crudo) se eleva a
  adjuntar el **token delegado OBO** (FR-001); ese cambio queda confinado al cliente/cableado del core,
  no a la lógica de negocio del MCP.
- **FR-025b**: La operación legacy de **pago directo** (sin reserva previa) **NO** está en alcance: el
  flujo activo del MCP usa exclusivamente registrar/capturar/cancelar. El core **no** necesita exponer
  un endpoint de pago directo.

**Auditoría (Principio XI)**

- **FR-026**: El core DEBE emitir un registro de auditoría estructurado de cada operación (consultas y
  pagos) **sin PII**: identidad **hasheada** (nunca el identificador del cliente en claro), sin números de
  cuenta, glosas ni montos en claro. Un intento denegado se audita sin revelar el dato que lo motivó.

### Key Entities

- **Cliente**: titular de cuentas, identificado por el `sub` de su credencial. No se almacena PII más allá
  de lo necesario para asociar cuentas al titular.
- **Cuenta**: pertenece a un cliente; atributos: número de cuenta, tipo (p. ej. ahorros/corriente),
  moneda, saldo disponible, estado.
- **Movimiento**: asociado a una cuenta; atributos: fecha/hora, glosa, moneda, importe con signo, saldo
  resultante e identificador de transacción (cuando exista).
- **Intención de pago (reserva)**: operación preparada pero no ejecutada; atributos: `payment_id`, cuenta
  origen, beneficiario, importe, moneda, concepto, estado (registrada | aprobada/capturada |
  cerrada/cancelada | **expirada**), instante de creación y **vencimiento (TTL)**, referencia de reserva
  y, al ejecutarse, folio.
- **Pago ejecutado**: resultado de aprobar una intención; atributos: folio, `payment_id` asociado.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: En las pruebas de pertenencia, un cliente recibe **exactamente** sus cuentas y movimientos
  y **0** recursos ajenos (sin fugas de datos de terceros).
- **SC-002**: El **95%** de las consultas de saldo y movimientos devuelve resultado en **menos de 1
  segundo** con la BD sembrada de demo.
- **SC-003**: Crear una intención de pago deja el saldo de la cuenta **idéntico** antes y después (0
  variación de saldo al preparar).
- **SC-004**: Reintentar la creación o la aprobación con el mismo `payment_id` produce **0** intenciones
  duplicadas y **0** cargos duplicados (idempotencia del 100% en las pruebas de reintento).
- **SC-005**: El importe y el beneficiario ejecutados coinciden **siempre** con los registrados en la
  intención: **0** discrepancias aunque el llamante reenvíe datos distintos al aprobar.
- **SC-006**: **0** accesos a la BD ante peticiones con credencial ausente/inválida/expirada (rechazo
  previo verificable).
- **SC-007**: Activar el core real en lugar del simulado requiere **0** modificaciones en el MCP para que
  los escenarios de demo existentes sigan pasando.

## Assumptions

- **Stack solicitado**: el core se implementa como microservicio **FastAPI** con base de datos **SQLite**
  **durable** (volumen persistente; requisito explícito del usuario). El detalle de implementación
  (esquema, migraciones, estructura de carpetas, valor concreto del TTL de reserva) se define en el
  `/speckit-plan`.
- **Contrato preexistente**: el core adopta el contrato de operaciones que el cliente `CoreCuentasHttp`
  del MCP ya consume hoy (consultar cuentas, consultar movimientos, registrar reserva, capturar por
  `payment_id`, cancelar reserva), para ser un **reemplazo directo** de `CoreCuentasFake` a nivel de
  operaciones. Mapeo de los verbos del usuario: "crear intención de pago" = **registrar reserva** (valida
  fondos sin hold); "aprobar pago con transaccionId" = **capturar** con token de transacción.
- **Credencial MCP→core (resuelto)**: el tramo usa **token delegado OBO** `aud=manubank-core` con scopes
  por capacidad y cadena de actor (FR-001). Implica un **cliente Keycloak nuevo** (`manubank-core`) con
  sus audiencias/scopes y un **canje encadenado MCP→core** (reutilizando el patrón de
  `shared/seguridad/token_exchange.py` de [018]). Esto **cierra** el tramo MCP→core bajo el Principio X;
  el detalle de cableado (incluida la actualización del transporte en `CoreCuentasHttp`) es trabajo del
  plan. Puede quedar **fake en el demo** (como el canje MCP→vault de [018]) si montar la cascada de
  audiencias por-cliente del core resulta costosa; de ser así, se registra la salvedad en `WARNING.MD`.
- **Datos semilla**: la BD se siembra con clientes equivalentes a los del entorno fake actual (p. ej. un
  cliente con cuentas de ahorros y corriente, un cliente sin cuentas y un tercer titular para probar
  pertenencia cruzada), de modo que el quickstart y las demos sigan funcionando.
- **Validación de periodo**: la traducción de lenguaje natural a año/mes y el rechazo de periodos
  futuros/inválidos siguen siendo responsabilidad del MCP/agente ([004]); el core opera sobre un
  año+mes ya resueltos y devuelve vacío si no hay datos.
- **Identidad**: el token delegado que el core verifica porta el `sub` del cliente; la pertenencia se
  filtra por ese `sub`, nunca por un identificador recibido en el cuerpo del mensaje (Principio IV).
- **TTL de reserva**: el core expira autónomamente las reservas no aprobadas (FR-020b); el valor concreto
  del TTL se fija en el plan, coherente con el TTL del `IntentPago` del MCP ([020]).
- **Aislamiento de pruebas**: aunque la BD es durable en ejecución (FR-021), las pruebas usan una BD
  temporal/efímera por caso para no depender de estado previo ni contaminar entre tests.

## Dependencies

- **MCP de cuentas** (`src/mcp_cuentas/`): consumidor del core vía `CoreCuentasHttp`; su contrato es la
  referencia de compatibilidad (FR-025). No debe modificarse para activar el core real.
- **Keycloak** ([017]/[018]): emisor y firmante del token delegado que el core verifica; requiere un
  cliente `manubank-core` nuevo (audiencia + scopes por capacidad) y el canje encadenado MCP→core.
- **Red privada** `manubank-interna`: el core vive aquí y **no** se expone por el Gateway (FR-024).
- **Constitución** (`.specify/memory/constitution.md` v2.0.0): Principios III, IV, VIII, X y XI aplican al
  core.
