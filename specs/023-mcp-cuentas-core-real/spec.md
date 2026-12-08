# Feature Specification: El MCP de cuentas usa el core real (sin datos fake en ejecución)

**Feature Branch**: `023-mcp-cuentas-core-real`

**Created**: 2026-12-08

**Status**: Publicado

**Input**: User description: "El MCP de cuentas debe utilizar el core de cuentas, nada de usar datos fake"

## Contexto y problema

El core bancario ya existe como **microservicio real** (`src/core_cuentas/`, FastAPI + SQLite durable,
feature `021`), dueño de toda la lógica de negocio y de los datos de cuentas/movimientos/pagos. Sin
embargo, el MCP de cuentas **todavía puede servir datos en memoria** (`CoreCuentasFake`, datos demo):

- El **valor por defecto** del sistema es el core fake (`MANUBANK_CORE_FAKE` por defecto `true`); solo el
  `docker-compose` lo invierte explícitamente para `mcp-cuentas`. Cualquier otra forma de ejecutar el
  producto (local, otro orquestador) sirve datos de demo en memoria.
- La activación del core real de `021` se validó **offline**; no hay una verificación **viva, de punta a
  punta**, de que una consulta de cuentas/movimientos (y una operación de pago) provenga efectivamente
  del microservicio durable y **nunca** del fake.

El objetivo de esta feature es que **el producto en ejecución use siempre el core real** como única
fuente de verdad de datos de cuentas, dejando el core fake **confinado a la suite de pruebas** (dobles
offline), y **verificarlo en vivo**.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El cliente ve sus datos reales del core, no datos de demo (Priority: P1)

Un cliente autenticado consulta sus cuentas y movimientos a través del agente. La información que recibe
proviene del **core bancario real** (microservicio con almacenamiento durable), no de un conjunto de
datos de demostración en memoria. Si el core bancario está caído o mal configurado, el cliente recibe
un error de origen genérico, **no** datos fabricados.

**Why this priority**: Es el núcleo de la petición ("nada de usar datos fake"). Sin esto, el agente
puede presentar al cliente información demo como si fuera real, lo que es inaceptable en un producto
bancario. Entrega por sí solo el valor principal de la feature.

**Independent Test**: Levantar el sistema completo, autenticarse como un cliente y pedir "mis cuentas" y
"mis movimientos de este mes"; verificar que los importes/saldos coinciden con lo que hay en el
almacenamiento durable del core (y que un dato que solo existía en el conjunto demo en memoria ya **no**
aparece). Apagar el core y repetir: el cliente recibe un error de origen, nunca datos de demo.

**Acceptance Scenarios**:

1. **Given** el sistema en ejecución con el core real poblado, **When** el cliente consulta sus cuentas,
   **Then** el agente devuelve exactamente las cuentas que el core tiene para ese cliente (resumen
   enmascarado, sin número en claro), y ninguna cuenta de demostración.
2. **Given** el core real con movimientos durables de un mes, **When** el cliente consulta los
   movimientos de ese mes, **Then** se devuelven los del core con su signo/saldo, no los de demo.
3. **Given** el core real **caído o inaccesible**, **When** el cliente consulta sus cuentas, **Then** el
   agente responde con un error de origen genérico y **no** cae a datos fake.
4. **Given** un dato modificado directamente en el almacenamiento durable del core, **When** el cliente
   vuelve a consultar, **Then** el cambio se refleja (confirma que la fuente es el core, no memoria).

---

### User Story 2 - Las pruebas siguen corriendo offline con dobles (Priority: P2)

El equipo ejecuta la suite de pruebas (unidad, contrato, evals estructurales) sin red ni servicios
externos. Las pruebas usan el **doble en memoria** del core como antes; el core fake queda disponible
**solo** para este fin.

**Why this priority**: Invertir el valor por defecto al core real no debe romper la disciplina del
proyecto de pruebas deterministas y offline. Es condición para que la feature sea mantenible, pero es
secundaria al valor para el cliente de US1.

**Independent Test**: Ejecutar la suite completa de pruebas en una máquina sin red y sin ningún servicio
levantado; verificar que pasa en verde y que ninguna prueba intenta alcanzar el core real por red.

**Acceptance Scenarios**:

1. **Given** una máquina sin red ni servicios, **When** se ejecuta la suite de pruebas, **Then** pasa en
   verde usando el doble en memoria.
2. **Given** la suite de pruebas, **When** se inspecciona qué construye el cliente del core en cada
   prueba, **Then** el doble se inyecta explícitamente (no depende del valor por defecto del producto).

---

### User Story 3 - Verificación viva de punta a punta (Priority: P3)

Un operador levanta el stack y confirma, con una prueba repetible, que la ruta completa
agente → gateway → MCP de cuentas → core real sirve datos del almacenamiento durable, incluida una
operación de pago (reserva/confirmación) que queda registrada en el core.

**Why this priority**: Cierra el gap de `021` (validado solo offline). Da confianza de despliegue, pero
depende de US1 ya implementada.

**Independent Test**: Seguir un quickstart que levante el stack, ejecute una consulta y un pago contra el
core real y verifique que el efecto (p. ej. una reserva/captura) quedó registrado en el almacenamiento
durable y sobrevive a un reinicio.

**Acceptance Scenarios**:

1. **Given** el stack levantado, **When** se ejecuta el quickstart de verificación, **Then** cuentas,
   movimientos y una operación de pago se resuelven contra el core real y el resultado es observable en
   su almacenamiento durable.
2. **Given** un pago confirmado, **When** se reinicia el stack y se vuelve a consultar, **Then** el
   efecto persiste (durabilidad).

---

### Edge Cases

- **Core inaccesible / timeout**: el MCP devuelve error de origen genérico; **nunca** fallback a fake.
- **Configuración incoherente** (modo real pedido pero sin dirección del core): el servicio falla al
  arrancar de forma clara (fail-closed), en vez de degradar silenciosamente a fake.
- **Almacenamiento durable vacío** en el primer arranque: el core lo siembra (comportamiento de `021`),
  de modo que la verificación viva tiene datos; esta feature no reintroduce la siembra en el MCP.
- **Pruebas**: una prueba que (por error) no inyecte el doble no debe alcanzar la red; el modo de prueba
  se fija explícitamente.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: En ejecución (fuera de la suite de pruebas), el MCP de cuentas DEBE resolver cuentas,
  movimientos y operaciones de pago **exclusivamente** contra el core bancario real; NUNCA DEBE servir
  datos en memoria/de demostración.
- **FR-002**: El **valor por defecto** del sistema DEBE ser "core real", de modo que cualquier ejecución
  real del producto (local o en contenedores) use el core sin necesidad de configuración adicional; el
  uso del doble en memoria DEBE requerir una opción explícita.
- **FR-003**: El core fake (doble en memoria) DEBE quedar confinado a la suite de pruebas automatizadas
  (unidad, contrato, evals); NO DEBE existir ninguna ruta de ejecución del producto que lo instancie.
- **FR-004**: Si el core real no responde o está mal configurado, el MCP DEBE devolver un error de origen
  genérico (o fallar al arrancar de forma fail-closed según el caso), y en ningún caso DEBE caer a datos
  fake.
- **FR-005**: La suite de pruebas DEBE seguir ejecutándose **sin red** ni servicios externos y pasar en
  verde, inyectando el doble en memoria de forma explícita (independiente del valor por defecto del
  producto).
- **FR-006**: DEBE existir una verificación **viva, de punta a punta** (quickstart repetible) que
  demuestre que cuentas, movimientos y una operación de pago provienen del core real y que su efecto
  queda en el almacenamiento durable y sobrevive a un reinicio.
- **FR-007**: El cambio NO DEBE alterar el contrato de las herramientas que ve el agente, sus esquemas,
  ni el system prompt (Principio I/II): es un cambio de cableado/fuente de datos, no de interfaz; añadir
  esta capacidad no toca la configuración del gateway.
- **FR-008**: El aislamiento del core como servicio interno DEBE mantenerse (sin puerto de host, no
  alcanzable por el agente/gateway, no target del gateway); la pertenencia DEBE seguir resolviéndose por
  la identidad del cliente en el core, nunca por un identificador recibido en el mensaje.
- **FR-009**: La feature NO DEBE registrar datos sensibles nuevos hacia el LLM ni hacia la auditoría; el
  resumen de cuentas sigue enmascarado (sin número en claro) y la auditoría sigue sin PII.

### Key Entities *(include if feature involves data)*

- **Cuenta (resumen)**: lo que el cliente ve de cada cuenta (referencia opaca + valor enmascarado,
  saldo); su fuente pasa a ser siempre el core real.
- **Movimiento**: entrada de un periodo (fecha, glosa saneada, importe con signo, saldo); servido por el
  core real.
- **Core bancario (servicio real)**: microservicio interno con almacenamiento durable, única fuente de
  verdad de datos y lógica de negocio de cuentas.
- **Doble en memoria del core**: implementación de prueba del mismo contrato, usada solo por la suite de
  pruebas.
- **Modo de datos del MCP**: selector de configuración (real por defecto / doble solo en pruebas) que
  determina de dónde obtiene el MCP sus datos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Con el sistema levantado, el **100%** de las consultas de cuentas/movimientos de un cliente
  provienen del almacenamiento durable del core (verificable: un dato sembrado/modificado en el core se
  refleja; un dato que solo existía en el conjunto demo en memoria ya no aparece).
- **SC-002**: La suite de pruebas completa pasa con **0** dependencias de red y **0** servicios externos
  levantados.
- **SC-003**: Hay **0** rutas de ejecución del producto que instancien el doble en memoria del core
  (verificable por inspección del código de arranque del MCP).
- **SC-004**: Con el core caído, el **100%** de las consultas devuelven error de origen y **0** devuelven
  datos de demostración.
- **SC-005**: Activar/consolidar el modo real requiere **0** cambios en los esquemas de herramientas, el
  system prompt o la configuración del gateway.
- **SC-006**: Un reinicio del stack conserva el **100%** de los efectos de pago previamente confirmados
  (durabilidad reverificada).

## Assumptions

- El core real (microservicio de `021`) ya existe y expone el contrato que el cliente HTTP del MCP ya
  consume; esta feature **no** reimplementa el core ni cambia su contrato.
- El `docker-compose` ya cablea `mcp-cuentas` al core real (`021`); esta feature **consolida** ese
  comportamiento como valor por defecto a nivel de producto y lo **verifica en vivo**.
- El doble en memoria del core se **conserva** como instrumento de prueba (no se elimina); las pruebas lo
  inyectan directamente, por lo que invertir el valor por defecto del producto no las afecta.
- **SEC-017 se mantiene aceptada** para esta feature: el tramo MCP→core corre en modo relajado (reenvía
  el JWT del usuario, que el core verifica por firma contra el JWKS del realm). **Cerrarla** con un canje
  de token delegado real MCP→core (audiencia propia del core + scope por capacidad, con la cascada de
  cliente en el proveedor de identidad) queda como **seguimiento**, fuera de alcance aquí.
- **Alcance limitado a `mcp-cuentas`**: los MCP de tarjetas y de reclamos siguen usando su core en
  memoria (su core real es trabajo futuro); el uso del doble de cuentas por parte del MCP de reclamos
  queda **fuera de alcance**.

## Dependencies

- `021` (core de cuentas como microservicio real + almacenamiento durable + contrato HTTP).
- `018` (delegación OBO entre componentes) y `017` (identidades con el proveedor de identidad / JWKS),
  que sustentan la verificación del token por el core. Ver **SEC-017** en `WARNING.MD`.
