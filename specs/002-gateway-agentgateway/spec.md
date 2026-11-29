# Feature Specification: Integración vía MCP Gateway (agentgateway)

**Feature Branch**: `002-gateway-agentgateway`

**Created**: 2026-11-29

**Status**: Publicado

**Input**: User description: "la integracion con los mcp debe pasar eon agentgateway, agregarlo a docker compose."

## Clarifications

### Session 2026-11-29

- Q: ¿Cómo se debe impedir que el agente alcance el MCP de Cuentas directamente (FR-006 / SC-002)? → A: El MCP vive en una red interna que el agente no comparte; solo el gateway la alcanza. El MCP no expone puerto de host (depuración vía `docker exec`). Máximo aislamiento.
- Q: ¿Qué autenticación entre componentes debe exigir el gateway además de reenviar el JWT de usuario? (FR-004) → A: El agente presenta una credencial de aplicación al gateway (token/API key); gateway→MCP viaja por la red interna privada sin credencial adicional. Edge autenticado, interior por red.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Todo el tráfico agente→MCP cruza el gateway (Priority: P1)

Como responsable de seguridad del proyecto, quiero que el agente solo pueda alcanzar las
capacidades MCP (hoy, la consulta de cuentas) **a través del gateway**, nunca hablando
directamente con el MCP, de modo que exista un único punto de exposición y control entre
el agente y el dominio bancario (la frontera de confianza del Principio IV).

**Why this priority**: Es el núcleo de la feature y materializa un principio constitucional
hoy incumplido: en la iteración actual el agente se conecta directamente al MCP de Cuentas
y el gateway es solo un marcador de posición comentado en `docker-compose.yml`. Sin esto, no
hay frontera de confianza real. Entrega valor por sí solo: convierte el perímetro declarado
en un perímetro efectivo.

**Independent Test**: Se puede probar levantando el entorno y verificando que (a) el agente,
configurado solo con la dirección del gateway, consulta cuentas con éxito a través de él, y
(b) la misma consulta deja de funcionar si se retira el gateway, demostrando que no hay ruta
directa agente→MCP.

**Acceptance Scenarios**:

1. **Given** el entorno levantado con el gateway, agente y MCP de Cuentas, **When** un
   cliente autenticado pide ver sus cuentas, **Then** la petición del agente llega al MCP de
   Cuentas **a través del gateway** y la respuesta regresa al agente por la misma ruta.
2. **Given** el agente configurado con la dirección del gateway, **When** realiza una
   consulta, **Then** el agente **no** necesita conocer ni usar la dirección interna del MCP
   de Cuentas; su único destino MCP es el gateway.
3. **Given** el entorno levantado, **When** se intenta alcanzar el MCP de Cuentas sin pasar
   por el gateway desde el rol del agente, **Then** la ruta directa no está disponible para
   el agente (el MCP solo se expone al agente vía gateway).

---

### User Story 2 - Arranque reproducible con Docker Compose (Priority: P2)

Como desarrollador, quiero levantar el gateway junto al agente y al MCP de Cuentas con un
solo comando de Docker Compose, para reproducir el entorno completo localmente sin pasos
manuales de cableado entre componentes.

**Why this priority**: Es el requisito operativo explícito del usuario ("agregarlo a docker
compose"). Sin orquestación reproducible, la frontera de confianza no es verificable de forma
consistente entre entornos.

**Independent Test**: Ejecutar el comando de arranque de Compose y comprobar que el servicio
del gateway queda disponible y que el agente resuelve su destino MCP hacia el gateway sin
configuración manual adicional.

**Acceptance Scenarios**:

1. **Given** el repositorio recién clonado, **When** se levanta el entorno con Docker Compose,
   **Then** se inician el gateway, el agente y el MCP de Cuentas, y el agente apunta su destino
   MCP al gateway.
2. **Given** el entorno levantado, **When** el gateway aún no está listo, **Then** el agente no
   da por buena una consulta como si el MCP respondiera, sino que refleja la indisponibilidad.

---

### User Story 3 - El gateway no expone servicios internos (Priority: P2)

Como responsable de seguridad, quiero que el gateway publique únicamente las capacidades MCP
destinadas al agente y nunca los servicios internos (p. ej. el futuro servicio de
tokenización ni el core), para que ampliar el perímetro no filtre componentes que deben
permanecer privados.

**Why this priority**: Protege el principio de mínimo privilegio al introducir un nuevo
componente de red; un gateway mal acotado sería en sí mismo una brecha.

**Independent Test**: Revisar la configuración de publicación del gateway y confirmar que solo
expone las rutas/capacidades MCP previstas para el agente y ninguna ruta hacia servicios
internos.

**Acceptance Scenarios**:

1. **Given** el gateway configurado, **When** se enumeran las capacidades que publica, **Then**
   solo aparecen las MCP destinadas al agente (hoy, consulta de cuentas) y ningún servicio
   interno.

---

### Edge Cases

- **Gateway no disponible o aún no listo**: el agente informa que no pudo obtener la
  información en este momento e invita a reintentar, sin exponer detalles técnicos ni dar una
  respuesta como si el MCP hubiera contestado.
- **El gateway responde pero el MCP aguas abajo falla**: el error se propaga de forma
  controlada hasta el agente, que lo comunica con cortesía sin filtrar detalles internos.
- **Intento de usar el gateway para alcanzar un servicio no publicado** (core, tokenización):
  el gateway no enruta hacia destinos no declarados.
- **Credencial de aplicación ausente o inválida**: el gateway rechaza la petición del agente sin
  enrutarla al MCP; el agente lo trata como fallo de disponibilidad y responde con cortesía, sin
  exponer detalles técnicos ni la credencial.
- **El gateway no debe alterar el contexto de seguridad**: el JWT de usuario y la terna
  (`sub`, `azp`, `conversacionId`) deben llegar al MCP sin manipularse ni perderse al cruzar
  el gateway; la pertenencia se sigue resolviendo aguas arriba en el MCP.
- **Incorporación de nuevos MCP**: añadir un segundo MCP (p. ej. tarjetas, en un módulo
  futuro) no debe requerir que el agente conozca su dirección interna; se publica tras el
  gateway.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Toda comunicación del agente hacia cualquier capacidad MCP MUST atravesar el
  gateway; el agente MUST NOT comunicarse directamente con el MCP de Cuentas.
- **FR-002**: El agente MUST configurarse con la dirección del gateway como su único destino
  MCP y MUST NOT depender de la dirección interna de ningún MCP concreto.
- **FR-003**: El gateway MUST enrutar las peticiones MCP del agente hacia el MCP de Cuentas y
  devolver la respuesta al agente de forma transparente para la capacidad consultada.
- **FR-004**: El gateway MUST preservar sin alteración el contexto de seguridad del usuario
  (JWT y la terna `sub`/`azp`/`conversacionId`) al reenviar la petición al MCP, de modo que la
  pertenencia se siga verificando aguas arriba en el MCP.
- **FR-005**: El gateway MUST publicar únicamente las capacidades MCP destinadas al agente y
  MUST NOT exponer ni enrutar hacia servicios internos (core bancario, servicio de
  tokenización u otros no destinados al agente).
- **FR-006**: El MCP de Cuentas MUST quedar accesible para el agente solo a través del
  gateway; no debe existir una ruta de red por la que el agente lo alcance directamente. En la
  orquestación, el MCP MUST residir en una red interna que el contenedor del agente NO comparte
  (solo el gateway la alcanza) y MUST NOT exponer un puerto de host; la depuración local se hace
  vía `docker exec`.
- **FR-007**: El entorno (gateway + agente + MCP de Cuentas) MUST poder levantarse con Docker
  Compose en un solo comando, dejando el agente ya apuntando al gateway sin cableado manual
  adicional.
- **FR-008**: Ante indisponibilidad del gateway o fallo aguas abajo, el agente MUST informar
  del problema de forma comprensible e invitar a reintentar, sin exponer detalles técnicos ni
  presentar la consulta como exitosa.
- **FR-009**: La introducción del gateway MUST NOT debilitar los controles vigentes del módulo
  de cuentas (pertenencia por JWT aguas arriba, auditoría sin PII); la frontera añade control,
  no lo reemplaza.
- **FR-010**: La incorporación de una nueva capacidad MCP en el futuro MUST poder hacerse
  publicándola tras el gateway, sin que el agente deba conocer la dirección interna del nuevo
  MCP.
- **FR-011**: El agente MUST presentar al gateway una credencial de aplicación (token/API key)
  distinta e independiente del JWT de usuario; el gateway MUST rechazar las peticiones sin una
  credencial de aplicación válida. El tramo gateway→MCP MUST apoyarse en la red interna privada
  (FR-006) sin credencial de aplicación adicional en esta iteración. La credencial de aplicación
  MUST NOT sustituir ni confundirse con el JWT de usuario, que se sigue reenviando intacto
  (FR-004) y es el único portador del contexto de seguridad y la pertenencia.

### Key Entities *(include if feature involves data)*

- **Gateway (frontera de confianza)**: componente que se interpone entre el agente y los MCP;
  único punto por el que el agente alcanza las capacidades MCP. Publica solo lo destinado al
  agente y reenvía el contexto de seguridad sin alterarlo.
- **Capacidad MCP publicada**: una herramienta/servicio MCP destinado al agente (hoy, consulta
  de cuentas) que el gateway expone y enruta hacia su MCP correspondiente.
- **Servicio interno no publicado**: componente que MUST permanecer privado y fuera del
  gateway (core bancario, servicio de tokenización).
- **Contexto de seguridad**: JWT de usuario con la terna `sub`/`azp`/`conversacionId` que
  viaja desde el agente, cruza el gateway sin modificarse y es validado por el MCP.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de las consultas de cuentas que realiza el agente se cursan a través del
  gateway; ninguna alcanza el MCP por una ruta directa.
- **SC-002**: Con el gateway retirado o detenido, el 100% de los intentos de consulta del
  agente fallan de forma controlada (no hay ruta alternativa directa al MCP).
- **SC-003**: El entorno completo (gateway + agente + MCP de Cuentas) se levanta con un único
  comando de Docker Compose, sin pasos manuales de configuración entre componentes.
- **SC-004**: El gateway expone únicamente las capacidades MCP previstas para el agente; en una
  revisión de su configuración, el número de servicios internos accesibles a través de él es 0.
- **SC-005**: En el 100% de las consultas exitosas, el contexto de seguridad (JWT y terna)
  llega íntegro al MCP, de modo que la verificación de pertenencia aguas arriba sigue
  funcionando igual que antes de introducir el gateway.
- **SC-006**: Los controles previos del módulo de cuentas (pertenencia, auditoría sin PII)
  siguen pasando sus pruebas tras introducir el gateway (sin regresiones).
- **SC-007**: El 100% de las peticiones del agente al gateway sin una credencial de aplicación
  válida son rechazadas por el gateway y no alcanzan al MCP.

## Assumptions

- La implementación concreta del gateway es **agentgateway**, elegida explícitamente por el
  usuario como la pieza que materializa el MCP Gateway del Principio IV. La especificación se
  mantiene agnóstica en los criterios de éxito, pero el entregable operativo asume agentgateway
  como el servicio añadido a Docker Compose.
- En esta iteración el gateway actúa como **proxy de frontera con autenticación de borde** para
  MCP: enruta, acota la exposición y exige una credencial de aplicación al agente (FR-011), pero
  no incorpora todavía tokenización ni políticas de autorización pesadas; esas capacidades
  llegarán en módulos posteriores conforme a la entrega incremental. La credencial de aplicación
  es un secreto gestionado fuera del repositorio (coherente con la constitución).
- El contexto de seguridad del usuario (JWT y terna) ya existe y se resuelve fuera de esta
  feature; el gateway lo transporta sin modificarlo.
- La variable de entorno `MANUBANK_MCP_GATEWAY_URL` del agente pasa a apuntar al servicio del
  gateway (no al MCP de Cuentas directamente), reutilizando el punto de configuración existente.
- El alcance es la ruta agente→gateway→MCP de Cuentas; tarjetas, préstamos, movimientos y el
  servicio de tokenización quedan fuera y se abordarán en módulos posteriores.
- SEC-001 (datos de cuenta en claro hacia el LLM) permanece abierta y **no** se cierra con esta
  feature; introducir el gateway no afecta esa brecha, que depende de la tokenización futura.
  El entorno sigue siendo solo de prueba (`MANUBANK_CORE_FAKE=true`).
- El MCP de Cuentas se aísla por red del agente: reside en una red interna que solo comparte con
  el gateway y no expone puerto de host (ver FR-006). La depuración local se hace vía
  `docker exec`, no por un puerto publicado, para que el aislamiento sea real y verificable.

## Dependencies

- Módulo `001-consulta-cuentas` (Publicado): provee el MCP de Cuentas y el agente que esta
  feature reconfigura para pasar por el gateway.
- Constitución v1.0.0, Principio IV (MCP Gateway como frontera de confianza), que esta feature
  hace efectivo.
