# Feature Specification: Retiro del step-up de pago por Device Flow + node-oidc-provider (sin referencia)

**Feature Branch**: `029-retiro-device-flow-oidc`

**Created**: 2026-12-08

**Status**: Publicado

**Input**: User description: "elimina el device flow y node-oidc-provider, no quiero referencia de ellos"

## Contexto y problema

La autorización fuerte del pago se construyó sobre un **Device Authorization Grant** (RFC 8628) contra un
**authorization server dedicado del borde** `pago-stepup-as` basado en **node-oidc-provider** (features `019`,
`024`, `025`). Ese camino **nunca se cerró end-to-end en vivo**: fue frágil (hubo que interceptar su endpoint y
correlacionar a mano), el handshake final no llegó a completarse, el intento de moverlo al proveedor de
identidad (`026`) se revirtió, y la feature que buscaba reemplazarlo reutilizando el mismo AS node (`028`) se
descartó. Hoy el código del AS **ni siquiera está en el árbol** (se borró), pero el `docker-compose.yml`, el
realm de Keycloak, la config y el código del MCP/agente **siguen cableados** a él y al flujo de dispositivo.

Esto deja **scaffold muerto y referencias colgantes** a un mecanismo que no funciona: el servicio
`pago-stepup-as` referenciado pero inexistente, un cliente `AutorizacionStepUpHttp` de device-grant, una
interacción de URL en el agente, estados de pago que solo existen por el step-up, un cliente `stepup-as` en el
realm y variables `MANUBANK_PAGO_AS_*`.

Esta feature **retira todo ese camino por completo**, sin dejar **ninguna referencia** en código, configuración
ni documentación activa. La **consecuencia deliberada y aceptada**: la capacidad de pago pierde su autorización
fuerte out-of-band. Es una **regresión de seguridad** que —coherente con el objetivo rector del proyecto (no
ocultar brechas)— se **registra explícitamente** en `WARNING.MD` en vez de disimularse con un mecanismo a medias.

## Clarifications

### Session 2026-12-08

- Q: Al quitar device flow + node-oidc-provider, ¿qué pasa con la autorización fuerte del pago (binding
  SEC-015, identidad `025`, reserva/captura SEC-016)? → A: **Retirar el step-up por completo**. `preparar_pago`
  → `confirmar_pago` **captura directo** (validando pertenencia y fondos, que ya hace el core) **sin aprobación
  out-of-band**. Reabre/regresa SEC-013/015/016/018; se registra un `SEC-NNN` nuevo documentando la regresión.
- Q: Alcance del "no quiero referencia": ¿qué hago con los specs y docs históricos? → A: **Purgar
  código/config/docs activos** (src/, `docker-compose.yml`, `keycloak/realms`, `.env.example`, `README.md`,
  `CLAUDE.md`, `WARNING.MD`) y **conservar los specs históricos** `019`/`024`/`025` como registro (marcados
  **Retirado**). La convención del repo es que los specs son historia.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El árbol queda limpio: cero referencias al device flow y al AS node (Priority: P1)

Un mantenedor revisa el repositorio tras el cambio y **no encuentra ninguna referencia** al Device
Authorization Grant ni a node-oidc-provider / `pago-stepup-as` en el código, la configuración ni la
documentación activa. El stack se levanta **sin** el servicio del authorization server y sin variables
colgantes, y la suite de pruebas pasa.

**Why this priority**: Es el objetivo central y literal del pedido ("no quiero referencia de ellos"). Entrega
el valor por sí sola: elimina scaffold muerto y un servicio referenciado pero inexistente que impide levantar
el stack de forma limpia.

**Independent Test**: Buscar en el árbol (fuera de `specs/` históricos) los términos del mecanismo retirado
(device grant, `oidc-provider`, `pago-stepup-as`, `AutorizacionStepUp`, `stepup-as`, `PAGO_AS`) y verificar
**cero coincidencias**; levantar el stack y confirmar que arranca sin el servicio AS; correr la suite.

**Acceptance Scenarios**:

1. **Given** el repositorio tras el cambio, **When** se busca cualquiera de los términos del mecanismo
   retirado en código/config/docs activos, **Then** no hay coincidencias (solo pueden aparecer en `specs/`
   históricos marcados *Retirado*).
2. **Given** el `docker-compose.yml`, **When** se levanta el stack, **Then** no existe el servicio del
   authorization server, ningún servicio depende de él y `mcp-cuentas` arranca sin las variables del AS.
3. **Given** el realm de Keycloak, **When** se inspecciona, **Then** no existe el cliente del AS de step-up;
   la identidad y el OBO del resto del sistema permanecen intactos.
4. **Given** la suite de pruebas, **When** se ejecuta sin red con dobles, **Then** pasa al 100% (las pruebas
   del device flow / step-up se eliminan o se readaptan, no quedan rotas).

---

### User Story 2 - El pago se completa sin step-up (Priority: P1)

Tras pedir una transferencia al agente, el pago se **prepara** y se **confirma** y el banco lo ejecuta, **sin**
ninguna pantalla de aprobación, enlace ni autenticación fuerte adicional. El agente ve el **mismo contrato** de
herramientas y el modelo **nunca** recibe un enlace (porque ya no se genera ninguno).

**Why this priority**: El retiro no debe romper la capacidad de pago. Debe seguir completándose de punta a
punta con las validaciones que ya viven en el banco (pertenencia + fondos) e idempotencia.

**Independent Test**: Preparar un pago y confirmarlo; verificar que el banco captura **una sola vez** (folio +
débito durable) validando pertenencia y fondos, sin emitir ni requerir ningún enlace/aprobación externa; un
reintento de la confirmación no duplica el cargo.

**Acceptance Scenarios**:

1. **Given** un pago preparado, **When** se confirma, **Then** el banco captura una sola vez (débito durable)
   y el agente informa el pago como realizado, sin pantalla de aprobación.
2. **Given** una confirmación reintentada, **When** llega de nuevo, **Then** no se duplica el cargo (idempotente
   por identificador de pago).
3. **Given** un origen ajeno o fondos insuficientes, **When** se intenta el pago, **Then** el banco lo rechaza
   con el estado correspondiente, como hoy.
4. **Given** una transferencia, **When** se revisa lo que recibe el modelo, **Then** no aparece ningún enlace
   de aprobación (ya no se produce) y el system prompt no cambia.

---

### User Story 3 - La pérdida de garantía queda registrada, no oculta (Priority: P2)

Tras el retiro, la pérdida de la autorización fuerte del pago queda **documentada** como brecha de seguridad
con un ID estable, y las fichas de las brechas que el step-up cerraba se **actualizan** para reflejar que
vuelven a estar abiertas. Los specs históricos del mecanismo retirado quedan marcados **Retirado**.

**Why this priority**: Es el principio rector del proyecto: las brechas se registran explícitamente en vez de
ocultarse. Depende de US1/US2 (primero se retira, luego se documenta el efecto).

**Independent Test**: Revisar `WARNING.MD` y confirmar que existe una entrada `SEC-NNN` que describe la pérdida
de la autorización fuerte del pago y que las fichas de las brechas afectadas reflejan su reapertura/regresión;
revisar que los specs del mecanismo retirado figuran como *Retirado*.

**Acceptance Scenarios**:

1. **Given** `WARNING.MD` tras el cambio, **When** se consulta, **Then** existe una brecha `SEC-NNN` que
   documenta que el pago ya no exige autorización fuerte out-of-band, con su severidad y remediación.
2. **Given** las fichas de las brechas que el step-up cerraba, **When** se revisan, **Then** reflejan su
   reapertura/regresión por este retiro (no quedan como "cerradas" mintiendo sobre el estado real).
3. **Given** los specs históricos del mecanismo retirado, **When** se revisan, **Then** su estado es
   *Retirado* y permanecen como registro (no se borran).

---

### Edge Cases

- **Servicio AS referenciado pero inexistente**: antes del cambio el `docker-compose.yml` apunta a un servicio
  cuyo código no está en el árbol; tras el cambio esa referencia desaparece y el stack levanta limpio.
- **Confirmación reintentada**: idempotente por identificador de pago (mismo folio, sin doble cargo); se
  conserva la idempotencia que ya existía.
- **Origen ajeno / fondos insuficientes**: el banco sigue rechazando con el estado correspondiente; esas
  validaciones no dependían del step-up.
- **Pruebas que simulaban aprobación/rechazo/expiración del device grant**: se eliminan o readaptan; no quedan
  pruebas rotas ni aserciones sobre `device_code`/token de step-up.
- **El modelo nunca ve un enlace**: ya no se genera ninguno; desaparece la interacción de URL del cliente del
  agente sin dejar lógica muerta.
- **Variables de entorno colgantes** (`MANUBANK_PAGO_AS_*` y afines): se eliminan de la config y de
  `.env.example`; su ausencia no rompe el arranque.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El **Device Authorization Grant** del pago DEBE retirarse por completo: el cliente de
  autorización step-up (protocolo + implementación real + doble de prueba), la interacción de enlace/URL del
  cliente del agente, y los estados y campos de pago que existen **solo** por el step-up.
- **FR-002**: **node-oidc-provider / `pago-stepup-as`** DEBE retirarse por completo: la definición del servicio
  en `docker-compose.yml`, su Dockerfile, el `depends_on` y las variables de otros servicios que lo apuntan, el
  cliente del AS de step-up en el realm de Keycloak, y la configuración `MANUBANK_PAGO_AS_*` (y afines del
  step-up) en la config y en `.env.example`.
- **FR-003**: Tras el cambio NO DEBE quedar **ninguna referencia** al mecanismo retirado en el código, la
  configuración ni la documentación **activa** (`src/`, `docker-compose.yml`, `keycloak/realms/`,
  `.env.example`, `README.md`, `CLAUDE.md`, `WARNING.MD`). **Única excepción**: los specs históricos (`019`,
  `024`, `025`) se **conservan** como registro.
- **FR-004**: El pago DEBE seguir completándose end-to-end: `preparar_pago` seguido de `confirmar_pago`
  **ejecuta la captura** validando pertenencia y fondos en el banco, **sin** aprobación out-of-band, e
  idempotente por identificador de pago (replay ⇒ mismo folio, sin doble cargo).
- **FR-005**: El contrato `{estado, mensaje, datos}` DEBE conservarse; los estados exclusivos del step-up
  (los que señalaban "requiere autorización", "pendiente", "rechazado", "expirado" y "no autorizado" por el
  step-up) DEBEN retirarse de forma coherente, y los estados que sobreviven (preparado, realizado, datos
  inválidos, fondos insuficientes) NO DEBEN cambiar de forma.
- **FR-006**: El MCP de cuentas DEBE permanecer **sin puerto de host**; el modelo DEBE seguir **sin ver** ningún
  enlace (ya no se produce); el **system prompt NO DEBE cambiar** y el schema visible de las dos herramientas de
  pago se mantiene (sin la lógica de interacción de URL).
- **FR-007**: La suite de pruebas DEBE correr **sin red** con dobles y quedar **verde** tras el retiro: las
  pruebas del device flow / step-up se eliminan o readaptan; no quedan pruebas rotas ni referencias colgantes.
- **FR-008**: La **regresión de seguridad** (el pago pierde la autorización fuerte out-of-band) DEBE
  registrarse en `WARNING.MD` con un ID `SEC-NNN`, y las fichas de las brechas que el step-up cerraba o abría
  (binding, reserva/captura, Device-Grant+RAR, AS sin endurecer) DEBEN actualizarse para reflejar su
  reapertura/regresión. Los specs históricos del mecanismo retirado DEBEN quedar marcados **Retirado**.

### Key Entities *(include if feature involves data)*

- **Camino de step-up retirado**: el conjunto de piezas a eliminar (cliente de autorización, interacción de
  enlace del agente, estados/campos de pago exclusivos del step-up, servicio y config del AS node, cliente del
  realm). No es una entidad de datos nueva; es el inventario de lo que se retira.
- **Pago**: la capacidad que sobrevive; su instrucción se prepara y se confirma/captura en el banco, idempotente
  por su identificador, con pertenencia y fondos validados aguas arriba.
- **Ficha de brecha (`SEC-NNN`)**: el registro en `WARNING.MD` de la pérdida de garantía introducida por el
  retiro, con severidad y remediación.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: **0** referencias al mecanismo retirado (device grant, node-oidc-provider, `pago-stepup-as`,
  cliente de autorización step-up, cliente `stepup-as` del realm, variables del AS) en código/config/docs
  activos; solo pueden aparecer en `specs/` históricos marcados *Retirado*.
- **SC-002**: El stack se levanta **sin** el servicio del authorization server y `mcp-cuentas` arranca **sin**
  las variables del AS; **0** servicios con `depends_on` colgante.
- **SC-003**: Una transferencia se completa (preparar → confirmar → captura con débito durable) en **0**
  pantallas de aprobación y con **1** sola captura por pago.
- **SC-004**: La suite de pruebas pasa al **100%** sin red, con **0** pruebas rotas o aserciones sobre el
  step-up.
- **SC-005**: **0** cambios en el system prompt y **0** cambios de forma en el contrato de las dos herramientas
  de pago (más allá del retiro de los estados/flows del step-up).
- **SC-006**: Existe **1** entrada `SEC-NNN` en `WARNING.MD` documentando la regresión, las fichas afectadas
  reflejan su reapertura, y los specs históricos quedan en estado *Retirado*.

## Assumptions

- **Decisión de alcance (Q1)**: se retira el step-up **por completo**; el pago ya no exige aprobación
  out-of-band. Es una **regresión de seguridad aceptada** y documentada, coherente con el objetivo del proyecto
  (registrar brechas, no ocultarlas), no un reemplazo con otro mecanismo.
- **Decisión de alcance (Q2)**: solo se purga código/config/documentación **activa**; los specs históricos
  (`019`/`024`/`025`) se **conservan** marcados *Retirado*.
- **Identidad y OBO intactos**: Keycloak sigue siendo el proveedor de identidad y del token-exchange del resto
  del sistema; solo se retira el cliente del AS de step-up del realm.
- **El banco ya valida**: la pertenencia del origen, los fondos y la idempotencia por identificador de pago ya
  viven en el core y se **conservan**; esta feature no las toca.
- **Reserva/captura**: la decisión de conservar o simplificar el patrón de reserva/captura del core (que el
  step-up acompañaba) se detalla en el plan; el requisito es que el pago **capture una sola vez** y sea
  idempotente, sin autorización externa.
- **Alcance de capacidad**: solo `mcp-cuentas` (la capacidad de pago). El resto de capacidades no se tocan.
- **Entorno**: solo prueba.

## Dependencies

- Features afectadas: `019` (pago + step-up), `020` (binding + reserva/captura), `024` (AS node device grant),
  `025` (federación del login del AS). Se conservan `021`/`023` (core real), que no dependen del step-up.
- `WARNING.MD`: **SEC-013**, **SEC-015**, **SEC-016**, **SEC-018** (se actualizan por la reapertura/regresión);
  una entrada nueva `SEC-NNN` para la pérdida de autorización fuerte del pago.
