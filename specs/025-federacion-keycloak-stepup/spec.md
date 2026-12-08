# Feature Specification: Federación del login del AS de step-up a Keycloak (SSO)

**Feature Branch**: `025-federacion-keycloak-stepup`

**Created**: 2026-12-08

**Status**: Retirado por 029 (el step-up de pago y su federación de login se eliminaron por completo)

**Input**: User description: "Implementa la federacion con keycloak"

## Contexto y problema

La feature `024` introdujo el authorization server de step-up de pago (`pago-stepup-as`) con un **login
local mínimo**: el usuario que aprueba un pago es una **cuenta local del propio AS**, separada de su
identidad real en el proveedor de identidad del banco (Keycloak). Esto tiene dos problemas, registrados
como parte de **SEC-018**:

1. **Doble identidad / doble login**: el cliente ya se autenticó para operar (su JWT viene de Keycloak),
   pero para autorizar el pago vuelve a iniciar sesión en un IdP **distinto** (el AS), con otra credencial.
2. **Autorización no ligada a quien es**: como el que aprueba es una cuenta local cualquiera, la
   aprobación del step-up **no prueba** que quien autoriza sea el **dueño del pago**.

Esta feature **federa** la autenticación del AS de step-up al proveedor de identidad existente (Keycloak):
el usuario se autentica **una sola vez** con su identidad real (SSO) para autorizar el pago, y esa
identidad puede **vincularse al dueño de la operación**. El resto del step-up (Device Grant + Rich
Authorization Requests + verificación del binding) **no cambia**.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El cliente autoriza el pago con su identidad real (SSO) (Priority: P1)

Al confirmar una transferencia, el cliente abre el enlace de autorización; el AS de step-up **delega la
autenticación en Keycloak** (no pide una credencial propia). Si el cliente ya tiene sesión en Keycloak, no
se le vuelve a pedir login; si no, inicia sesión **una vez** con su identidad del banco. Luego ve el
detalle del pago y lo aprueba.

**Why this priority**: Es el núcleo de la petición ("federación con Keycloak") y elimina el doble
login/identidad local del AS. Entrega el valor principal por sí solo.

**Independent Test**: Preparar un pago, abrir el enlace de autorización y comprobar que el login ocurre
**en Keycloak** (no en el AS) y que, con sesión activa en Keycloak, no se pide credencial de nuevo.

**Acceptance Scenarios**:

1. **Given** un pago preparado y sin sesión en Keycloak, **When** el cliente abre el enlace de
   autorización, **Then** el AS lo redirige a **Keycloak** para autenticarse y, tras hacerlo, vuelve al
   consentimiento del pago.
2. **Given** un pago preparado y **con** sesión activa en Keycloak, **When** el cliente abre el enlace,
   **Then** **no** se le pide login de nuevo (SSO) y pasa directo al consentimiento.
3. **Given** el AS de step-up, **When** se inspecciona su configuración, **Then** **no** existe un
   usuario/credencial local (la autenticación es siempre contra Keycloak).

---

### User Story 2 - La autorización está ligada al dueño del pago (Priority: P2)

La identidad con la que el cliente se autentica para aprobar el pago DEBE **coincidir con el dueño** de la
operación (el mismo cliente que la inició). Si quien autoriza es una identidad distinta, el banco **no
captura** el pago.

**Why this priority**: Es el verdadero valor de seguridad que habilita la federación: sin esto, la
aprobación solo demuestra "alguien aprobó", no "el dueño aprobó". Depende de US1 (identidad real
disponible), por eso P2.

**Independent Test**: Autorizar un pago con la identidad del dueño ⇒ se captura. Autorizar con una
identidad distinta a la del dueño del pago ⇒ no se captura.

**Acceptance Scenarios**:

1. **Given** un pago del cliente A, **When** lo autoriza el **propio A** en Keycloak, **Then** el banco
   captura.
2. **Given** un pago del cliente A, **When** lo autoriza una identidad **distinta** de A, **Then** el banco
   **no** captura (fail-closed).

---

### User Story 3 - El AS ya no guarda credenciales locales (reduce SEC-018) (Priority: P3)

El AS de step-up deja de tener usuario/clave locales; toda la autenticación recae en Keycloak. Esto
**reduce** SEC-018 (desaparece el login local mínimo); el residuo de demo (TLS self-signed) permanece
documentado.

**Why this priority**: Consolida el cierre parcial de SEC-018. Aporta higiene de seguridad, depende de US1.

**Independent Test**: Revisar que el AS no declara usuarios/credenciales locales y que `WARNING.MD` refleja
la reducción de SEC-018.

**Acceptance Scenarios**:

1. **Given** el AS de step-up, **When** se revisa su configuración y `WARNING.MD`, **Then** no hay usuario
   local y SEC-018 queda reducida a su residuo (TLS self-signed).

---

### Edge Cases

- **Keycloak caído / inaccesible** durante la federación: el AS no puede autenticar ⇒ el step-up **no** se
  aprueba; no se captura (fail-closed).
- **El cliente cancela el login** en Keycloak: autorización rechazada; no se captura.
- **Sesión de Keycloak ya activa**: SSO, sin re-login.
- **Quien autoriza ≠ dueño del pago** (US2): el banco no captura, aunque el login en Keycloak sea válido.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El AS de step-up DEBE autenticar al usuario **delegando en el proveedor de identidad
  existente** (Keycloak), no con credenciales propias.
- **FR-002**: El AS **NO DEBE** mantener usuarios ni credenciales locales (se elimina la cuenta demo
  local).
- **FR-003**: Si el usuario ya tiene sesión en el proveedor de identidad, la autorización del pago DEBE
  **reaprovecharla** (SSO, sin re-login).
- **FR-004**: La identidad autenticada DEBE propagarse de forma que el banco pueda **verificar que coincide
  con el dueño del pago**; si no coincide ⇒ **no se captura** (fail-closed). *(US2)*
- **FR-005**: Si el proveedor de identidad no está disponible, o el usuario no completa/cancela el login,
  el step-up **NO DEBE** aprobarse; no se captura (fail-closed).
- **FR-006**: El resto del step-up **NO DEBE** cambiar: Device Grant + Rich Authorization Requests +
  verificación del binding de pago (`024`/`020`) siguen igual; el AS sigue siendo de **borde**, no target
  del gateway; Keycloak sigue como IdP central (identidad/OBO/JWKS).
- **FR-007**: La feature DEBE **reducir SEC-018** (desaparece el login/usuario local del AS); el residuo
  (TLS self-signed del demo) permanece documentado.
- **FR-008**: NO DEBE cambiar el contrato de las herramientas que ve el agente ni el system prompt.

### Key Entities *(include if feature involves data)*

- **Relación de federación (identity brokering)**: el AS de step-up confía en Keycloak como IdP de
  autenticación del usuario para el step-up.
- **Identidad del autorizador**: el `sub` del usuario autenticado en Keycloak que aprueba el pago; se
  compara con el dueño del pago.
- **Registro del AS en el proveedor de identidad**: la relación de cliente que habilita el brokering
  (esta feature **sí** toca la configuración del realm, a diferencia de `024`).
- **Material de autorización (token del step-up)**: ahora porta la identidad real del autorizador además
  del detalle del pago (RAR).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El **100%** de las autorizaciones de pago se autentican contra el proveedor de identidad;
  **0** usan un usuario local del AS.
- **SC-002**: Con sesión activa en el proveedor de identidad, autorizar un pago **no** pide re-login
  (una sola autenticación).
- **SC-003**: Un pago autorizado por una identidad **distinta** al dueño ⇒ **100%** no capturado. *(US2)*
- **SC-004**: El AS de step-up almacena **0** credenciales de usuario.
- **SC-005**: Con el proveedor de identidad caído, el **100%** de las autorizaciones fallan sin capturar
  (fail-closed).
- **SC-006**: **0** cambios en el contrato de herramientas / system prompt; el AS sigue sin ser target del
  gateway.

## Assumptions

- La federación se implementa como **OIDC identity brokering**: el AS (`node-oidc-provider`) delega el
  login en Keycloak (authorization code). Esto requiere **registrar un cliente OIDC para el AS en el realm
  de Keycloak** → esta feature **sí modifica** `keycloak/realms/manubank-realm.json` (a diferencia de
  `024`, que dejó Keycloak intacto).
- El `sub` de Keycloak del cliente (p. ej. `cli-001`) es el identificador que debe coincidir con el dueño
  del pago (el `sub` del JWT que inició la operación).
- **SEC-018 se reduce, no se cierra del todo**: desaparece el login/usuario local del AS; el **TLS
  self-signed** del demo permanece como residuo documentado.
- **Alcance**: el AS de step-up y el flujo de pago de `mcp-cuentas`. No toca otras capacidades.
- Keycloak ya está **expuesto al navegador** (consola/endpoints en el host), lo que permite el redirect del
  brokering; sin cambios de red adicionales más allá del registro del cliente del AS.
- US2/FR-004 (vinculación identidad↔dueño) implica una **adición mínima y contenida** en la verificación
  del pago para comparar el `sub` del autorizador con el del intento; si se decidiera diferir, US1 (SSO)
  sigue entregando valor por sí sola.

## Dependencies

- `024` (AS de step-up `pago-stepup-as` con Device Grant + RAR) y `020` (verificación del binding). Ver
  **SEC-018** en `WARNING.MD` (esta feature la **reduce**).
- `017`/`018` (Keycloak como IdP + realm versionado); esta feature añade el **cliente del AS** al realm.
