# Feature Specification: Autorización fuerte de pago con Device Grant + RAR reales (AS de step-up dedicado)

**Feature Branch**: `024-pago-device-grant-real`

**Created**: 2026-12-08

**Status**: Retirado por 029 (el AS de step-up Device-Grant/node-oidc-provider se eliminó por completo)

**Input**: User description: "Autorización fuerte de pago (step-up) con Device Authorization Grant real
(RFC 8628) + Rich Authorization Requests (RFC 9396), reemplazando el authorization server FAKE del demo
por un AS de step-up dedicado en el borde basado en node-oidc-provider. El AS emite un access token JWT
que porta el authorization_details (payment_initiation con paymentId + importe + moneda + hash del
beneficiario) para que el MCP reverifique el binding a la vuelta (SEC-015/[020]) sin cambios en binding.py
ni en AutorizacionStepUpHttp. Keycloak se mantiene intacto. Reabre y busca cerrar SEC-013. Solo
mcp-cuentas."

## Contexto y problema

Las features `019`/`020` construyeron la autorización fuerte del pago (step-up) con un **binding** que liga
la aprobación a **esa** transferencia (paymentId + importe + moneda + hash del beneficiario) y que el banco
**reverifica a la vuelta** antes de capturar (SEC-015). Pero en el demo el authorization server de step-up
es **FAKE**: nadie autoriza de verdad y, de hecho, hoy **ni se completa** (el fake arranca en estado
"pendiente" y nada lo aprueba, así que el pago queda pendiente hasta expirar). Intentar apuntar al proveedor
de identidad existente **no funciona**: ese proveedor **no soporta** de forma nativa el enlace de
autorización enriquecido (RAR) que el binding necesita en el token, y su uso dependía de **features en
preview** (**SEC-013**).

Esta feature introduce un **authorization server de step-up dedicado en el borde** que **sí** soporta
Device Authorization Grant + autorización enriquecida de forma nativa: el usuario autoriza **de verdad** el
pago en un dispositivo/navegador, viendo el detalle de la operación, y el token resultante porta el detalle
que el banco reverifica. El proveedor de identidad existente **no cambia** (sigue para identidad de usuario,
delegación entre componentes y verificación de recursos). El AS fake queda **solo para pruebas**.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El cliente autoriza de verdad la transferencia y solo entonces se cobra (Priority: P1)

Un cliente pide una transferencia por el agente. El agente prepara el pago (reserva en el banco), muestra el
detalle **enmascarado** (importe + beneficiario) y pide confirmación. Al confirmar, el cliente recibe un
enlace/código para **autorizar en su dispositivo**; al abrirlo ve el **detalle de la operación** y la
aprueba. Solo tras esa aprobación el banco **captura** el pago. Si no autoriza, no se cobra.

**Why this priority**: Es el corazón del Principio VIII (operaciones con efecto) hecho real: hoy el demo no
puede completar un pago autorizado. Entrega el valor central de la feature por sí solo.

**Independent Test**: Preparar un pago propio, confirmar, abrir el enlace de autorización, aprobar y
verificar que el banco captura (folio + débito durable). Repetir sin aprobar (dejar pendiente / rechazar) y
verificar que **no** se captura.

**Acceptance Scenarios**:

1. **Given** un pago preparado (reserva registrada), **When** el cliente aprueba la autorización en su
   dispositivo, **Then** el banco captura el pago y el agente informa `pago_realizado` (con folio).
2. **Given** un pago preparado, **When** el cliente **rechaza** la autorización, **Then** no se captura y el
   agente informa `pago_rechazado`.
3. **Given** un pago preparado, **When** el cliente **no** autoriza antes del vencimiento, **Then** no se
   captura y el agente informa `pago_expirado`.
4. **Given** el flujo de autorización, **When** el cliente abre el enlace, **Then** ve el **detalle de la
   operación** (importe y beneficiario enmascarado) antes de aprobar (consentimiento informado).

---

### User Story 2 - La autorización está ligada a ESE pago y no sirve para otro (Priority: P1)

La aprobación autoriza **exactamente** esa transferencia: mismo pago, mismo importe/moneda y mismo
beneficiario. Una autorización no puede reutilizarse para capturar otro pago, ni con otro importe o
beneficiario; si algo no coincide, el banco **no captura**.

**Why this priority**: Es la garantía anti-manipulación (SEC-015): sin ella, "autorizar" sería un sí
genérico reutilizable. Es tan crítica como US1 (ambas P1): una autorización real que no esté ligada no
cierra la brecha.

**Independent Test**: Obtener una autorización para el pago A y, con ese material, intentar capturar un pago
B (o el A con importe/beneficiario alterados); verificar que el banco rechaza (`pago_no_autorizado`).

**Acceptance Scenarios**:

1. **Given** una autorización aprobada para el pago A, **When** se intenta usarla para capturar el pago B,
   **Then** el banco rechaza y responde `pago_no_autorizado`.
2. **Given** una autorización aprobada, **When** el detalle del token no coincide con el intento en
   importe, moneda o beneficiario, **Then** el banco **no** captura (fail-closed).
3. **Given** un token de autorización ausente o sin el detalle enriquecido, **When** se intenta capturar,
   **Then** el banco **no** captura (fail-closed).

---

### User Story 3 - El step-up ya no depende del AS fake ni de funciones en preview (Priority: P2)

El step-up corre contra un authorization server **real** del borde que soporta el enlace de autorización
enriquecido de forma nativa; el proveedor de identidad existente **no se toca** y el banco deja de depender
de **funciones en preview** para esta pieza. El AS fake queda confinado a pruebas.

**Why this priority**: Cierra el gap de madurez de `019` (AS fake) y la parte de "preview" de **SEC-013**
relativa al step-up. Aporta robustez de despliegue, pero depende de US1/US2.

**Independent Test**: Levantar el stack sin habilitar las funciones en preview para el step-up y verificar
que una transferencia se autoriza y captura end-to-end contra el AS real.

**Acceptance Scenarios**:

1. **Given** el stack con el AS de step-up real, **When** se completa una transferencia, **Then** no se
   requiere ninguna función en preview del proveedor de identidad para el step-up.
2. **Given** las pruebas automatizadas, **When** se ejecutan sin red, **Then** siguen usando el AS fake
   (dobles) y pasan en verde.

---

### Edge Cases

- **AS de step-up caído / inaccesible**: el banco no asume aprobación; la operación termina en un error de
  origen genérico, sin capturar.
- **El usuario no tiene navegador en el mismo equipo** (p. ej. agente en contenedor): el enlace se **muestra**
  (y un código/QR) para abrirlo en otro dispositivo; abrir el enlace **no** equivale a aprobar — solo la
  aprobación real captura.
- **Reaprobación / reintento**: una segunda captura con el mismo pago es idempotente (mismo folio), no
  duplica el cargo.
- **El beneficiario en claro nunca llega al AS**: el AS solo recibe el **hash** y el valor **enmascarado**.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El step-up DEBE realizarse como una **autorización real por dispositivo** (el cliente aprueba
  explícitamente en un dispositivo/navegador); NO DEBE existir auto-aprobación en el camino de producto.
- **FR-002**: La autorización DEBE estar **ligada a la instancia del pago** (identificador del pago) y a su
  **importe + moneda + beneficiario**; una autorización NO DEBE servir para otro pago, importe o
  beneficiario.
- **FR-003**: Antes de aprobar, el cliente DEBE ver el **detalle de la operación** (importe y beneficiario
  **enmascarado**) para decidir de forma informada.
- **FR-004**: El material de autorización que recibe el banco DEBE **portar ese detalle** de forma que el
  banco lo **reverifique** antes de capturar, **sin** confiar en datos reenviados por otros componentes;
  material ausente, sin detalle o no coincidente ⇒ **no se captura** (fail-closed).
- **FR-005**: El authorization server de step-up DEBE ser un **servicio del borde dedicado**; NO DEBE
  reemplazar al proveedor de identidad existente, que **permanece** responsable de la identidad de usuario,
  la delegación entre componentes y la verificación de recursos.
- **FR-006**: El authorization server de step-up **NO DEBE** recibir el número de beneficiario **en claro**:
  solo su **hash** (para el binding) y su valor **enmascarado** (para mostrar) — coherente con SEC-004.
- **FR-007**: La plataforma DEBE poder completar el step-up **sin habilitar funciones en preview** del
  proveedor de identidad para esta pieza (remedia la parte de step-up de **SEC-013**).
- **FR-008**: El cambio **NO DEBE** alterar el contrato de las herramientas que ve el agente, sus esquemas,
  ni el system prompt; el banco (MCP) sigue **sin puerto de host** y **no** es target del gateway, y el AS
  de step-up **tampoco** es target del gateway (Principio X/IV intactos). El AS sí es alcanzable por el
  **navegador del cliente** (borde) y por el **polling saliente** del banco.
- **FR-009**: La **máquina de estados** del pago se conserva (`requiere_autorizacion`, `pago_pendiente`,
  `pago_realizado`, `pago_rechazado`, `pago_expirado`, `pago_no_autorizado`); el cambio es **de qué AS
  autoriza**, no de los estados ni de la reserva/captura en el banco (idempotencia incluida).
- **FR-010**: Las pruebas automatizadas DEBEN seguir ejecutándose **sin red** usando el AS fake (dobles); el
  AS real es para el sistema en ejecución y la verificación viva.

### Key Entities *(include if feature involves data)*

- **Authorization server de step-up**: servicio del borde que ejecuta la autorización por dispositivo y
  emite el material de autorización; aislado, no es target del gateway.
- **Detalle de autorización del pago**: el objeto que liga la aprobación a la transferencia (identificador
  del pago, importe, moneda, **hash** del beneficiario). Es **verificación, nunca instrucción**.
- **Material de autorización (token)**: lo que el banco recibe tras la aprobación y del que extrae el
  detalle para reverificar el binding; no es la orden de ejecución.
- **Enlace / código de dispositivo**: lo que el cliente abre para autorizar; abrirlo no equivale a aprobar.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El **100%** de las capturas de pago requieren una autorización **aprobada por el cliente** en
  el dispositivo; **0** capturas por auto-aprobación en el camino de producto.
- **SC-002**: Una autorización emitida para un pago A permite capturar **solo** ese pago: **100%** de rechazo
  (`pago_no_autorizado`) al intentar capturar otro pago, importe o beneficiario, o con material
  ausente/sin detalle.
- **SC-003**: El step-up se completa **sin** habilitar funciones en preview del proveedor de identidad para
  esta pieza (**0** dependencia de preview para el step-up).
- **SC-004**: El authorization server de step-up recibe **0** números de beneficiario en claro (solo hash +
  enmascarado), verificable por inspección de lo que se le envía.
- **SC-005**: **0** cambios en el contrato de herramientas / system prompt; el banco y el AS de step-up no
  son targets del gateway ni exponen al banco al host.
- **SC-006**: Una transferencia se completa **end-to-end** de forma repetible: preparar → autorizar en el
  dispositivo → capturar en el banco (folio + débito durable que sobrevive a un reinicio).

## Assumptions

- El AS de step-up se implementa con **node-oidc-provider** (soporta Device Authorization Grant + Rich
  Authorization Requests de forma nativa, con access token en formato JWT). Decisión técnica; la spec
  mantiene los requisitos agnósticos y el detalle vive en el plan.
- El **binding** del banco (`binding.py`) y el **cliente de polling** (`AutorizacionStepUpHttp`) se
  **reutilizan sin cambios**: el AS se configura para emitir el detalle en el token y para exponer las
  **rutas al estilo** que el cliente ya consume (`/protocol/openid-connect/auth/device` y `/token`).
- El proveedor de identidad existente (**Keycloak**) **no cambia**: identidad de usuario, delegación entre
  componentes (OBO/token-exchange) y verificación de recursos siguen igual.
- **Autenticación del usuario en el AS de step-up**: para el demo basta un usuario/consentimiento
  **mínimo** local en el AS; federar ese login al proveedor de identidad existente (single sign-on) queda
  como mejora futura, fuera de alcance.
- **SEC-013 — alcance de cierre**: esta feature cierra la parte de **Device Grant + RAR en preview** del
  step-up. La otra parte de SEC-013 (la **delegación OBO** apoyada en funciones en preview del proveedor de
  identidad, `[018]`) **permanece abierta** y fuera de alcance.
- El material de autorización se usa **solo como verificación** (su firma no se exige hoy; el banco decodifica
  el detalle y lo compara), coherente con el diseño de `[020]`.
- Alcance limitado a **mcp-cuentas** (la única capacidad con pago). Tarjetas/reclamos no entran.

## Dependencies

- `019` (step-up por URL + cliente `AutorizacionStepUpHttp` + interacción de cliente) y `020` (binding
  verificado a la vuelta + reserva/captura en el banco). Ver **SEC-013**, **SEC-015** en `WARNING.MD`.
- `021` (banco real con reserva/captura durable).
- node-oidc-provider como AS de step-up (nuevo servicio del borde).
