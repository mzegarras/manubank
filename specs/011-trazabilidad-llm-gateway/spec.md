# Feature Specification: LLM Gateway y trazabilidad de punta a punta con Jaeger

**Feature Branch**: `011-trazabilidad-llm-gateway`

**Created**: 2026-11-30

**Status**: Publicado

**Input**: User description: "Trazabilidad de punta a punta de una conversación, con el tráfico del modelo pasando por el gateway. Hoy el agente llama al modelo directamente y solo el tráfico MCP pasa por agentgateway, así que no existe un lugar donde ver una conversación completa. Se quiere: (1) LLM Gateway — el agente deja de llamar al proveedor del modelo directamente y lo hace a través de agentgateway, único punto de salida; la credencial del modelo vive solo en el gateway. (2) Trazas de punta a punta — cada turno produce una única traza. (3) Trazas del gateway hacia Jaeger — un span por llamada al modelo y uno por herramienta, activadas por configuración del gateway sin código propio; el gateway continúa la traza del agente y la propaga a los MCP. (4) Jaeger en docker compose, con su UI accesible desde el host solo para pruebas."

## Clarifications

### Session 2026-11-30

- Q: ¿Cómo participa el agente en la traza del turno en este incremento (US3 mencionaba "el span del agente" pero las Assumptions dicen que no se instrumenta)? → A: El agente **solo propaga el contexto de traza** (contexto de traza por turno + `conversacionId`) hacia el gateway; **no exporta spans propios ni se conecta a Jaeger**. Se elimina la referencia a un "span del agente" en este incremento (no existe aún).
- Q: ¿Cómo se localizan en Jaeger todas las trazas de una misma conversación (FR-009 / SC-005)? → A: El gateway añade el `conversacionId` (dato no sensible) como **etiqueta/atributo** de sus spans; Jaeger permite filtrar por esa etiqueta. Nunca se usa el `sub`.
- Q: ¿Qué política de muestreo de trazas se aplica en el entorno local/de prueba? → A: **Muestreo completo** (always-on): se registran todas las trazas, de modo que cada turno aparezca siempre y los criterios de aceptación no sean intermitentes.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El modelo sale por el gateway y el agente pierde la credencial (Priority: P1)

Como responsable de seguridad del proyecto, quiero que el agente deje de llamar al proveedor
del modelo directamente y lo haga **a través del gateway**, de modo que el gateway sea el
**único punto de salida** del agente tanto para el modelo como para las herramientas, y que la
credencial del proveedor del modelo viva **solo en el gateway** y no en el agente.

**Why this priority**: Es el habilitador de todo lo demás y el núcleo de seguridad de la
feature. Hoy el agente habla directamente con el proveedor del modelo (una ruta de salida fuera
de la frontera de confianza) y custodia la credencial del proveedor. Mover el tráfico del modelo
al gateway cierra esa ruta directa, concentra el secreto en un único componente y crea el punto
donde, por fin, puede observarse una conversación completa. Entrega valor por sí solo: aunque no
hubiera trazas, el perímetro de salida del agente quedaría unificado y la credencial, contenida.

**Independent Test**: Se puede probar levantando el entorno, retirando la credencial del
proveedor del modelo del agente y comprobando que (a) el agente responde consultas con éxito
porque el modelo se alcanza a través del gateway, y (b) un intento del agente de llamar al
proveedor del modelo por una ruta directa no prospera por falta de credencial.

**Acceptance Scenarios**:

1. **Given** el entorno levantado con el gateway configurado como salida del modelo, **When** un
   cliente autenticado conversa con el agente, **Then** la llamada del agente al proveedor del
   modelo se cursa **a través del gateway** y la respuesta regresa por la misma ruta.
2. **Given** el agente **sin** la credencial del proveedor del modelo, **When** intenta llamar al
   proveedor del modelo directamente (sin pasar por el gateway), **Then** no puede completar la
   llamada porque no tiene la credencial.
3. **Given** el gateway como único punto de salida, **When** el agente realiza cualquier
   operación (modelo o herramienta), **Then** su único destino de red para ambos tipos de tráfico
   es el gateway; no conoce ni usa la dirección del proveedor del modelo ni la de ningún MCP
   interno.

---

### User Story 2 - El gateway emite trazas del modelo y de herramientas a Jaeger (Priority: P1)

Como desarrollador que depura el asistente, quiero que **agentgateway emita sus propias trazas**
hacia Jaeger para todo el tráfico que lo atraviesa —un span por cada llamada al modelo y un span
por cada llamada a una herramienta—, activadas **por configuración del gateway sin código
propio**, para disponer de un lugar donde ver qué ocurrió en un turno, con su duración y estado.

**Why this priority**: Es el entregable observable de la feature y su MVP junto con la US1. Con
solo el gateway instrumentado (el agente, los MCP y el servicio de tokenización aún sin
instrumentar) ya aparece en Jaeger lo esencial de cada turno: las llamadas al modelo y a las
herramientas.

**Independent Test**: Hacer una consulta de cuentas y comprobar en la interfaz de Jaeger que
aparecen, para ese turno, un span de la llamada al modelo y un span de la llamada a la
herramienta, cada uno con su duración y su estado (éxito/error), sin haber escrito código de
instrumentación propio del proyecto.

**Acceptance Scenarios**:

1. **Given** el gateway con el export de trazas activado por su configuración y Jaeger disponible,
   **When** un cliente pide ver sus cuentas, **Then** en Jaeger se ve, para ese turno, un span de
   la llamada al modelo y un span de la llamada a la herramienta, cada uno con duración y estado.
2. **Given** únicamente el gateway instrumentado (agente, MCP y servicio de tokenización todavía
   **sin** instrumentar), **When** se consultan las trazas, **Then** ya se observan las llamadas
   al modelo y a las herramientas sin necesidad de instrumentar el resto de componentes.
3. **Given** una pregunta que combina cuentas y tarjetas, **When** el agente invoca ambas
   herramientas, **Then** aparecen sendos spans de herramienta (una rama por capacidad) junto a
   los spans de modelo del turno.
4. **Given** una llamada a herramienta que falla aguas abajo (p. ej. cae el servicio de
   tokenización), **When** el gateway la observa, **Then** el span correspondiente queda marcado
   con estado de error y el cliente recibe la respuesta de `error_origen` habitual, sin cambiar el
   comportamiento funcional.

---

### User Story 3 - Una única traza por turno, anidada y buscable por conversación (Priority: P2)

Como desarrollador que investiga una conversación, quiero que cada turno produzca **una única
traza** en la que los spans del gateway queden **anidados dentro de la traza del turno** —entre
el agente y el MCP correspondiente, no como trazas sueltas— y que todas las trazas de una
conversación se puedan **encontrar por el identificador de la conversación**.

**Why this priority**: Es lo que convierte spans aislados en una historia legible del turno y de
la conversación. Requiere que el gateway **continúe** la traza iniciada por el agente y **propague**
el contexto hacia los MCP, de modo que, a medida que esos componentes se instrumenten, sus spans
caigan bajo la misma traza sin reabrir esta feature.

**Independent Test**: Mantener una conversación de varios turnos y comprobar en Jaeger que (a) hay
una traza por turno, (b) los spans del gateway aparecen dentro de la traza del turno —no como
trazas independientes— y (c) todas las trazas de la conversación se recuperan buscando por el
identificador de la conversación.

**Acceptance Scenarios**:

1. **Given** un turno de conversación, **When** se consulta Jaeger, **Then** los spans del gateway
   (modelo y herramientas) aparecen **dentro** de la traza del turno —bajo el contexto de traza
   que propaga el agente y por encima del punto de entrada al MCP correspondiente— y **no** como
   trazas separadas. (En este incremento el agente no emite un span propio; solo propaga el
   contexto.)
2. **Given** una conversación de varios turnos, **When** se busca en Jaeger por la etiqueta del
   `conversacionId`, **Then** se recuperan todas las trazas de esa conversación, una por turno.
3. **Given** el gateway, **When** reenvía una petición de herramienta a un MCP, **Then** propaga el
   contexto de traza hacia ese MCP, de modo que un span emitido aguas abajo (hoy o en el futuro)
   quede dentro de la misma traza del turno y no inicie una traza nueva.

---

### User Story 4 - Jaeger en Docker Compose sin romper el aislamiento (Priority: P2)

Como desarrollador, quiero **Jaeger como servicio de Docker Compose** del entorno local para
recibir y consultar las trazas, con su interfaz accesible **desde el host solo para pruebas**, y
que añadirlo **no debilite** el aislamiento de redes vigente ni el funcionamiento del sistema
cuando Jaeger esté apagado.

**Why this priority**: Hace reproducible y verificable todo lo anterior en local, pero es
subordinado a que exista algo que trazar (US1/US2). El aislamiento de redes es un control vigente
que esta pieza no debe erosionar.

**Independent Test**: Levantar el entorno con Compose, abrir la interfaz de Jaeger desde el host,
apagar Jaeger y comprobar que las consultas del agente siguen funcionando, y verificar que añadir
Jaeger no abre una ruta por la que el agente alcance los MCP, el servicio de tokenización o el
almacén.

**Acceptance Scenarios**:

1. **Given** el repositorio, **When** se levanta el entorno con Docker Compose, **Then** Jaeger se
   inicia como un servicio más y su interfaz de consulta es accesible desde el host para pruebas.
2. **Given** Jaeger **apagado o sin configurar**, **When** un cliente conversa con el agente,
   **Then** el agente, el gateway, los MCP y el servicio de tokenización funcionan igual y ninguna
   consulta falla por la ausencia de Jaeger.
3. **Given** el entorno con Jaeger añadido, **When** se revisan las rutas de red, **Then** el
   agente sigue **sin** poder alcanzar los MCP, el servicio de tokenización ni el almacén
   directamente; el aislamiento entre las redes de borde, interna y del vault se mantiene.
4. **Given** el entorno, **When** se enumeran las capacidades publicadas por el gateway, **Then**
   el servicio de tokenización sigue **sin** estar publicado (no es target del gateway).

---

### Edge Cases

- **Jaeger caído durante un turno**: el gateway no debe bloquear ni fallar la conversación por no
  poder exportar trazas; el turno se resuelve con normalidad y, a lo sumo, se pierden trazas de ese
  intervalo.
- **El agente arranca antes que el gateway**: se comporta como hasta ahora (indisponibilidad →
  `error_origen`), sin dar por buena una respuesta del modelo o del MCP.
- **Fallo aguas abajo en un turno trazado** (p. ej. tokenización): el span afectado queda con
  estado de error y el cliente recibe la respuesta de `error_origen` habitual; la traza refleja el
  fallo sin exponer detalles técnicos al cliente.
- **Dato sensible que podría colarse en un atributo de span** (número de cuenta/tarjeta, `id_ref`,
  `sub`, glosa, token, cabecera de autenticación): no debe aparecer en ninguna traza; solo se
  capturan metadatos no sensibles.
- **Volumen de contenido**: el cuerpo de los mensajes del modelo y de los resultados de las
  herramientas no se captura; solo metadatos (modelo, tokens consumidos, herramienta, duración,
  estado).
- **Varias herramientas en un mismo turno** (cuentas + tarjetas): ambas ramas conviven bajo la
  misma traza del turno, cada una con su span.

## Requirements *(mandatory)*

### Functional Requirements

**LLM Gateway (salida del modelo por el gateway)**

- **FR-001**: El agente MUST dejar de invocar al proveedor del modelo directamente; todo su
  tráfico hacia el modelo MUST atravesar el gateway, que pasa a ser el **único punto de salida**
  del agente tanto para el modelo como para las herramientas MCP.
- **FR-002**: La credencial del proveedor del modelo MUST residir **únicamente en el gateway**; el
  agente MUST NOT disponer de ella en su configuración ni en su entorno.
- **FR-003**: Sin la credencial del proveedor del modelo, el agente MUST NOT poder completar una
  llamada al modelo por una ruta directa al proveedor; la única ruta con éxito es a través del
  gateway.
- **FR-004**: La introducción de la salida del modelo por el gateway MUST NOT debilitar los
  controles vigentes de la frontera (credencial de aplicación del agente en el borde, aislamiento
  de red hacia los MCP, pertenencia por JWT aguas arriba y auditoría sin PII).

**Trazas del gateway**

- **FR-005**: El gateway MUST emitir trazas de todo el tráfico que lo atraviesa: **un span por
  cada llamada al modelo** y **un span por cada llamada a una herramienta**, cada uno con su
  duración y su estado (éxito/error).
- **FR-006**: La emisión de trazas del gateway MUST activarse **por configuración del gateway**,
  sin requerir código de instrumentación propio del proyecto.
- **FR-007**: El gateway MUST **continuar la traza iniciada por el agente** (no abrir una traza
  nueva por su cuenta) y MUST **propagar el contexto de traza hacia los MCP** aguas abajo, de modo
  que sus spans y los que esos componentes emitan queden dentro de la traza del turno.
- **FR-007a**: El agente MUST aportar el contexto de traza del turno (incluido el `conversacionId`)
  al salir hacia el gateway, pero en este incremento MUST NOT exportar spans propios ni establecer
  conexión de red con Jaeger (solo propaga contexto; refuerza el aislamiento de FR-013).

**Una traza por turno, de punta a punta**

- **FR-008**: Cada turno de la conversación MUST corresponder a **una única traza**; los spans del
  gateway (modelo y herramientas) MUST aparecer **dentro** de la traza del turno —bajo el contexto
  propagado por el agente y por encima de la entrada al MCP correspondiente— y MUST NOT presentarse
  como trazas independientes.
- **FR-009**: Todas las trazas de una misma conversación MUST poder **localizarse por el
  identificador de la conversación**. El gateway MUST adjuntar el `conversacionId` como
  **etiqueta/atributo no sensible** de sus spans, de modo que Jaeger permita **filtrar por esa
  etiqueta**; MUST NOT usarse el `sub` para este fin (ver FR-019).
- **FR-010**: Una pregunta que combine cuentas y tarjetas MUST mostrar **ambas ramas** (ambas
  herramientas) bajo la **misma** traza del turno.
- **FR-011**: Ante el fallo de un componente aguas abajo observado por el gateway (p. ej. el
  servicio de tokenización), el span correspondiente MUST quedar marcado con **estado de error** y
  el cliente MUST recibir la respuesta de `error_origen` habitual, sin cambiar el comportamiento
  funcional.

**Jaeger en el entorno local**

- **FR-012**: El entorno local MUST incluir **Jaeger** como servicio de Docker Compose para
  recibir y consultar trazas; su interfaz de consulta MUST ser accesible desde el host **solo para
  pruebas**.
- **FR-013**: Añadir Jaeger MUST NOT abrir una ruta por la que el agente alcance los MCP, el
  servicio de tokenización o el almacén; el **aislamiento** entre las redes de borde, interna y del
  vault MUST mantenerse.
- **FR-014**: El servicio de tokenización MUST seguir **sin publicarse** en el gateway tras esta
  feature (no se convierte en target del gateway).

**Degradación y no regresión**

- **FR-015**: Con Jaeger **apagado o sin configurar**, el agente, el gateway, los MCP y el servicio
  de tokenización MUST seguir funcionando y **ninguna consulta** MUST fallar por la ausencia de
  Jaeger.
- **FR-016**: Las pruebas existentes MUST seguir ejecutándose **sin red y sin Jaeger**, sin
  regresiones.

**Minimización de datos en las trazas**

- **FR-017**: Ninguna traza —**incluidas las que emite el gateway**— MUST contener números de
  cuenta o de tarjeta, `id_ref`, el identificador del cliente (`sub`), glosas, tokens ni cabeceras
  de autenticación.
- **FR-018**: Las trazas MUST capturar **únicamente metadatos** (modelo, tokens consumidos,
  herramienta, duración, estado) y MUST NOT capturar el **contenido** de los mensajes del modelo ni
  de los resultados de las herramientas.
- **FR-019**: El identificador de la conversación usado para buscar trazas (FR-009) MUST ser el
  identificador de conversación (no sensible), nunca el identificador del cliente (`sub`), coherente
  con la auditoría sin PII.

**Muestreo de trazas**

- **FR-020**: En el entorno local/de prueba, el muestreo de trazas MUST ser **completo**
  (always-on): toda traza de un turno se registra, de modo que cada turno aparezca siempre en
  Jaeger y los criterios de aceptación no dependan de un muestreo parcial.

### Key Entities *(include if feature involves data)*

- **LLM Gateway (salida del modelo)**: el gateway actuando como único punto de salida del agente
  hacia el proveedor del modelo; custodio exclusivo de la credencial del proveedor. Es la misma
  pieza que ya enruta el tráfico MCP.
- **Traza del turno**: conjunto de spans producidos por un único turno de conversación; buscable
  por el identificador de la conversación; no contiene PII.
- **Span de llamada al modelo**: un span por cada invocación al proveedor del modelo, con
  metadatos no sensibles (modelo, tokens consumidos, duración, estado).
- **Span de llamada a herramienta**: un span por cada invocación a una herramienta MCP, con
  metadatos no sensibles (nombre de la herramienta, duración, estado).
- **Contexto de traza**: identidad de la traza del turno más el identificador de conversación, que
  el agente inicia, el gateway continúa y propaga hacia los MCP.
- **Jaeger (backend de trazas)**: servicio local que recibe y permite consultar las trazas; su
  interfaz es accesible desde el host solo para pruebas.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de las llamadas del agente al modelo se cursan a través del gateway; 0
  alcanzan al proveedor del modelo por una ruta directa.
- **SC-002**: Retirada la credencial del proveedor del modelo del agente, el 100% de los intentos
  del agente de llamar al proveedor directamente fallan, mientras que las consultas a través del
  gateway siguen funcionando.
- **SC-003**: En Jaeger, una consulta de cuentas produce **1 sola traza** del turno que incluye, al
  menos, el span de la llamada al modelo y el span de la llamada a la herramienta, cada uno con
  duración y estado.
- **SC-004**: En el 100% de los turnos observados, los spans del gateway aparecen **anidados**
  dentro de la traza del turno y no como trazas independientes.
- **SC-005**: En una conversación de varios turnos, el 100% de las trazas (una por turno) se
  recuperan filtrando en Jaeger por la etiqueta del `conversacionId`.
- **SC-006**: Una pregunta combinada de cuentas y tarjetas produce **1 traza** con **ambas** ramas
  de herramienta.
- **SC-007**: Ante un fallo del servicio de tokenización, el span afectado figura con **estado de
  error** y el cliente recibe la respuesta de `error_origen` (sin cambio de comportamiento
  funcional).
- **SC-008**: Con Jaeger detenido, el 100% de las consultas del agente se resuelven igual que con
  Jaeger encendido (0 fallos atribuibles a su ausencia).
- **SC-009**: La suite de pruebas existente pasa **sin red y sin Jaeger** (0 regresiones).
- **SC-010**: En la inspección de cualquier traza hay **0** ocurrencias de número de cuenta o
  tarjeta, `id_ref`, `sub` en claro, glosa, token o cabecera de autenticación, y **0** cuerpos de
  mensajes del modelo o de resultados de herramientas.
- **SC-011**: Tras añadir Jaeger, el número de servicios internos (MCP, tokenización, almacén)
  alcanzables **directamente** por el agente sigue siendo **0**, y el número de servicios internos
  publicados por el gateway sigue siendo **0**.

## Assumptions

- **Implementación del gateway**: la pieza que materializa el gateway sigue siendo **agentgateway**
  (feature 002), que ya enruta el tráfico MCP; esta feature añade a ese mismo componente el rol de
  salida del modelo ("LLM Gateway") y la emisión de trazas, activada por su configuración.
- **Alcance de la instrumentación en este incremento**: en esta feature **solo el gateway** emite
  spans (modelo y herramientas). El agente, los MCP, el core, el servicio de tokenización y el
  almacén **aún no se instrumentan**; sus spans no aparecen todavía. Lo que sí se entrega es la
  **continuación y propagación del contexto de traza** (FR-007/FR-008), de modo que, cuando esos
  componentes se instrumenten en features posteriores, sus spans caigan bajo la misma traza del
  turno sin reabrir esta feature. La visión de "una sola traza que muestra también el MCP, el core,
  el servicio de tokenización y el almacén" es el **estado objetivo** que se completa de forma
  aditiva a medida que cada componente se instrumenta.
- **Traza iniciada por el agente**: para que el gateway "continúe la traza del agente" y los spans
  sean buscables por conversación, el agente aporta el **contexto de traza del turno** (incluido el
  `conversacionId`) al salir hacia el gateway. Esto es **propagación de contexto**, no emisión de
  spans propios del agente: en este incremento el agente **no exporta spans a Jaeger ni se conecta
  a Jaeger** (FR-007a), por lo que no aparece un "span del agente" todavía; el gateway es el único
  emisor y adjunta el `conversacionId` como etiqueta para la búsqueda (FR-009).
- **Identificador de conversación**: es el `conversacionId` de la terna de seguridad
  (`sub`/`azp`/`conversacionId`), dato **no sensible**; nunca se usa el `sub` para buscar trazas
  (coherente con el Principio XI — auditoría sin PII).
- **Protocolo de trazas**: la emisión y recepción de trazas usa un mecanismo estándar de trazas
  distribuidas y propagación de contexto; el detalle concreto (formato de export, cabeceras de
  propagación) se fija en el plan. La restricción vinculante es el comportamiento observable y la
  minimización de datos, no la tecnología.
- **Credencial del proveedor del modelo**: es un secreto gestionado fuera del repositorio
  (variable de entorno del gateway), análogo a la credencial de aplicación del borde de 002. El
  agente deja de leer `ANTHROPIC_API_KEY` para el tráfico del modelo; esa credencial pasa a
  configurarse en el gateway.
- **Entorno de prueba**: se mantiene `MANUBANK_CORE_FAKE=true` y el modo de tokenización usado en
  Docker; esta feature no cambia el comportamiento funcional de cuentas, tarjetas ni movimientos.
- **Interfaz de Jaeger**: se expone al host **solo para pruebas locales**, al igual que la consola
  de admin del gateway; no es un control de producción y no lleva autenticación en este entorno.

## Security considerations

Siguiendo el objetivo rector del proyecto (identificar brechas, no ocultarlas), se anticipan
consideraciones a resolver/registrar en el `plan.md` y, si procede, en `WARNING.MD` con su `SEC-NNN`:

- **Trazas como nueva superficie de fuga (clase T7)**: una traza mal instrumentada podría filtrar
  PII (números, `id_ref`, `sub`, glosas) o secretos (tokens, cabeceras de autenticación). FR-017/
  FR-018/FR-019 lo acotan a metadatos no sensibles; debe verificarse con una prueba que inspeccione
  los atributos de span exportados.
- **Custodia de la credencial del modelo**: concentrar la credencial del proveedor del modelo en el
  gateway **reduce** su exposición (sale del agente) pero convierte al gateway en el componente a
  proteger para esa salida a Internet; el gateway pasa a ser el único egress del agente hacia el
  proveedor.
- **Aislamiento de redes**: añadir Jaeger no debe crear una ruta del agente hacia los MCP, el vault
  o el almacén (FR-013); el destino de export de trazas de cada componente debe ubicarse sin
  perforar las redes `manubank-borde`/`manubank-interna`/`manubank-vault` (Principio X).
- **Tokenización fuera del gateway**: FR-014 reafirma el Principio X; el servicio de tokenización no
  se publica como target del gateway por añadir trazabilidad.
- **Interfaz de Jaeger sin autenticación**: expuesta al host solo para pruebas (como la consola de
  admin del gateway, ya advertida en `docker-compose.yml`); no apta para producción tal cual.

Esta feature **no cierra** SEC-004 (datos de movimientos en claro) ni altera SEC-002/SEC-005
(tramos entre componentes sin token de aplicación verificado); las deja en su estado actual.

## Dependencies

- **`002-gateway-agentgateway`** (Publicado): provee agentgateway como frontera de confianza y el
  patrón de redes/credencial de aplicación que esta feature extiende al tráfico del modelo.
- **`008-tokenizacion-pii`** (Publicado): define el servicio de tokenización y la red privada
  `manubank-vault` cuyo aislamiento esta feature debe preservar (FR-013/FR-014).
- **`006-asistente-base`** / `src/agent/`: el agente que hoy llama al proveedor del modelo
  directamente (`ChatAnthropic`) y que esta feature reconfigura para salir por el gateway.
- **Constitución v1.1.0**, Principios X (frontera de confianza del Gateway) y XI (auditoría sin
  PII), que esta feature respeta al no publicar servicios internos y al mantener las trazas sin PII.
