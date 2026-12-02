# Feature Specification: Agente ↔ Gateway: cliente singleton, opacidad de JWT y resiliencia

**Feature Branch**: `014-agente-gateway-resiliente`

**Created**: 2026-12-02

**Status**: Publicado

**Input**: User description: "Conectar un agente conversacional (LangChain/LangGraph) a un MCP Gateway que consolida 3 servidores MCP internos bajo un único endpoint /mcp, garantizando: reutilización de infraestructura (una única instancia del cliente MCP y del grafo del agente por ciclo de vida de la aplicación, evitando handshakes repetidos), aislamiento de credenciales / Zero-Trust LLM (propagación de un JWT único por usuario hacia el Gateway sin que el modelo tenga visibilidad del token) y resiliencia ante fallos transitorios de red o del Gateway."

## Aclaraciones

- **Alcance de runtime** (2026-12-02): la feature entrega una **capa reutilizable** que
  construye el cliente MCP y el grafo del agente **una sola vez por ciclo de vida del proceso**
  y los reutiliza entre turnos/peticiones, propagando el JWT por-petición y reintentando ante
  fallos transitorios. Se **demuestra en el REPL actual** y queda **lista para montarse en un
  servicio de larga vida** más adelante; **no** se construye un servicio HTTP multiusuario en
  esta feature.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Reutilización de infraestructura entre peticiones (Priority: P1)

Como cliente del banco que mantiene una conversación con ManuBank, cada consulta que hago
(«mis cuentas», luego «mis movimientos de octubre», luego «mis tarjetas») debe resolverse sin
que el sistema vuelva a negociar la conexión con el Gateway desde cero cada vez. El cliente
hacia el Gateway y el grafo del agente se preparan una sola vez al arrancar el proceso y se
reutilizan en todas mis consultas siguientes.

**Why this priority**: Es el objetivo rector («reutilización de infraestructura»). Hoy se abre
y cierra una sesión MCP por cada llamada a herramienta, lo que repite el handshake de
descubrimiento una y otra vez; eliminarlo reduce latencia y carga y es prerrequisito de las
demás historias (la conexión reutilizada es la que luego hay que hacer resiliente).

**Independent Test**: Arrancar el agente, emitir dos consultas sucesivas en la misma sesión y
verificar que la segunda **no** dispara una nueva inicialización/descubrimiento de
herramientas (cero handshakes adicionales tras el primero).

**Acceptance Scenarios**:

1. **Given** un proceso del agente recién arrancado, **When** el cliente realiza su primera
   consulta, **Then** el cliente MCP y el grafo del agente se inicializan exactamente una vez y
   las herramientas de los MCP quedan disponibles.
2. **Given** un proceso ya inicializado que ya respondió una consulta, **When** llega una
   segunda consulta, **Then** se reutiliza la conexión y el grafo existentes **sin** repetir el
   handshake de inicialización ni el descubrimiento de herramientas.

---

### User Story 2 - Aislamiento de credenciales ante el modelo (Zero-Trust LLM) (Priority: P1)

Como responsable de seguridad, exijo que el identificador de identidad del usuario (su JWT)
llegue al Gateway en **cada** invocación de herramienta, pero que el modelo de lenguaje nunca
lo vea ni pueda manipularlo: no debe aparecer en el prompt, en el historial de la conversación,
en el estado interno del agente ni como parámetro de ninguna herramienta.

**Why this priority**: Es un control de seguridad central del proyecto (frontera de confianza,
identidad desde la sesión). Una fuga del token al contexto del modelo lo convierte en superficie
de suplantación o exfiltración vía prompt injection.

**Independent Test**: Inspeccionar el system prompt, el historial, el estado del grafo y los
esquemas JSON de todas las herramientas → el JWT **no** aparece en ninguno; inspeccionar la
llamada saliente al Gateway → lleva la cabecera `Authorization: Bearer <jwt>` del usuario que
originó la petición.

**Acceptance Scenarios**:

1. **Given** una petición de un usuario identificado, **When** el agente invoca una herramienta
   hacia el Gateway, **Then** la llamada incluye `Authorization: Bearer <jwt>` correspondiente a
   ese usuario.
2. **Given** cualquier estado del agente durante la conversación, **When** se inspeccionan
   prompt, historial, estado del grafo y esquemas de herramientas, **Then** el JWT no está
   presente en ninguno de ellos.

---

### User Story 3 - Resiliencia ante microcortes del Gateway (Priority: P2)

Como cliente del banco, si en el instante de mi consulta hay un microcorte de red o el Gateway
se está reiniciando, el sistema debe reintentar automáticamente antes de darme un error, de modo
que mi consulta se resuelva igual sin que yo tenga que repetirla.

**Why this priority**: Mejora la disponibilidad percibida, pero depende de la conexión
reutilizada (P1) y no es prerrequisito de la opacidad del token; por eso P2.

**Independent Test**: Inyectar un fallo transitorio (502/503/504, fallo de conexión o timeout
de lectura) que se recupere dentro de los reintentos y verificar que la operación finalmente
tiene éxito; inyectar un fallo persistente y verificar que se devuelve un error controlado tras
agotar los reintentos, sin colgarse.

**Acceptance Scenarios**:

1. **Given** una invocación de herramienta que recibe un error transitorio (502, 503, 504,
   error de conexión o timeout de lectura), **When** el fallo se resuelve dentro de los 3
   reintentos, **Then** la operación se completa con éxito sin intervención del usuario.
2. **Given** un fallo transitorio que persiste más allá de los reintentos, **When** se agotan
   los 3 reintentos, **Then** el sistema devuelve un resultado de error controlado (estado
   `error_origen`) sin exponer detalles técnicos del origen.
3. **Given** un error **no** transitorio (p. ej. 4xx de autorización o validación), **When**
   ocurre, **Then** el sistema **no** reintenta y propaga el resultado de inmediato.

---

### User Story 4 - Descubrimiento multi-MCP en una sola inicialización (Priority: P2)

Como operador del sistema, al arrancar el agente las herramientas de los 3 MCP consolidados por
el Gateway (cuentas, tarjetas, reclamos) deben descubrirse y quedar disponibles en una única
inicialización, no con una negociación separada por servidor.

**Why this priority**: Consolida la reutilización de infraestructura y simplifica el arranque;
es valioso pero subordinado a que el singleton exista (P1).

**Independent Test**: Arrancar el agente con los 3 targets publicados en el Gateway y verificar
que, tras una sola inicialización, las herramientas de las 3 capacidades están registradas y
utilizables.

**Acceptance Scenarios**:

1. **Given** un Gateway que publica 3 MCP, **When** el agente se inicializa, **Then** una única
   llamada de descubrimiento mapea las herramientas de los 3 servidores.
2. **Given** la inicialización completa, **When** el modelo elige una herramienta de cualquiera
   de las 3 capacidades, **Then** está disponible sin un handshake adicional.

---

### Edge Cases

- **Gateway caído en el arranque**: la inicialización falla rápido y de forma observable (sin
  modo degradado silencioso ni caché parcial), coherente con el comportamiento «fail-fast» ya
  adoptado para el descubrimiento de herramientas.
- **Reintentos agotados**: el sistema devuelve `error_origen` controlado y no se queda colgado.
- **Error no transitorio durante una operación**: 4xx (autorización/validación) no se reintenta.
- **Reintento de una operación de escritura (reclamos)**: un reintento tras un corte no debe
  crear efectos duplicados; la operación con efecto es idempotente por su clave de confirmación.
- **JWT expirado o inválido a mitad de sesión**: se traduce al estado controlado correspondiente
  (`no_autenticado`), sin reintentar como si fuera transitorio.
- **Reutilización entre peticiones de distinto usuario**: si en un runtime futuro el singleton
  atiende a más de un usuario, el JWT de una petición no debe filtrarse a otra; el token siempre
  se liga por-petición, nunca se almacena como estado compartido.
- **Sesión del Gateway invalidada tras un reinicio**: el cliente reutilizado detecta la sesión
  caída y la restablece (reconexión) en lugar de fallar indefinidamente.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema MUST inicializar el cliente hacia el Gateway y el grafo del agente
  **una sola vez** por ciclo de vida del proceso y reutilizarlos en todas las peticiones y
  turnos siguientes.
- **FR-002**: El descubrimiento y mapeo de las herramientas de los 3 MCP MUST ocurrir en una
  **única inicialización**, no con un handshake por servidor ni por invocación de herramienta.
- **FR-003**: Las invocaciones de herramienta sucesivas MUST reutilizar la conexión/sesión ya
  establecida sin repetir el handshake de inicialización.
- **FR-004**: Cada invocación de herramienta hacia el Gateway MUST incluir la cabecera
  `Authorization: Bearer <jwt>` con el JWT del usuario que originó la petición.
- **FR-005**: El JWT MUST NOT aparecer en el system prompt, el historial de mensajes, el estado
  del grafo del agente, ni en el esquema JSON de ninguna herramienta visible al modelo.
- **FR-006**: Ante errores transitorios (`502`, `503`, `504`, error de conexión, timeout de
  lectura) el sistema MUST reintentar hasta 3 veces antes de fallar.
- **FR-007**: Los errores **no** transitorios (p. ej. 4xx de autorización o validación) MUST NOT
  reintentarse; se propagan de inmediato.
- **FR-008**: Agotados los reintentos, el sistema MUST devolver un resultado de error controlado
  con la forma `{estado, mensaje, datos}` (estado `error_origen`), sin exponer detalles técnicos
  del origen ni bloquearse.
- **FR-009**: Los reintentos de operaciones con efecto (escritura) MUST NOT producir efectos
  duplicados (idempotencia; coherente con la clave de confirmación de las operaciones de
  escritura ya existentes).
- **FR-010**: Si el Gateway no está disponible durante la inicialización, el sistema MUST fallar
  rápido y de forma observable, sin modo degradado silencioso.
- **FR-011**: El cliente reutilizable MUST ligar el JWT por-petición; si el singleton se
  reutiliza entre peticiones, el JWT de una petición MUST NOT filtrarse a otra.
- **FR-012**: El comportamiento observable de las herramientas (forma `{estado, mensaje, datos}`
  y la opacidad del JWT) MUST preservarse sin regresión respecto del comportamiento actual.
- **FR-013**: El número máximo de reintentos y la condición de «error transitorio» SHOULD ser
  configurables, con un valor por defecto de 3 reintentos.

### Key Entities *(include if data involved)*

- **Cliente MCP compartido (singleton)**: la conexión/sesión reutilizable hacia el Gateway y el
  catálogo de herramientas descubierto una sola vez; se construye al arranque y vive durante el
  proceso.
- **Contexto de petición**: la identidad del usuario (JWT) y el `conversacionId` asociados a una
  petición concreta; se ligan por-petición a la invocación, nunca se exponen al modelo.
- **Política de reintentos**: el conjunto de condiciones consideradas transitorias y el número
  máximo de intentos; gobierna qué fallos se reintentan y cuántas veces.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Tras la primera consulta, una segunda consulta en la misma sesión genera **cero**
  handshakes de inicialización/descubrimiento adicionales.
- **SC-002**: El 100% de las llamadas al Gateway incluyen el JWT del usuario originador, y el 0%
  de los artefactos visibles al modelo (prompt, historial, estado, esquemas de herramientas)
  contienen el JWT.
- **SC-003**: Ante un fallo transitorio que se recupera dentro de 3 reintentos, la operación del
  usuario se completa con éxito **sin** que el usuario la repita.
- **SC-004**: Las 3 capacidades (cuentas, tarjetas, reclamos) quedan disponibles tras una única
  inicialización del agente.
- **SC-005**: Un reintento de una operación de escritura (p. ej. presentar un reclamo) no crea un
  registro duplicado (se obtiene el mismo folio).
- **SC-006**: El inicio de cada consulta sucesiva es perceptiblemente más rápido que en el
  comportamiento de base, al no repetir el handshake con el Gateway.
- **SC-007**: Un fallo persistente del Gateway termina en un error controlado y comprensible
  tras los reintentos, nunca en un cuelgue indefinido.

## Assumptions

- Los «3 MCP» consolidados por el Gateway son exactamente los targets ya publicados hoy:
  cuentas, tarjetas y reclamos. Añadir más targets en el futuro no cambia el contrato de esta
  feature.
- **Resuelto en `/speckit-plan`**: se adopta el **patrón `MultiServerMCPClient`** pero mediante un
  **bridge nativo sobre `mcp` 2.x** (`GatewayMcpBridge`) que **reemplaza** `McpGatewayHttp`, **no**
  la librería `langchain-mcp-adapters` (que fija `mcp<2.0.0` y degradaría la plataforma —
  verificado). El bridge vive detrás del Protocolo `ClienteMcp`, así que se preservan los Principios
  II/III/IV/VII. El spec solo fija el comportamiento observable; el detalle está en `plan.md`/`research.md`.
- El runtime objetivo de esta feature es el **proceso del agente** (CLI de un disparo y REPL
  interactivo). No se construye un servicio HTTP multiusuario; la capa queda diseñada para poder
  montarse en uno más adelante (de ahí FR-011).
- «Hasta 3 veces» se interpreta como hasta **3 reintentos** adicionales tras el intento inicial,
  con una espera creciente (backoff) razonable entre intentos; el detalle del backoff se decide
  en el plan.
- Se mantiene el entorno de prueba vigente (JWT sin verificación criptográfica de firma entre
  componentes, brechas SEC-002/SEC-005 ya documentadas); esta feature **no** las cierra ni las
  agrava, solo preserva la opacidad del JWT ante el modelo.
- La idempotencia de escritura se apoya en el mecanismo de confirmación ya existente para las
  operaciones con efecto (la clave de confirmación actúa como clave de idempotencia).

## Dependencies

- Depende del MCP Gateway (agentgateway) multi-target ya existente y del catálogo de
  herramientas expuesto vía `tools/list`.
- Depende de que las 3 capacidades (cuentas, tarjetas, reclamos) estén publicadas como targets
  del Gateway.
- Preserva los controles transversales vigentes: forma de resultado `{estado, mensaje, datos}`,
  identidad desde la sesión (JWT ligado en el borde de la herramienta), auditoría sin PII y
  confirmación/idempotencia de operaciones con efecto.
