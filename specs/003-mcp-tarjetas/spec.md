# Feature Specification: Consulta de Tarjetas (MCP de Tarjetas)

**Feature Branch**: `003-mcp-tarjetas`

**Created**: 2026-11-29

**Status**: Publicado

**Input**: User description: "Agregar el MCP de tarjetas, por el momento vamos a retornar la data en claro. Ademas agrega, si el flag de compras por internet y flag de compras en el extrajento esta habilitado o desahabilitado."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar mis tarjetas (Priority: P1)

Un cliente autenticado le pide al agente conversacional información sobre sus tarjetas
(por ejemplo "¿qué tarjetas tengo?", "muéstrame mis tarjetas", "¿cuál es el límite de mi
tarjeta de crédito?"). El agente, usando una única herramienta (tool) de consulta de
tarjetas, recupera las tarjetas que pertenecen al cliente y responde con un resumen claro:
tipo de tarjeta, marca/red, moneda, estado y una referencia no sensible para identificarla,
con un tono amable y servicial.

**Why this priority**: Es el segundo producto bancario que el agente sabe consultar
(después de cuentas) y el núcleo de este módulo. Entrega valor por sí solo: el cliente puede
conocer sus tarjetas conversando con el agente. Es el MVP mínimo viable de la feature.

**Independent Test**: Se puede probar de forma independiente autenticando a un cliente de
prueba con tarjetas conocidas y verificando que, ante una petición de consulta de tarjetas,
el agente devuelve exactamente las tarjetas de ese cliente con los datos correctos y un tono
amable, sin devolver tarjetas de terceros.

**Acceptance Scenarios**:

1. **Given** un cliente autenticado con una o más tarjetas, **When** pide ver sus tarjetas,
   **Then** el agente lista cada tarjeta con tipo, marca/red, moneda, estado y una
   referencia no sensible, con un tono amable y servicial.
2. **Given** un cliente autenticado con varias tarjetas, **When** pregunta por una tarjeta
   específica (p. ej. la de crédito), **Then** el agente responde con los datos de esa
   tarjeta sin mostrar las demás innecesariamente.
3. **Given** un cliente autenticado sin ninguna tarjeta, **When** pide ver sus tarjetas,
   **Then** el agente le informa de forma cortés que no se encontraron tarjetas asociadas.
4. **Given** un cliente no autenticado o con sesión expirada, **When** pide ver sus
   tarjetas, **Then** el agente no realiza la consulta y pide autenticación con cortesía.

---

### User Story 2 - Ver el estado de compras por internet y en el extranjero (Priority: P2)

Un cliente autenticado quiere saber si sus tarjetas tienen habilitadas las compras por
internet y las compras en el extranjero (por ejemplo "¿mi tarjeta puede comprar por
internet?", "¿tengo activadas las compras en el extranjero?"). El agente devuelve, por cada
tarjeta, si el flag de compras por internet y el flag de compras en el extranjero están
**habilitados o deshabilitados**, con un tono amable y servicial.

**Why this priority**: Complementa la consulta base de tarjetas con información de control de
uso muy solicitada por los clientes, y es un paso previo natural a futuras operaciones de
activación/desactivación. Depende de poder listar las tarjetas (US1), por eso es P2.

**Independent Test**: Se puede probar autenticando a un cliente con tarjetas cuyos flags
tienen valores conocidos (algunos habilitados, otros no) y verificando que el agente reporta
correctamente el estado de ambos flags por tarjeta, sin confundir una tarjeta con otra.

**Acceptance Scenarios**:

1. **Given** una tarjeta con compras por internet habilitadas y compras en el extranjero
   deshabilitadas, **When** el cliente consulta esa tarjeta, **Then** el agente indica
   claramente "compras por internet: habilitadas" y "compras en el extranjero:
   deshabilitadas".
2. **Given** una tarjeta con ambos flags deshabilitados, **When** el cliente pregunta si
   puede comprar por internet, **Then** el agente responde que esa capacidad está
   deshabilitada en esa tarjeta.
3. **Given** un cliente con varias tarjetas, **When** pide el estado de sus flags, **Then**
   el agente reporta el estado de ambos flags para cada tarjeta sin mezclarlos entre
   tarjetas.

---

### Edge Cases

- **Cliente no autenticado o sesión expirada**: el agente no realiza la consulta y pide
  (de forma amable) autenticación antes de continuar.
- **Petición fuera de alcance** (préstamos, movimientos, transferencias, o **activar/
  desactivar** un flag): el agente aclara con cortesía que por ahora solo puede **consultar**
  información de cuentas y tarjetas (incluido el estado de los flags), y no inventa datos ni
  realiza cambios.
- **El servicio de tarjetas no responde o falla**: el agente informa que no pudo obtener la
  información en este momento e invita a reintentar, sin exponer detalles técnicos ni datos
  parciales inconsistentes.
- **Tarjeta en estado especial** (bloqueada, vencida, cancelada): el agente refleja el estado
  con claridad en lugar de presentarla como operativa.
- **Petición ambigua** ("mi plástico", "mi Visa"): el agente interpreta la intención de
  consulta de tarjetas o pide una aclaración breve y cortés.
- **Intento de consultar tarjetas de otra persona** (indica otro número, nombre o
  identificador): el agente solo devuelve tarjetas que pertenecen al cliente autenticado y
  nunca las de terceros.
- **Flag con valor desconocido o no informado por el origen**: el agente lo comunica como
  "no disponible" en lugar de asumir habilitado o deshabilitado.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El agente MUST ofrecer una herramienta (tool) de consulta de tarjetas que
  devuelva las tarjetas asociadas al cliente autenticado de la conversación.
- **FR-002**: El agente MUST devolver, por cada tarjeta, al menos: tipo de tarjeta
  (p. ej. crédito, débito), marca/red, moneda, estado y una referencia no sensible para
  identificarla ante el cliente.
- **FR-003**: El agente MUST indicar, por cada tarjeta, si el **flag de compras por
  internet** está habilitado o deshabilitado.
- **FR-004**: El agente MUST indicar, por cada tarjeta, si el **flag de compras en el
  extranjero** está habilitado o deshabilitado.
- **FR-005**: El agente MUST operar únicamente sobre las tarjetas que pertenecen al cliente
  autenticado de la conversación, y MUST NOT devolver tarjetas de otros clientes; la
  pertenencia se determina por el contexto de seguridad de la conversación, nunca por un
  identificador recibido en el mensaje.
- **FR-006**: El agente MUST exigir que el cliente esté autenticado antes de realizar la
  consulta; si no lo está, MUST solicitar autenticación con cortesía y no consultar.
- **FR-007**: El agente MUST NOT exponer identificadores sensibles en claro (número completo
  de tarjeta, identificador de cliente) en sus respuestas; MUST presentarlos de forma
  enmascarada o mediante una referencia no sensible. *(Suspendido temporalmente en esta
  iteración; ver brecha de seguridad registrada en `WARNING.MD` referida en Assumptions.)*
- **FR-008**: El agente MUST mantener un tono amable y servicial en todas sus respuestas,
  incluidas las de error y las fuera de alcance.
- **FR-009**: Cuando el cliente no tenga tarjetas, el agente MUST comunicarlo de forma
  cortés en lugar de devolver una respuesta vacía o un error.
- **FR-010**: Esta feature MUST limitarse a **consulta** (solo lectura); el agente MUST NOT
  activar, desactivar ni modificar ningún flag o atributo de una tarjeta, y ante una petición
  de ese tipo MUST aclarar su límite actual.
- **FR-011**: Ante peticiones fuera del alcance actual (préstamos, movimientos, operaciones,
  o modificación de tarjetas/flags), el agente MUST aclarar su límite actual y MUST NOT
  inventar información.
- **FR-012**: Ante un fallo del origen de datos de tarjetas, el agente MUST informar del
  problema de forma comprensible e invitar a reintentar, sin exponer detalles técnicos ni
  datos parciales.
- **FR-013**: El sistema MUST registrar cada consulta de tarjetas de forma auditable (quién
  consultó y en qué conversación) sin incluir datos sensibles en claro en el registro.
- **FR-014**: El agente MUST acceder a los datos de tarjetas únicamente a través del MCP
  Gateway (frontera de confianza), nunca de forma directa al origen de datos.

### Key Entities *(include if feature involves data)*

- **Cliente**: persona autenticada que conversa con el agente; dueña de una o más tarjetas.
  Se identifica por el contexto de seguridad de la conversación, no por datos escritos en el
  mensaje.
- **Tarjeta**: producto bancario del cliente. Atributos relevantes para esta feature: tipo
  (crédito, débito), marca/red, moneda, estado (activa, bloqueada, vencida, cancelada), una
  referencia no sensible para identificarla, y dos indicadores de control de uso: **compras
  por internet** (habilitado/deshabilitado) y **compras en el extranjero**
  (habilitado/deshabilitado).
- **Conversación**: sesión entre el cliente y el agente que acota la vigencia del contexto de
  seguridad y de las referencias a datos sensibles.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un cliente autenticado puede obtener el resumen de sus tarjetas en una sola
  petición, sin pasos manuales adicionales.
- **SC-002**: En el 100% de las consultas, las tarjetas devueltas pertenecen al cliente
  autenticado y no aparece ninguna tarjeta de terceros.
- **SC-003**: En el 100% de las tarjetas devueltas, el agente informa correctamente el estado
  (habilitado/deshabilitado) del flag de compras por internet y del flag de compras en el
  extranjero respecto al origen de datos.
- **SC-004**: El 100% de las peticiones que piden **modificar** tarjetas o flags reciben una
  respuesta que aclara que la operación está fuera de alcance y no realiza ningún cambio.
- **SC-005**: Al menos el 90% de los clientes de prueba califican el tono de las respuestas
  como amable y servicial en una evaluación cualitativa.
- **SC-006**: El 100% de las peticiones fuera de alcance reciben una respuesta que aclara el
  límite actual y no contiene información inventada.
- **SC-007**: El 100% de las consultas de tarjetas quedan registradas de forma auditable sin
  datos sensibles en claro en el registro.

## Assumptions

- **Brecha de seguridad aceptada (datos en claro)**: Por decisión explícita del usuario, esta
  iteración **no integra tokenización/enmascaramiento** y el MCP de Tarjetas devuelve los
  datos **en claro** (incluido el número de tarjeta), suspendiendo temporalmente FR-007 y el
  Principio II de la constitución. Esta brecha se registrará en `WARNING.MD` con un ID estable
  `SEC-NNN` (análoga a **SEC-001** de cuentas) durante la fase de planificación, y el uso
  queda restringido a **datos y entorno de prueba** (`MANUBANK_CORE_FAKE=true`).
- El MCP de Tarjetas es el único componente que resuelve datos sensibles de tarjetas; habla
  con el core usando el JWT del usuario (pertenencia aguas arriba) y se publica al agente solo
  a través del MCP Gateway, nunca de forma directa.
- La autenticación del cliente y la identidad de la conversación ya se resuelven fuera de esta
  feature (contexto de seguridad firmado existente, reutilizado de cuentas); esta feature lo
  consume, no lo implementa.
- Existe un origen de datos de tarjetas (core bancario o API equivalente) accesible para
  obtener las tarjetas del cliente y el estado de sus flags; su construcción no forma parte de
  esta feature (en pruebas se usa un doble en memoria).
- El alcance de esta entrega es solo **consulta** de tarjetas mediante una única tool,
  incluyendo el reporte del estado de los dos flags; **activar/desactivar** flags, préstamos y
  movimientos quedan fuera de alcance y se abordarán en módulos posteriores.
- Los dos flags son booleanos desde la perspectiva del cliente (habilitado/deshabilitado); si
  el origen no informa un valor, se refleja como "no disponible".
- El idioma de interacción por defecto es español.
