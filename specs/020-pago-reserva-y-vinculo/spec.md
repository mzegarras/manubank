# Feature Specification: Pago con autorización vinculada a la instancia y reserva/captura en el core

**Feature Branch**: `020-pago-reserva-y-vinculo`

**Created**: 2026-12-07

**Status**: Publicado

**Input**: User description: "Reforzar la seguridad de la autorización fuerte del pago/transferencia
(continuación de 019) para que la instrucción de pago tenga al banco como única fuente de verdad y la
aprobación quede vinculada a la instancia exacta del pago."

## Contexto del proyecto *(no normativo, orienta el alcance)*

La feature `019` entregó el pago/transferencia con autorización fuerte **step-up** (Device Authorization
Grant, RFC 8628; binding monto+beneficiario por RAR, RFC 9396). Al revisar su modelo de confianza
aparecieron **dos brechas** que esta feature cierra, ambas sobre la misma pregunta: *¿qué dato
movemos cuando ejecutamos el dinero y quién es su fuente de verdad?*

1. **La aprobación se vinculaba a valores, no a la instancia.** El `authorization_details` del step-up
   ligaba la aprobación solo a **monto + beneficiario enmascarado**. Dos pagos idénticos (mismo importe,
   mismo beneficiario) producían una autorización indistinguible: un token aprobado para el pago A podía,
   en principio, usarse para el pago B. Se añadió ya un **`paymentId`** opaco al `authorization_details`
   (binding por **instancia**), pero **falta hacerlo cumplir** a la vuelta. → **SEC-015**.

2. **La instrucción de pago no se registra en el core antes de autorizar.** Hoy el core (`ms_cuentas`)
   se toca **una sola vez** al final (single-shot, idempotente por `payment_id`) y la instrucción vive
   solo en el `IntentPago` **efímero** del MCP. Eso permite el patrón "el cliente **aprueba y luego el
   pago falla** por saldo insuficiente" (mala experiencia y ventana de carrera) y **pierde la
   instrucción** si el MCP se reinicia tras la aprobación. → **SEC-016**.

**Principio rector.** El **authorization server autoriza, no instruye.** Su `authorization_details` es
un **artefacto de verificación**, nunca la instrucción de ejecución: el AS solo tiene datos
**enmascarados** y vive en el **borde** (zona menos confiable). La transferencia se ejecuta **siempre**
con los datos de la **fuente de verdad del banco** (el intento del MCP, respaldado por la reserva en el
core), y el token del AS se usa únicamente para **comprobar** que lo que se va a ejecutar coincide con
lo que el cliente aprobó.

**Modelo objetivo (patrón authorize/capture + SCA).** `preparar_pago` **registra/reserva** el pago en
el core (valida cuenta origen y fondos y devuelve su referencia, **sin retener** el importe); la
autorización step-up se liga a esa instancia por `paymentId`; `confirmar_pago`, tras **verificar el
binding** del token, ordena al core **capturar** la reserva ya existente referenciándola solo por
`payment_id` (no crear un pago nuevo con datos del AS). Antes de
capturar debe cumplirse la **invariante de consenso**: `IntentPago` (MCP) ≡ reserva (core) ≡
`authorization_details` del token (AS) — mismos `paymentId`, importe y beneficiario; si cualquiera
discrepa, **no se captura** y el core no mueve dinero.

**Arquitectura.** Es una **ampliación de una operación ya publicada** (`mcp_cuentas`, opción (b)): **no**
cambia `gateway/agentgateway/config.yaml` ni la topología de red. Se mantienen intactos: **Principio X**
(el MCP sigue sin puerto de host; step-up por polling saliente, sin callback entrante; el AS no es
target del gateway), **Principio IV** (el LLM nunca ve número de origen, beneficiario en claro, token ni
URL), **SEC-004** (beneficiario enmascarado, concepto saneado) y la identidad ligada desde el contexto
(OBO `[018]`). Estados y auditoría se amplían de forma **aditiva** (como en `019`).

## Clarifications

### Session 2026-12-07

- Q: ¿Con qué representación del beneficiario se compara el binding de la autorización a la vuelta (el AS
  vive en el borde y no debe recibir PII en claro)? → A: **Hash unidireccional del beneficiario completo**:
  el `authorization_details` acredita un **hash** de la cuenta completa y el MCP compara contra el hash de
  su intento. Nunca el número en claro ni el enmascarado (que colisiona).
- Q: ¿Qué hace el core al "reservar" el pago en la preparación? → A: **Solo validar saldo**: comprueba
  fondos y **registra la instrucción** como fuente de verdad durable, **sin retener/hold** de fondos. La
  "reserva" es un **registro de la instrucción**, no un bloqueo de dinero. (Implica: una retirada
  concurrente entre preparar y capturar puede hacer fallar la captura; se maneja sin cargo.)
- Q: Al capturar tras la aprobación verificada, ¿qué datos usa el core para mover el dinero? → A: **Solo
  el `payment_id`**: el core ejecuta con la instrucción que guardó al registrar; el MCP **no reenvía**
  importe ni beneficiario (la reserva es la instrucción inmutable y la fuente de verdad).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - La autorización vincula al pago exacto y se verifica antes de ejecutar (Priority: P1)

Como banco, cuando el cliente aprueba la transferencia en el authorization server, el MCP **exige** que
la autorización recibida corresponda **exactamente** a este pago (misma instancia, mismo importe, mismo
beneficiario) **antes** de mover un centavo. Si no coincide, no se ejecuta.

**Why this priority**: Es el control de seguridad central y el que cierra **SEC-015**. Sin él, el
`paymentId` que ya viaja en la autorización es decorativo: un token aprobado para otro pago (o
manipulado) podría ejecutar esta transferencia. Es verificable en código (Principio VIII) y entrega
valor por sí solo aunque no se implemente la reserva en el core.

**Independent Test**: Preparar dos pagos; aprobar la autorización del pago A; intentar confirmar el
pago B con el token de A ⇒ el pago B **no se ejecuta** (resultado de no-autorizado) y el core no se
toca. Confirmar el pago A con su propio token ⇒ se ejecuta y devuelve folio.

**Acceptance Scenarios**:

1. **Given** un pago preparado con `paymentId` X y un token aprobado cuyo `authorization_details`
   referencia `paymentId` X con el mismo importe y beneficiario, **When** el MCP recibe la aprobación,
   **Then** verifica el binding, lo da por válido y procede a ejecutar/capturar.
2. **Given** un pago X y un token aprobado cuyo `authorization_details` referencia **otro** `paymentId`
   (o distinto importe/beneficiario), **When** el MCP recibe la aprobación, **Then** **rechaza** sin
   tocar el core y lo audita como intento no autorizado.
3. **Given** un token aprobado **sin** `authorization_details` legible o malformado, **When** el MCP lo
   evalúa, **Then** lo trata como no verificable ⇒ no ejecuta (fail-closed).
4. **Given** una aprobación válida, **When** se ejecuta la transferencia, **Then** los datos movidos
   (origen, importe, beneficiario) provienen de la **fuente de verdad del banco**, nunca del
   `authorization_details` del AS.

---

### User Story 2 - El pago se reserva en el core antes de autorizar y se captura al aprobar (Priority: P2)

Como cliente, cuando pido una transferencia, el banco **registra** el pago (verifica que mi cuenta existe
y tiene fondos y guarda la instrucción como fuente de verdad, **sin bloquear** el dinero) **antes** de
pedirme la autorización, de modo que no me pida aprobar algo que de entrada no tiene fondos; al aprobar,
el banco **captura** esa reserva ejecutando con la instrucción guardada.

**Why this priority**: Cierra **SEC-016** y hace del core la fuente de verdad durable. Evita el
"aprobar y luego fallar por saldo" y que la instrucción se pierda si el MCP se reinicia. Depende
conceptualmente de US1 (el binding verificado es la condición para capturar), por eso P2.

**Independent Test**: Preparar un pago sobre una cuenta **sin fondos** ⇒ se informa de saldo
insuficiente **en la preparación** y **no** se inicia autorización. Preparar un pago con fondos ⇒ queda
registrado; tras aprobar y verificar el binding ⇒ se captura y devuelve folio; el saldo refleja el cargo
una sola vez.

**Acceptance Scenarios**:

1. **Given** una cuenta origen con fondos suficientes, **When** el cliente prepara el pago, **Then** el
   core **registra** la reserva (valida fondos, **sin** retener) y devuelve su referencia, ligada al
   `paymentId`.
2. **Given** una cuenta origen **sin** fondos suficientes, **When** el cliente prepara el pago, **Then**
   se informa de saldo insuficiente en la preparación, **no** se crea reserva y **no** se inicia la
   autorización step-up.
3. **Given** un pago registrado y una autorización verificada (US1), **When** se confirma, **Then** el
   core **captura** la reserva existente referenciándola **solo por `payment_id`** (ejecuta con la
   instrucción que guardó, no crea un pago nuevo ni recibe importe/beneficiario de vuelta) y devuelve el
   folio.
4. **Given** una captura ya realizada para un `payment_id`, **When** llega un reintento con el mismo
   `payment_id`, **Then** se devuelve el **mismo folio** sin capturar de nuevo (idempotencia preservada).

---

### User Story 3 - Las reservas no capturadas se cierran (Priority: P3)

Como banco, si una reserva de pago **no se captura** (el cliente no aprueba, rechaza, la autorización
expira o el binding no verifica), debo **cerrar/cancelar** el registro para no dejar instrucciones de
pago pendientes que puedan capturarse tarde.

**Why this priority**: Higiene operativa y prevención de captura tardía. No bloquea el valor de US1/US2,
pero sin ella un registro colgado podría capturarse después de un desenlace terminal. Como la reserva no
retiene fondos, no hay dinero bloqueado que devolver; el objetivo es el **estado terminal coherente**. P3.

**Independent Test**: Preparar y registrar un pago; dejar que la autorización expire (o rechazarla, o
forzar un binding no coincidente) ⇒ la reserva queda **cerrada/cancelada**; un intento posterior de
capturar esa reserva **no** procede.

**Acceptance Scenarios**:

1. **Given** un pago registrado cuya autorización **expira** o es **rechazada**, **When** el MCP lo
   detecta, **Then** ordena al core **cancelar/cerrar** la reserva y lo audita de forma aditiva.
2. **Given** un pago registrado cuyo binding **no verifica** a la vuelta (US1, escenario 2), **When** se
   rechaza, **Then** la reserva asociada se cierra (no queda un registro pendiente reutilizable).
3. **Given** una reserva ya **cerrada**, **When** llega una confirmación tardía con ese `payment_id`,
   **Then** no se captura (estado terminal coherente, sin mover dinero).

---

### Edge Cases

- **Reserva registrada pero autorización no disponible**: si el AS no responde al iniciar el step-up
  tras registrar, el pago no avanza y la reserva debe quedar sujeta a cierre (US3), sin exponer detalles
  técnicos al cliente.
- **Caída del MCP entre aprobación y captura**: la instrucción sobrevive en el core (reserva); al
  retomar, la captura procede por `payment_id` sin doble cargo (complementa la línea de polling
  server-side ya anotada para el step-up).
- **Retirada concurrente entre preparar y capturar**: como la reserva **no** retiene fondos, una salida
  de dinero posterior puede dejar la cuenta sin saldo; la captura **falla por fondos**, se maneja **sin
  cargo**, se cierra la reserva y se audita.
- **Token aprobado que referencia otro `payment_id`, importe o hash de beneficiario distinto al
  registrado**: discrepancia en la invariante de consenso ⇒ no se captura, se cierra la reserva, se audita.
- **Dos pagos idénticos simultáneos** (mismo importe y beneficiario, distinto `paymentId`): cada uno
  tiene su reserva y su autorización vinculada; la aprobación de uno **no** sirve para el otro.
- **Reintento de preparación con el mismo `payment_id`**: no crea una segunda reserva (idempotencia de
  la reserva).
- **Captura solicitada sobre una reserva ya cerrada o ya capturada**: resultado terminal coherente, sin
  efecto adicional.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema MUST **verificar el binding** de la autorización recibida **antes de ejecutar**:
  la autorización debe acreditar el **`paymentId`** del pago en curso y coincidir en **importe** y en el
  **hash del beneficiario** (hash unidireccional de la cuenta completa, nunca el número en claro ni el
  enmascarado) con el intento. Sin coincidencia ⇒ no se ejecuta.
- **FR-002**: El sistema MUST ejecutar la transferencia **con los datos de la fuente de verdad del banco**
  (el intento del MCP / la reserva del core) y **NUNCA** con los datos recibidos del authorization server;
  el `authorization_details` del AS es solo material de **verificación**.
- **FR-003**: El sistema MUST ser **fail-closed** ante una autorización no verificable (ausente,
  malformada o sin binding legible): no ejecuta.
- **FR-004**: El sistema MUST **registrar** el pago en el core durante la **preparación**, validando
  existencia de la cuenta origen y **fondos suficientes** y **guardando la instrucción** (origen, importe,
  beneficiario) como fuente de verdad durable, **sin retener/hold** de fondos, y MUST devolver una
  referencia de reserva ligada al `paymentId`.
- **FR-005**: El sistema MUST informar de **fondos insuficientes** (o cuenta no operable) **en la
  preparación**, **sin** iniciar la autorización step-up y **sin** crear reserva.
- **FR-006**: El sistema MUST **capturar** la reserva existente al confirmar (tras FR-001)
  referenciándola **solo por `payment_id`** —el core ejecuta con la instrucción que guardó al registrar;
  el MCP **no reenvía** importe ni beneficiario—, en lugar de crear un pago nuevo; la captura MUST
  devolver el **folio**.
- **FR-007**: El sistema MUST preservar la **idempotencia por `payment_id`** de punta a punta: reservar
  dos veces el mismo `payment_id` no duplica la reserva; capturar dos veces devuelve el **mismo folio**
  sin segundo cargo.
- **FR-008**: El sistema MUST hacer cumplir la **invariante de consenso** antes de capturar:
  `IntentPago` (MCP), reserva (core) y `authorization_details` del token (AS) deben coincidir en
  `paymentId`, importe y **hash del beneficiario**; cualquier discrepancia aborta la captura.
- **FR-009**: El sistema MUST **cerrar/cancelar** el registro de reserva cuando el pago no se captura
  (autorización rechazada, expirada, binding no verificado, o reserva vencida por su propio tiempo de
  vida), dejándolo en estado terminal no reutilizable. Al no haber retención de fondos no hay importe que
  devolver; el objetivo es impedir una captura tardía.
- **FR-010**: El sistema MUST ampliar **estados y auditoría** de forma **aditiva** (sin romper los de
  `019`); la auditoría MUST registrar qué se reservó/capturó/liberó mediante campos **no sensibles**
  (p. ej. referencia/folio) y NUNCA el número de producto, el importe, el beneficiario, el token ni la URL.
- **FR-011**: El sistema MUST mantener el **Principio X**: sin puerto de host nuevo en `mcp_cuentas`,
  step-up por **polling saliente** sin callback entrante, AS fuera de los targets del gateway.
- **FR-012**: El sistema MUST mantener el **Principio IV / SEC-004**: el LLM no ve número de origen,
  beneficiario en claro, token ni URL; el origen se referencia por `id_ref` (vault) y el beneficiario
  sale **enmascarado**, el concepto **saneado**.
- **FR-013**: La capacidad MUST implementarse como **ampliación del MCP ya publicado** sin tocar
  `gateway/agentgateway/config.yaml` ni la configuración de red.
- **FR-014**: El core en sus **dos variantes** MUST soportar el patrón reserva/captura/cancelación: la
  variante en memoria para pruebas/demo (con idempotencia por `payment_id`) y la variante real
  exponiendo las operaciones correspondientes; las pruebas offline con dobles MUST seguir en verde.
- **FR-015**: Las brechas **SEC-015** (binding registrado pero no verificado/forzado a la vuelta) y
  **SEC-016** (instrucción no registrada en el core antes de autorizar; single-shot sin reserva) MUST
  quedar registradas en `WARNING.MD` con su remediación = esta feature, y marcarse cerradas al completarla.

### Key Entities *(include if feature involves data)*

- **IntentPago (ampliado)**: estado efímero del pago en el MCP, ligado a la terna
  (`sub|azp|conversacionId`). Ya porta `payment_id`, importe, moneda, beneficiario enmascarado, origen
  (resuelto del `id_ref`). Se amplía con la **referencia de reserva** del core y los estados de ciclo de
  vida añadidos. Sigue siendo la **instancia** a la que se vincula la autorización.
- **Reserva de pago (core)**: registro en el core/`ms_cuentas` creado en la preparación (validación de
  fondos **sin** retención/hold), identificado de forma **idempotente** por `payment_id`. Guarda la
  instrucción (origen, importe, beneficiario) como fuente de verdad **durable**. Estados: registrada →
  capturada (folio) o cerrada/cancelada. La captura ejecuta con estos datos, referenciada solo por
  `payment_id`.
- **Autorización vinculada (token del AS)**: el resultado de la aprobación step-up, que acredita el
  `paymentId`, el importe y el **hash del beneficiario** aprobados. Es **material de verificación**: se
  compara contra el intento y la reserva; nunca se usa como instrucción de ejecución.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de las transferencias ejecutadas corresponden a una autorización cuyo binding
  (`paymentId`, importe, beneficiario) coincide con el pago; **ninguna** ejecución procede con un token
  que referencia otro pago o valores distintos (verificable con el caso objetivo de US1).
- **SC-002**: El 100% de las ejecuciones mueven los datos de la **fuente de verdad del banco**; ninguna
  usa datos provistos por el authorization server.
- **SC-003**: El 100% de los pagos cuya cuenta origen **no tiene fondos suficientes en la preparación**
  se detienen antes de pedir autorización. (Como la reserva no retiene fondos, una retirada concurrente
  posterior puede hacer fallar la captura; ese caso se maneja sin cargo y se audita — ver Edge Cases.)
- **SC-004**: Reintentos y reentregas con el mismo `payment_id` producen **cero** cargos duplicados y
  devuelven siempre el mismo folio.
- **SC-005**: **Cero** reservas quedan en estado pendiente sin resolución tras un desenlace terminal
  (rechazo, expiración, binding no verificado): todas se cierran/cancelan y no son capturables después.
- **SC-006**: Las brechas **SEC-015** y **SEC-016** quedan con test objetivo que pasa (dejan de estar en
  `xfail`/abiertas) al cerrar la feature.
- **SC-007**: La suite completa sigue en verde **sin red** y sin `ANTHROPIC_API_KEY`; agregar la capacidad
  **no** altera `gateway/agentgateway/config.yaml` ni la auditoría con PII.

## Assumptions

- La autorización aprobada por el AS **puede portar y exponer** su `authorization_details` (con el
  `paymentId`, el importe y el **hash del beneficiario**) de forma verificable **offline** por el MCP; en
  la ruta de prueba/demo, el doble del AS atestigua el mismo binding para que la verificación sea
  testeable sin red.
- El core/`ms_cuentas` ofrece (o se le dota de) una **semántica de registro/captura/cancelación** con
  **validación de fondos sin retención/hold** e idempotencia por `payment_id`; en el demo esto vive en el
  core **en memoria**.
- El tiempo de vida de la **reserva** se coordina con el del intento y el del step-up; **gana el menor**
  (coherente con el patrón de TTL del proyecto). El valor concreto se fija en el plan.
- El beneficiario es una cuenta **externa** (de tercero); no se valida pertenencia del beneficiario, solo
  del **origen** (patrón `[005]`/`[009]`). El binding compara el beneficiario por **hash** de la cuenta
  completa (no el enmascarado ni el número en claro); el enmascarado se sigue usando solo para **mostrar**.
- Esta feature **no** implementa por sí misma el *polling server-side* del step-up (anotado aparte); se
  apoya en el flujo de `019`, pero la **durabilidad de la instrucción** que aporta la reserva es
  condición habilitante de aquel trabajo.
- Se respeta que **abrir la URL no equivale a aprobar**: solo la autorización aprobada y **verificada**
  (US1) habilita la captura.
