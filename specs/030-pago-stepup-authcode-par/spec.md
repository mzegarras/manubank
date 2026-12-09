# Feature Specification: Autorización fuerte del pago por enlace (Authorization Code + PAR + RAR + PKCE), el banco como cliente

**Feature Branch**: `030-pago-stepup-authcode-par`

**Created**: 2026-12-08

**Status**: Publicado

**Input**: User description: flujo de pago con aprobación por enlace — preparar → confirmar → enlace del
borde → login fuerte federado + consentimiento con importe y beneficiario enmascarado → aprobar → el banco
verifica a la vuelta (binding del pago, identidad del dueño, nivel de autenticación, emisor, un solo uso) y,
si todo coincide, autoriza + captura en una sola transacción → el agente informa el folio.

## Contexto y problema

La feature `029` **retiró por completo** la autorización fuerte out-of-band del pago (el Device Grant y el
authorization server node) porque nunca cerró en vivo y era frágil. Esa retirada dejó el pago con **una sola
capa de confirmación** (el `payment_id` del patrón preparar/confirmar) y **sin segundo factor** — registrado
como **SEC-019** (Alta): un `confirmar_pago` con un `payment_id` válido ejecuta la transferencia sin que el
dueño apruebe *ese* pago con autenticación fuerte.

Esta feature **remedia SEC-019** re-introduciendo la autorización fuerte, pero por un **camino estándar y
cerrable**: el cliente aprueba el pago abriendo un **enlace**, se autentica con **factor fuerte** (login
federado al proveedor de identidad), ve el **importe** y el **beneficiario enmascarado**, y aprueba. La
petición de autorización se envía por **canal directo (empujada)** con el **detalle del pago**, de modo que
la aprobación queda **ligada exactamente a ese pago**; a la vuelta, **el banco verifica** que lo aprobado
coincide con la reserva, que quien aprobó es el **dueño**, que la autenticación fue **fuerte** y que la
respuesta vino del **emisor esperado y una sola vez**, y solo entonces cobra. **El banco es el cliente** de
la autorización (quien pide por canal directo, canjea y verifica); un **componente de borde fino** recibe el
navegador (el enlace y la vuelta) y relaya al banco. El MCP de cuentas **sigue sin puerto de host**.

**No** se reintroduce el Device Grant ni el authorization server retirados en `029`: la limpieza de `029`
(cero referencia a device flow / node-oidc-provider) se **mantiene**; este es un canal distinto.

## Clarifications

### Session 2026-12-08

- Q: ¿Quién es el cliente de la autorización y quién recibe al navegador? → A: el **banco (core)** es el
  cliente OAuth (empuja la petición por canal directo, canja el código, verifica el token y captura
  atómicamente); un **componente de borde fino** (`pagos.manubank.test`) recibe el navegador (enlace +
  vuelta) y **relaya** al banco. Quien pide (banco) ≠ quien aprueba (el cliente en su navegador) ≠ quien
  emite (el authorization server). El MCP de cuentas no participa del canal del navegador y sigue sin puerto.
- Q: ¿Se reintroduce el Device Grant / el AS node retirados en `029`? → A: **No**. Canal nuevo (Authorization
  Code con petición empujada por canal directo + binding del detalle + prueba de posesión). La limpieza de
  `029` se conserva; no vuelve ninguna referencia a device flow ni a node-oidc-provider.
- Q: ¿Cómo se trata la exigencia de autenticación fuerte (`acr`) del autorizador en el demo? → A: el banco
  **verifica el `acr`** del token a la vuelta (fail-closed); como el IdP del demo ofrece un solo nivel, la
  exigencia **real de MFA** queda como **residual documentado** (ficha `SEC-NNN`) y el caso "nivel de
  autenticación insuficiente ⇒ no captura" se prueba con un **doble** (token con `acr` bajo), no en vivo.
- Q: ¿Cuál es la superficie pública del borde de pagos? → A: **exactamente dos** puntos de entrada (el enlace
  por pago + la vuelta de la aprobación), expuestos a través de un **reverse proxy (nginx)** que termina TLS
  `*.manubank.test`; es criterio medible y define el alcance de la ficha SEC del borde.
- Q: ¿Cómo se liga el detalle del pago si Keycloak no soporta RAR nativo (node-oidc-provider descartado en
  `029`, extensión Java de `026` revertida)? → A: **Keycloak como AS** (reusado; auth-code + PAR + PKCE +
  private_key_jwt + `acr` + `iss` nativos) con **binding del lado del banco**: el banco liga la autorización a
  la reserva por su **mapa marca-de-correlación↔reserva** (servidor) y **muestra el importe/beneficiario en su
  propia página**; el importe/beneficiario **no** se envían al AS. Se **adaptan FR-004/FR-005/FR-006(a)** (el
  banco atestigua el detalle, no el token) y se registra el **residual** de que el AS no atestigua
  importe/beneficiario (ficha SEC).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El cliente aprueba el pago desde un enlace y el pago se completa (Priority: P1)

Tras pedir una transferencia al agente, el cliente ve el resumen (importe + beneficiario enmascarado) y
confirma; recibe un **enlace del banco**, lo abre, se autentica con **factor fuerte**, revisa el importe y
el beneficiario enmascarado de **ese** pago y aprueba. Vuelve a la consola y el agente le confirma que el
pago se realizó, con su folio.

**Why this priority**: Es el objetivo central — completar una transferencia **end-to-end con aprobación
fuerte**, cerrando la brecha SEC-019 que dejó `029`. Entrega el valor por sí sola.

**Independent Test**: Preparar un pago, confirmar, abrir el enlace, autenticarse y aprobar con el dueño de la
cuenta, y verificar que el banco captura (folio + débito durable) y que el agente informa `pago_realizado`.

**Acceptance Scenarios**:

1. **Given** un pago preparado y confirmado, **When** el cliente abre el enlace, se autentica con factor
   fuerte y aprueba, **Then** el banco autoriza y captura **una sola vez** y el agente informa el pago como
   realizado con su folio.
2. **Given** la pantalla de aprobación, **When** el cliente la revisa, **Then** ve el importe y el
   beneficiario **enmascarado** de **ese** pago (consentimiento informado).
3. **Given** un pago confirmado aún no aprobado, **When** el agente consulta el avance, **Then** recibe
   `pago_pendiente` y **no** se toca el saldo.
4. **Given** el cliente rechaza o cierra la pantalla, **When** vence la reserva, **Then** no se captura y la
   reserva se cierra (`pago_expirado`).

---

### User Story 2 - La aprobación vale solo para ese pago y solo si la hace el dueño (Priority: P1)

La aprobación autoriza **exactamente** ese pago (identificador + importe + moneda + beneficiario) y debe
hacerla **la misma persona** dueña de la cuenta, con **autenticación fuerte**. Un enlace reenviado a un
tercero, un detalle alterado, una respuesta reutilizada, repetida o de un emisor distinto **no** producen
cobro.

**Why this priority**: Es la doble garantía (qué se autoriza y quién lo autoriza) que justifica el step-up y
que cierra SEC-019/SEC-015. Sin ella, re-introducir el enlace no aportaría seguridad.

**Independent Test**: Aprobar con el dueño y el detalle correcto ⇒ captura. Aprobar con otra identidad,
alterar el detalle, reutilizar la aprobación para otro pago, reenviar la vuelta dos veces, o simular un
emisor distinto ⇒ no captura.

**Acceptance Scenarios**:

1. **Given** un enlace reenviado, **When** lo aprueba una identidad distinta del dueño del pago, **Then** el
   banco **no** captura (`pago_no_autorizado`).
2. **Given** una aprobación del pago A, **When** se intenta usar para el pago B, **Then** no captura.
3. **Given** una vuelta cuyo detalle (identificador/importe/moneda/beneficiario) no coincide con la reserva,
   **When** el banco la procesa, **Then** no autoriza y la reserva se cierra (fail-closed).
4. **Given** una vuelta repetida o fuera de vigencia, o con una marca de correlación ya usada, **When** llega
   al banco, **Then** no aprueba de nuevo ni duplica el cobro.
5. **Given** una vuelta cuyo emisor no es el authorization server esperado, **When** el banco la verifica,
   **Then** la rechaza (no captura).
6. **Given** una aprobación sin el nivel de autenticación fuerte exigido, **When** el banco la verifica,
   **Then** no captura.

---

### User Story 3 - La frontera de confianza no cambia (Priority: P2)

El MCP de cuentas sigue **sin puerto de host**; el agente ve las **mismas dos herramientas**; el modelo
**nunca** ve el enlace (lo intercepta el cliente del agente); el componente de borde que recibe el navegador
**no** es un destino del Gateway de agentes y solo alcanza al banco; el banco no se expone al agente.

**Why this priority**: Protege los Principios IV, VIII y X. Depende de US1.

**Independent Test**: Inspeccionar la topología y los contratos: el MCP no publica puertos; el borde de pagos
no figura como target del gateway y solo alcanza al banco; el schema de las tools y el system prompt no
cambian de forma; el enlace no aparece en el contexto del modelo.

**Acceptance Scenarios**:

1. **Given** el stack levantado, **When** se inspecciona la red, **Then** el MCP de cuentas no expone puertos
   y el borde de pagos solo alcanza al banco (no al vault ni a otros MCP) y no es target del gateway.
2. **Given** una transferencia, **When** se revisa lo que recibe el modelo, **Then** el enlace no está en su
   contexto (lo intercepta el cliente, validando HTTPS + dominio permitido).

---

### User Story 4 - El cobro es idempotente y robusto a fallos (Priority: P3)

Reintentos del agente durante o después de la aprobación, doble apertura del enlace, o caídas transitorias no
producen doble cargo ni dejan el pago a medias.

**Why this priority**: Robustez operativa de una operación que mueve dinero (Principio VIII). Depende de US1.

**Independent Test**: Repetir la confirmación y reabrir el enlace; verificar un solo folio y un solo débito;
simular caída del banco/authorization server y verificar un estado de error genérico sin cobro parcial.

**Acceptance Scenarios**:

1. **Given** un pago ya capturado, **When** el agente vuelve a confirmar, **Then** recibe el **mismo folio**
   sin segundo cargo.
2. **Given** el banco o el authorization server no disponibles, **When** se intenta autorizar o capturar,
   **Then** el agente recibe un error genérico (sin detalles técnicos) y no hay cobro parcial.

---

### Edge Cases

- **Enlace abierto tras vencer la reserva**: el borde muestra un mensaje claro de expiración; no se inicia la
  autorización.
- **Enlace abierto dos veces / en dos dispositivos**: solo una aprobación surte efecto (marca de correlación
  de un solo uso).
- **Vuelta directa al punto de retorno sin haber iniciado el flujo** (sin marca de correlación válida): se
  rechaza sin efecto y se audita.
- **Respuesta sin el detalle del pago** (extensión del authorization server mal configurada): no se autoriza
  (fail-closed); nunca se cobra sin verificar el binding.
- **El beneficiario en claro nunca llega al authorization server ni al enlace**: solo su hash y el valor
  enmascarado.
- **La prueba de aprobación es material de verificación, nunca la instrucción**: el banco ejecuta con la
  instrucción **guardada** en la reserva, no con datos reenviados en la vuelta.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El pago DEBE exigir **autorización fuerte out-of-band** antes de cobrar: tras preparar y
  confirmar, el cliente aprueba abriendo un **enlace** y autenticándose con **factor fuerte**; sin esa
  aprobación verificada, el banco NO captura. (Remedia SEC-019.)
- **FR-002**: `confirmar_pago` DEBE devolver `requiere_autorizacion` con el **enlace** (y datos mostrables no
  sensibles) la primera vez, y resolverse **consultando el avance** hasta un estado terminal: `pago_pendiente`
  mientras no se aprueba, `pago_realizado` (con folio) al capturar, `pago_rechazado`/`pago_expirado` en los
  cierres. El contrato `{estado, mensaje, datos}` se conserva.
- **FR-003**: El **enlace** DEBE ser una referencia **opaca** al pago (sin importe, beneficiario ni datos del
  pago más allá del identificador opaco); DEBE pasar la verificación del cliente del agente (HTTPS + dominio
  en lista permitida) y **NO** DEBE entrar al contexto del modelo (lo intercepta el cliente, como en `019`).
- **FR-004**: La autorización DEBE quedar **ligada al pago exacto por el banco**: el banco genera una **marca
  de correlación de un solo uso** y la guarda **junto a la reserva** (lado servidor, nunca al navegador), e
  inicia la petición al authorization server por **canal directo (empujada)** autenticándose con una
  **credencial que no sea un secreto compartido en claro** y protegiendo la vuelta con **prueba de posesión**.
  El importe/beneficiario del pago **NO** DEBEN enviarse al authorization server (se quedan en la reserva del
  banco; refuerza SEC-004): el binding del detalle lo sostiene el **mapa marca-de-correlación↔reserva** del
  banco, no el token.
- **FR-005**: Antes de la autenticación fuerte, el cliente DEBE ver el **importe** y el **beneficiario
  enmascarado** del pago en la **página del banco** (el borde, que los toma de la reserva — fuente de verdad);
  la aprobación DEBE exigir **autenticación fuerte** del cliente (login **federado** al proveedor de identidad,
  con nivel de autenticación verificable).
- **FR-006**: A la vuelta, el banco DEBE verificar **offline**, fail-closed, **antes** de cobrar: (a) el
  **binding** — la marca de correlación existe, **está ligada a esta reserva** y la reserva no cambió
  (`020`/SEC-015); (b) la **identidad** — quien aprobó es el **dueño** del pago (`sub` del token == dueño,
  `025`); (c) el **nivel de autenticación** (`acr`) alcanza el exigido; (d) el **emisor** esperado de la
  respuesta; (e) la marca de correlación **no** se ha usado (se marca como usada). Si algo no coincide, NO DEBE
  autorizar y la reserva DEBE cerrarse.
- **FR-007**: El estado **autorizado** DEBE vivir en la **reserva del banco** (fuente de verdad), no en
  memoria del MCP; el banco DEBE **autorizar y capturar en una sola transacción** (revalidar fondos, debitar
  el origen, generar folio, dejar la reserva capturada) y DEBE rechazar la captura de una reserva no
  autorizada. La **prueba de aprobación** se descarta tras verificar; no se conserva.
- **FR-008**: El flujo DEBE ser **idempotente y de un solo uso** por pago (`payment_id→folio`, replay ⇒ mismo
  folio, sin doble cargo); el estado temporal de la solicitud DEBE **vencer con la reserva**.
- **FR-009**: El MCP de cuentas DEBE permanecer **sin puerto de host**; el componente de borde que recibe el
  navegador **NO** DEBE ser target del Gateway de agentes ni alcanzar el vault u otros MCP (solo el banco); el
  banco no DEBE exponerse al agente ni al gateway. La superficie pública del borde DEBE limitarse a
  **exactamente dos** puntos de entrada (el enlace por pago + la vuelta de la aprobación), expuestos a través
  de un **reverse proxy (nginx)** que termina TLS; NO DEBE exponer ningún otro endpoint público.
- **FR-010**: Cada inicio, aprobación, rechazo, vuelta inválida y captura DEBE auditarse **sin PII**: nunca el
  enlace, el importe, el beneficiario, el código, la prueba de aprobación ni la marca de correlación; sí el
  folio (referencia) y la capacidad (scope).
- **FR-011**: La limpieza de `029` DEBE **mantenerse**: NO DEBE reaparecer ninguna referencia al **Device
  Authorization Grant** ni a **node-oidc-provider** en código/configuración; este canal es el **único**
  mecanismo de aprobación fuerte.
- **FR-012**: Las brechas DEBEN actualizarse en `WARNING.MD`: **cerrar SEC-019** y **re-cerrar SEC-015** (y el
  refuerzo de identidad de `025`); registrar con ID `SEC-NNN` las brechas que introduzca el entorno de prueba
  (superficie pública del borde, TLS del demo, credencial del cliente, y cualquier dependencia *preview* del
  authorization server).

### Key Entities *(include if feature involves data)*

- **Enlace de aprobación**: referencia opaca a un pago preparado; es lo único que viaja al cliente.
- **Solicitud de autorización**: estado temporal por pago (marca de correlación + prueba de posesión), de un
  solo uso y con vigencia corta (vence con la reserva).
- **Reserva (banco)**: la instrucción de pago registrada; gana el estado **autorizada** y **quién** la
  autorizó; es la fuente de verdad del cobro.
- **Detalle del pago**: identificador + importe + moneda + **hash** del beneficiario, ligado a la aprobación.
- **Prueba de aprobación**: lo que emite el authorization server; es **verificación, nunca instrucción**.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Una transferencia se completa **end-to-end** (enlace → login fuerte → aprobación → captura con
  débito durable) y el agente informa el folio.
- **SC-002**: El **100%** de las capturas corresponde a una reserva **autorizada** cuyo detalle coincide con
  lo aprobado y cuya aprobación la hizo el **dueño** con autenticación fuerte.
- **SC-003**: Aprobación por otra identidad, detalle alterado, reutilización, vuelta repetida, marca de
  correlación ya usada, emisor distinto o nivel de autenticación insuficiente ⇒ **100%** de no-captura.
- **SC-004**: **0** puertos publicados por el MCP de cuentas; **0** cambios en el system prompt; el contrato
  `{estado, mensaje, datos}` de las dos herramientas de pago se conserva.
- **SC-005**: El enlace aparece **0** veces en el contexto del modelo y en la auditoría.
- **SC-006**: **0** referencias a Device Grant / node-oidc-provider en código/configuración (se mantiene la
  limpieza de `029`).
- **SC-007**: El cliente completa la aprobación en **menos de 1 minuto** desde que abre el enlace.
- **SC-008**: **SEC-019 cerrada** y **SEC-015 re-cerrada** en `WARNING.MD`, con sus pruebas objetivo en verde.
- **SC-009**: El borde de pagos expone **exactamente 2** puntos de entrada públicos (enlace + vuelta) a través
  del reverse proxy; **0** endpoints públicos adicionales.
- **SC-010**: El banco **verifica el `acr`** a la vuelta (una aprobación con nivel de autenticación por debajo
  del exigido ⇒ **no captura**, verificado con un doble); la exigencia **real de MFA** en el IdP del demo
  queda como **residual** registrado en `WARNING.MD`.

## Assumptions

- **El banco (core) es el cliente** de la autorización: empuja la petición por canal directo, canjea el
  código, verifica la prueba de aprobación **offline** y **autoriza + captura** en una transacción. Un
  **componente de borde fino** (`pagos.manubank.test`, TLS del demo) recibe el navegador (enlace + vuelta) y
  **relaya** al banco por polling/llamada saliente; el banco **no** expone puerto al agente/gateway y el MCP
  sigue **sin puerto de host** (Principio X). Quien pide ≠ quien aprueba ≠ quien emite.
- **Superficie del borde por reverse proxy (nginx)**: los **dos** puntos de entrada públicos del borde (el
  enlace por pago y la vuelta de la aprobación) se exponen a través de un **nginx** que termina TLS
  `*.manubank.test`; no hay más endpoints públicos. El nginx es el único punto expuesto al navegador del borde.
- **Autenticación fuerte (`acr`) en el demo**: el banco verifica el `acr` del token a la vuelta (fail-closed),
  pero el IdP del demo (Keycloak) ofrece un **solo nivel**; por eso la exigencia **real de MFA** se acepta
  como **residual documentado** (ficha SEC nueva) y el caso "nivel insuficiente ⇒ no captura" se prueba con un
  **doble** (token con `acr` por debajo del exigido), no en vivo.
- **Flujo estándar sobre Keycloak**: Authorization Code con **petición empujada por canal directo (PAR, RFC
  9126)**, **prueba de posesión del código (PKCE, RFC 7636)**, **cliente autenticado sin secreto compartido en
  claro (private_key_jwt, RFC 7523)**, **verificación del emisor de la vuelta (RFC 9207)** y **verificación del
  access token (RFC 9068)**; nivel de autenticación fuerte por `acr`. El authorization server es **Keycloak**
  (ya en el stack, identidad del sistema); como Keycloak **no** soporta RAR nativo (RFC 9396) y las dos vías
  que lo daban quedaron descartadas (node-oidc-provider en `029`, extensión Java en `026` revertida), el
  **binding del detalle lo sostiene el banco** (mapa marca-de-correlación↔reserva), **no** el token; el AS no
  recibe importe/beneficiario.
- **Identidad del autorizador**: como el **mismo realm de Keycloak** emite el JWT de usuario y el token de
  step-up, y el cliente se autentica como sí mismo (no hay brokering/federación externa como en `025`), el
  `sub` del token de step-up **coincide nativamente** con el dueño del pago; el match (`025`) se verifica igual.
- Se **reutiliza** la verificación de binding de `020` y el match de identidad de `025`; cambia **dónde**
  corre (en el banco, a la vuelta) y se añaden las comprobaciones de emisor, nivel de autenticación y marca de
  correlación de un solo uso.
- Reaparecen los estados que `029` había retirado (`requiere_autorizacion`, `pago_pendiente`, `pago_rechazado`)
  y el **wrapper del agente** vuelve a interceptar el enlace para `confirmar_pago` (deja de ser routing puro),
  **sin** nombrar tools en el system prompt (Principio I) y **sin** exponer el enlace al modelo.
- Las pruebas corren **sin red** con dobles (como exige `024`); el flujo vivo se verifica por quickstart.
- El enlace se abre en navegador (consola o canal externo). La aprobación por aviso en la app del banco (CIBA)
  queda **fuera de alcance**.
- **Entorno**: solo prueba; TLS del demo en `*.manubank.test`, con la lista permitida estricta del cliente.
- **Alcance**: solo `mcp-cuentas`.

## Dependencies

- `019` (preparar/confirmar + interacción de enlace del cliente), `020` (binding + reserva/captura), `021`/
  `023` (core real), `025` (match de identidad del autorizador), `029` (retiró el step-up previo; esta feature
  lo **supersede** re-introduciéndolo por un camino distinto, conservando la limpieza de `029`).
- `WARNING.MD`: **SEC-019** (se cierra), **SEC-015** (se re-cierra, ahora con binding del lado del banco);
  entradas nuevas para: la superficie del borde de pagos (nginx + los dos endpoints) y su TLS self-signed del
  demo; la credencial del cliente; la **exigencia de `acr`/MFA aceptada como residual** en el IdP del demo; y
  el **residual de que el AS no atestigua importe/beneficiario** (binding sostenido por el banco, no por el
  token).
