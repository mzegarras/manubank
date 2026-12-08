# Feature Specification: Step-up de pago con RAR nativo en Keycloak (y retiro del AS node)

**Feature Branch**: `026-stepup-keycloak-rar`

**Created**: 2026-12-08

**Status**: Publicado

**Input**: User description: "Step-up de pago con Rich Authorization Requests (RAR, RFC 9396) NATIVO en
Keycloak mediante una extensión/plugin, de modo que el token del Device Authorization Grant lleve el
authorization_details (payment_initiation: paymentId + importe + moneda + hash del beneficiario) que el MCP
reverifica (binding, SEC-015/[020]) SIN relajar la garantía. Keycloak pasa a ser el ÚNICO authorization
server del step-up. Se ELIMINA por completo el AS basado en node-oidc-provider (pago-stepup-as). Se mantiene
el match de identidad de [025]. Solo mcp-cuentas."

## Contexto y problema

Las features `024`/`025` implementaron la autorización fuerte del pago con un **authorization server
separado** (`pago-stepup-as`, node-oidc-provider), porque Keycloak **no soporta RAR de forma nativa**. En la
puesta en marcha en vivo, ese servicio demostró ser **frágil**: requirió múltiples parches a mano
(interceptar el device endpoint, correlacionar por `device_code`, reescrituras de host, TLS self-signed,
federación del login) y el handshake final del device flow **no llegó a completarse**.

La decisión es **hacer el step-up enteramente en Keycloak** —el proveedor de identidad que el sistema ya
usa— **sin relajar la garantía de seguridad**. Para eso, Keycloak gana una **extensión** que produce el
`authorization_details` (RAR) **dentro del token** del Device Authorization Grant, de modo que el banco
sigue **reverificando el binding** (importe + beneficiario, **SEC-015**) exactamente como hoy. El AS basado
en node se **elimina por completo**.

## Clarifications

### Session 2026-12-08

- Q: ¿Cómo cumple la URL de autorización del device de Keycloak la verificación del cliente (HTTPS + dominio permitido)? → A: Keycloak sirve la página del device por **HTTPS en un hostname `*.manubank.test`** (TLS self-signed del demo); la **allowlist se mantiene estricta** (sin aflojar el guardia anti open-redirect); el `iss` interno sigue siendo `keycloak:8080` (split front/backchannel, como el patrón ya probado con `auth.manubank.test`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El cliente autoriza el pago en Keycloak y el token prueba el importe/beneficiario (Priority: P1)

Al confirmar una transferencia, el cliente autoriza el pago **directamente en Keycloak** (el mismo IdP donde
inicia sesión), viendo el detalle de la operación. El token que Keycloak emite **lleva el detalle del pago**
(identificador, importe, moneda, beneficiario), de modo que el banco **verifica que coincide** con lo que
preparó antes de cobrar. Si no coincide o falta, no se cobra.

**Why this priority**: Es el objetivo central — completar el step-up end-to-end con Keycloak **sin perder**
la garantía de que el token prueba *qué* se autorizó. Entrega el valor principal por sí solo.

**Independent Test**: Preparar un pago, autorizarlo en Keycloak y verificar que el banco captura solo
cuando el detalle del token coincide con el intento; alterar el detalle ⇒ no captura.

**Acceptance Scenarios**:

1. **Given** un pago preparado, **When** el cliente lo autoriza en Keycloak, **Then** el token emitido
   lleva el detalle del pago y el banco **captura** (folio + débito durable).
2. **Given** el flujo de autorización, **When** el cliente lo revisa antes de aprobar, **Then** ve el
   **importe** y el **beneficiario enmascarado** (consentimiento informado).
3. **Given** un token cuyo detalle **no coincide** con el intento (importe/beneficiario/identificador),
   **When** el banco intenta capturar, **Then** **no** captura (fail-closed).

---

### User Story 2 - La autorización queda ligada al pago y al dueño (Priority: P1)

La aprobación autoriza **exactamente** ese pago (identificador + importe + beneficiario) y la hace **el
dueño** de la cuenta. Reutilizarla para otro pago/importe/beneficiario, o que la haga otra identidad, ⇒ el
banco no captura.

**Why this priority**: Es la doble garantía de seguridad: **qué** se autoriza (binding, SEC-015/`020`) y
**quién** lo autoriza (identidad, `025`). Sin ambas, el step-up no cumple su función.

**Independent Test**: Autorizar con el dueño y detalle correcto ⇒ captura. Alterar el detalle, reusar para
otro pago, o autorizar con otra identidad ⇒ no captura.

**Acceptance Scenarios**:

1. **Given** una autorización del pago A por su dueño, **When** se intenta capturar el pago B con ella,
   **Then** no captura.
2. **Given** una autorización válida en detalle pero hecha por **otra identidad** distinta del dueño,
   **When** el banco intenta capturar, **Then** no captura.

---

### User Story 3 - Un solo authorization server (se retira el AS node) (Priority: P2)

El authorization server separado basado en node-oidc-provider (`pago-stepup-as`) se **elimina por completo**:
servicio, imagen, código, certificado de prueba, su cliente en el proveedor de identidad y todo su
cableado. Keycloak queda como **único** AS del step-up.

**Why this priority**: Reduce superficie y complejidad (una pieza frágil menos) y elimina los riesgos que
ese servicio introducía. Depende de US1 (la función ya vive en Keycloak).

**Independent Test**: Revisar que el servicio/código/cliente del AS node ya no existen y que el stack
levanta y opera el step-up sin él.

**Acceptance Scenarios**:

1. **Given** el proyecto tras esta feature, **When** se inspecciona el compose/código/realm, **Then** no
   queda rastro del AS basado en node ni de su cliente.
2. **Given** el stack levantado, **When** se ejecuta una transferencia, **Then** el step-up funciona
   usando **solo** Keycloak.

---

### Edge Cases

- **Keycloak no disponible / usuario cancela**: no se aprueba ni se captura (fail-closed).
- **Token sin el detalle del pago** (extensión mal configurada): el banco **no** captura (fail-closed);
  nunca cobra sin verificar el binding.
- **Reaprobación / reintento**: idempotente por identificador de pago (mismo folio, sin doble cargo).
- **El beneficiario en claro nunca llega al authorization server**: solo su hash + valor enmascarado.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El step-up DEBE ejecutarse contra el **proveedor de identidad existente** (Keycloak) como
  **único** authorization server; NO DEBE existir un authorization server separado.
- **FR-002**: El token de autorización DEBE **portar el detalle del pago** (identificador + importe + moneda
  + hash del beneficiario) para que el banco **reverifique el binding** antes de capturar; detalle
  ausente o no coincidente ⇒ **no captura** (fail-closed). La garantía de `020`/SEC-015 **NO se relaja**.
- **FR-003**: Antes de aprobar, el cliente DEBE ver el **detalle de la operación** (importe + beneficiario
  enmascarado).
- **FR-004**: La identidad que autoriza DEBE **coincidir con el dueño** del pago; si no, no se captura
  (se mantiene `025`).
- **FR-005**: El authorization server separado basado en node (`pago-stepup-as`) DEBE **eliminarse por
  completo**: servicio, imagen, código, certificado, su cliente en el proveedor de identidad y su cableado.
- **FR-006**: La lógica del banco para el step-up (cliente de autorización + verificación del binding)
  DEBE **reutilizarse sin cambios de lógica**; solo cambia **a qué authorization server** apunta.
- **FR-007**: El Device Grant + RAR **NO DEBE** depender de funciones en **preview** del proveedor de
  identidad para esta pieza (cierra con solución **real** la parte Device-Grant+RAR de **SEC-013**).
- **FR-008**: NO DEBE cambiar el contrato de las herramientas ni el system prompt; el banco sigue **sin
  puerto de host** y **no** target del gateway; el authorization server (ya expuesto) **tampoco** es target
  del gateway.

### Key Entities *(include if feature involves data)*

- **Authorization server (Keycloak)**: único AS del step-up; con la extensión, su token porta el detalle
  del pago.
- **Extensión de RAR**: el componente que hace que el token de Keycloak lleve el `authorization_details`
  (detalle del pago).
- **Token de autorización**: lo que el banco recibe y del que extrae el detalle para reverificar el binding
  y la identidad; es **verificación, no instrucción**.
- **Detalle del pago**: identificador + importe + moneda + hash del beneficiario, ligado a la autorización.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El **100%** de las capturas requieren un token cuyo detalle de pago **coincide** con el
  intento del banco (binding verificado); la garantía de SEC-015 se **conserva**.
- **SC-002**: Reutilizar la autorización para otro pago/importe/beneficiario, o hacerla otra identidad,
  resulta en **100%** de no-captura.
- **SC-003**: Queda **0** authorization server separado además de Keycloak (el AS node se elimina por
  completo).
- **SC-004**: El step-up se completa **sin** funciones en preview del proveedor de identidad para la parte
  Device-Grant+RAR.
- **SC-005**: **0** cambios en el contrato de herramientas / system prompt.
- **SC-006**: Una transferencia se completa **end-to-end** (autorizar en Keycloak → capturar en el banco,
  con débito durable).

## Assumptions

- La extensión de RAR en Keycloak se implementa como **plugin Java** (p. ej. `AuthorizationDetailsProcessorSpi`
  o un protocol mapper) empaquetado en una **imagen custom de Keycloak**. Decisión técnica; los requisitos
  se mantienen agnósticos y el detalle vive en el plan.
- El **cliente de step-up del MCP** (`AutorizacionStepUpHttp`) y la **verificación del binding** (`binding.py`)
  se **reutilizan sin cambios de lógica**; `MANUBANK_PAGO_AS_URL` pasa a apuntar al realm de Keycloak.
- Se **mantiene** el match de identidad de `025` (el `sub` del token == dueño del pago).
- **SEC-018 desaparece**: al eliminar el AS node, se van su TLS self-signed y su login local.
- **SEC-013**: se **cierra** su parte **Device-Grant+RAR** con solución real (sin preview); la parte
  **OBO-preview** de `[018]` permanece abierta y fuera de alcance.
- **Riesgo de validación**: el plugin Java **no es compilable/validable en el entorno de desarrollo del
  asistente**; la implementación será un **scaffold** que requiere una **build real de la imagen de
  Keycloak** y verificación en vivo (se documentará como "integración viva" diferida).
- **URL de verificación del Device Grant** (resuelto, ver Clarifications): Keycloak sirve la página del
  device por **HTTPS en un hostname `*.manubank.test`** (TLS self-signed del demo) para el navegador; la
  **allowlist del cliente se mantiene estricta** (no se relaja el guardia https-only); el `iss` interno
  sigue siendo `keycloak:8080` (split front/backchannel). El residuo de demo (TLS self-signed de Keycloak +
  consola/secretos sin endurecer) queda bajo la clase SEC-006/SEC-012.
- **Alcance**: solo `mcp-cuentas`.

## Dependencies

- `019`/`020` (step-up + binding verificado), `024`/`025` (se **sustituyen/eliminan**: el AS node y su
  federación). Ver **SEC-013**, **SEC-015**, **SEC-018** en `WARNING.MD`.
- `017`/`018` (Keycloak como IdP + realm versionado); esta feature añade la **extensión** y ajusta el realm.
