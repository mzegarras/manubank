# Feature Specification: Consulta de Cuentas (Agente Bancario)

**Feature Branch**: `001-consulta-cuentas`

**Created**: 2026-11-28

**Status**: Publicado

**Input**: User description: "vamos a crear un agente para un banco, permitimos consulta sus cuentas, tajertas, prestamos y movimientos. Vamos empezar con la informaciòn de cuentas y con una tool en el agente. El agente debe tener un tono amable y servicial."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar mis cuentas (Priority: P1)

Un cliente autenticado le pide al agente conversacional información sobre sus cuentas
(por ejemplo "¿cuánto tengo?", "muéstrame mis cuentas", "¿cuál es el saldo de mi cuenta
de ahorros?"). El agente, usando una única herramienta (tool) de consulta de cuentas,
recupera las cuentas que pertenecen al cliente y responde con un resumen claro: tipo de
cuenta, moneda, saldo disponible y estado, con un tono amable y servicial.

**Why this priority**: Es el primer módulo del producto y la base sobre la que se
construirán tarjetas, préstamos y movimientos. Entrega valor por sí solo: el cliente
puede conocer el estado de su dinero conversando con el agente. Es el MVP mínimo viable.

**Independent Test**: Se puede probar de forma independiente autenticando a un cliente de
prueba con cuentas conocidas y verificando que, ante una petición de consulta de cuentas,
el agente devuelve exactamente las cuentas de ese cliente con los datos correctos y un
tono amable, sin exponer datos sensibles en claro.

**Acceptance Scenarios**:

1. **Given** un cliente autenticado con una o más cuentas, **When** pide ver sus cuentas,
   **Then** el agente lista cada cuenta con tipo, moneda, saldo disponible y estado, con
   un tono amable y servicial.
2. **Given** un cliente autenticado con varias cuentas, **When** pregunta por el saldo de
   un tipo de cuenta específico (p. ej. ahorros), **Then** el agente responde con el saldo
   de esa cuenta sin mostrar las demás innecesariamente.
3. **Given** un cliente autenticado sin ninguna cuenta, **When** pide ver sus cuentas,
   **Then** el agente le informa de forma cortés que no se encontraron cuentas asociadas.
4. **Given** una conversación en curso, **When** el cliente saluda o agradece, **Then** el
   agente mantiene un tono amable y servicial y lo encamina a la consulta disponible.

---

### Edge Cases

- **Cliente no autenticado o sesión expirada**: el agente no realiza la consulta y pide
  (de forma amable) autenticación antes de continuar.
- **Petición fuera de alcance** (tarjetas, préstamos, movimientos, transferencias): el
  agente aclara con cortesía que por ahora solo puede consultar información de cuentas y
  no inventa datos.
- **El servicio de cuentas no responde o falla**: el agente informa que no pudo obtener la
  información en este momento e invita a reintentar, sin exponer detalles técnicos ni
  datos parciales inconsistentes.
- **Cuenta en estado especial** (bloqueada, inactiva, cerrada): el agente refleja el estado
  con claridad en lugar de presentarla como operativa.
- **Petición ambigua** ("mi plata"): el agente interpreta la intención de consulta de
  cuentas o pide una aclaración breve y cortés.
- **Intento de consultar cuentas de otra persona** (indica otro número o nombre): el agente
  solo devuelve cuentas que pertenecen al cliente autenticado y nunca las de terceros.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El agente MUST ofrecer una herramienta (tool) de consulta de cuentas que
  devuelva las cuentas asociadas al cliente autenticado.
- **FR-002**: El agente MUST devolver, por cada cuenta, al menos: tipo de cuenta, moneda,
  saldo disponible y estado.
- **FR-003**: El agente MUST operar únicamente sobre las cuentas que pertenecen al cliente
  autenticado de la conversación, y MUST NOT devolver cuentas de otros clientes.
- **FR-004**: El agente MUST exigir que el cliente esté autenticado antes de realizar la
  consulta; si no lo está, MUST solicitar autenticación con cortesía y no consultar.
- **FR-005**: El agente MUST NOT exponer identificadores sensibles en claro (número
  completo de cuenta, identificador de cliente) en sus respuestas; MUST presentarlos de
  forma enmascarada o mediante una referencia no sensible.
- **FR-006**: El agente MUST mantener un tono amable y servicial en todas sus respuestas,
  incluidas las de error y las fuera de alcance.
- **FR-007**: Cuando el cliente no tenga cuentas, el agente MUST comunicarlo de forma
  cortés en lugar de devolver una respuesta vacía o un error.
- **FR-008**: Ante peticiones fuera del alcance actual (tarjetas, préstamos, movimientos,
  operaciones), el agente MUST aclarar su límite actual y MUST NOT inventar información.
- **FR-009**: Ante un fallo del origen de datos de cuentas, el agente MUST informar del
  problema de forma comprensible e invitar a reintentar, sin exponer detalles técnicos ni
  datos parciales.
- **FR-010**: El sistema MUST registrar cada consulta de cuentas de forma auditable (quién
  consultó y en qué conversación) sin incluir datos sensibles en claro en el registro.

### Key Entities *(include if feature involves data)*

- **Cliente**: persona autenticada que conversa con el agente; dueña de una o más cuentas.
  Se identifica por el contexto de seguridad de la conversación, no por datos escritos en
  el mensaje.
- **Cuenta**: producto bancario del cliente. Atributos relevantes para esta feature: tipo
  (p. ej. ahorros, corriente), moneda, saldo disponible, estado (activa, bloqueada,
  inactiva, cerrada) y una referencia no sensible para identificarla ante el cliente.
- **Conversación**: sesión entre el cliente y el agente que acota la vigencia del contexto
  de seguridad y de las referencias a datos sensibles.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un cliente autenticado puede obtener el resumen de sus cuentas en una sola
  petición, sin pasos manuales adicionales.
- **SC-002**: En el 100% de las consultas, las cuentas devueltas pertenecen al cliente
  autenticado y no aparece ninguna cuenta de terceros.
- **SC-003**: En el 100% de las respuestas, ningún número completo de cuenta ni
  identificador de cliente aparece en claro.
- **SC-004**: Al menos el 90% de los clientes de prueba califican el tono de las respuestas
  como amable y servicial en una evaluación cualitativa.
- **SC-005**: El 100% de las peticiones fuera de alcance reciben una respuesta que aclara el
  límite actual y no contiene información inventada.
- **SC-006**: El 100% de las consultas quedan registradas de forma auditable sin datos
  sensibles en claro.

## Assumptions

- La autenticación del cliente y la identidad de la conversación ya se resuelven fuera de
  esta feature (contexto de seguridad firmado existente); esta feature lo consume, no lo
  implementa.
- Existe un origen de datos de cuentas (core bancario o API equivalente) accesible para
  obtener las cuentas del cliente; su construcción no forma parte de esta feature.
- El enmascaramiento y la no exposición de datos sensibles se apoyan en el servicio de
  tokenización del proyecto, conforme a la constitución.
- El alcance de esta primera entrega es solo consulta de cuentas mediante una única tool;
  tarjetas, préstamos y movimientos quedan fuera de alcance y se abordarán en módulos
  posteriores.
- La consulta es de solo lectura: no se realizan transferencias, pagos ni modificaciones.
- El idioma de interacción por defecto es español.
