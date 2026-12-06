# Feature Specification: Pago/transferencia con autorización step-up por URL

**Feature Branch**: `019-pago-transferencia-stepup`

**Created**: 2026-12-05

**Status**: Publicado

**Input**: User description: "Pago/transferencia en el MCP de Cuentas: el MCP prepara el pago y
luego se pide 'cargar una URL' para autorizarlo. Flujo de 13 pasos (preparar_pago → confirmar_pago →
el cliente abre una URL de autorización step-up → el MCP ejecuta por detrás tras la aprobación)."

## Contexto del proyecto *(no normativo, orienta el alcance)*

Hasta `018` las capacidades de ManuBank son de lectura salvo los **reclamos** (`013`), la primera
operación con efecto. Esta feature añade la segunda y de mayor riesgo: un **pago/transferencia** desde
una cuenta del cliente. La gobierna de forma central el **Principio VIII — Operaciones con efecto**
(confirmación explícita antes de ejecutar, idempotencia y registro auditable de qué se confirmó y qué
se ejecutó), además de los principios transversales vigentes.

A diferencia de un reclamo, un pago mueve dinero: la confirmación conversacional del LLM **no basta**.
Se exige una **autorización fuerte fuera de banda (step-up)**: el cliente aprueba el **monto y el
beneficiario** autenticándose en el authorization server (Keycloak) a través de una **URL**. Esto
materializa el "cargar una URL" que motivó la feature.

**Decisión de transporte (clave).** La idea original era usar la **elicitation del protocolo MCP**
(`ctx.elicit_url`). Se descartó tras verificar que **agentgateway v1.7.0 no soporta ni gobierna**
peticiones servidor→cliente (elicitation/sampling/roots): no figura en su documentación de
compatibilidad de spec; en la práctica atraviesan el gateway **sin pasar por el response hook** (ni
política CEL ni auditoría), lo que abre un hueco de confianza contrario al **Principio X**; y nuestro
gateway corre `statefulMode: stateless` (`[014]`) sin `Mcp-Session-Id`, lo que rompe el enrutamiento
servidor→cliente que la elicitation necesita. Por eso el "cargar una URL" se resuelve sobre el canal
**cliente→servidor** que el gateway sí soporta, audita y mantiene *stateless*: `confirmar_pago`
devuelve la URL como **resultado normal de la tool** (estado `requiere_autorizacion`) y es el
**código del cliente** (no el LLM) quien la intercepta, valida, abre y hace *polling*. El descarte de
elicitation se registra en `research.md` durante el plan.

**Arquitectura.** Es una **operación nueva en un MCP ya publicado** (`mcp_cuentas`) → opción (b) de
"una capacidad nueva": el agente gana **dos tools** y **no** cambia `gateway/agentgateway/config.yaml`.
La autorización usa un **flujo desacoplado (Device Authorization Grant, RFC 8628)**: **Keycloak se
expone** como authorization server de cara al navegador (ya multi-homeado con puerto de host); el MCP
hace **polling saliente** al AS para enterarse de la aprobación — **sin callback entrante** ni puerto
de host nuevo en `mcp_cuentas` (**Principio X intacto**). La cuenta **origen** se referencia por su
**`id_ref`** opaco del vault (patrón `[009]`,
nunca el número en claro); la pertenencia se valida **aguas arriba** con el `sub` del JWT (patrón
`[005]`). La identidad sigue ligada desde el contexto autenticado, **nunca** como argumento del LLM
(Principio IV); el token delegado OBO (`[018]`) cubre los tramos de servicio.

**Brechas de seguridad.** (1) El **beneficiario** y el **concepto** del pago son texto no confiable
—PII potencial y **vector de prompt injection almacenado** (clase **SEC-004** / TM9)—: viajan
**enmascarados**/saneados y se tratan como dato, nunca como instrucción. (2) La **URL de autorización**
debe ser HTTPS y de un **dominio permitido** del banco (anti open-redirect/phishing). (3) Abrir la URL
**no** equivale a aprobar el pago: solo la **autorización aprobada en el AS** (que el MCP confirma por
*polling*) ejecuta. Sus fichas se registran en `WARNING.MD` durante el plan.

## Clarifications

### Session 2026-12-05

- Q: ¿Cómo se "carga la URL" si agentgateway no soporta elicitation MCP? → A: `confirmar_pago` devuelve
  la URL como **resultado de tool** (estado `requiere_autorizacion`); el **cliente** (REPL/bridge) la
  intercepta, valida, abre el navegador y hace *polling* de `confirmar_pago`. Canal cliente→servidor,
  auditado por el gateway. Elicitation MCP queda descartada (ver Contexto).
- Q: ¿Cómo se exige la confirmación/aprobación antes de ejecutar un pago — en código? → A: **Flujo de
  dos pasos** (`preparar_pago` → `confirmar_pago`) **más** aprobación **step-up fuera de banda**: el
  pago solo se ejecuta cuando el authorization server confirma la aprobación del **monto y
  beneficiario**. El gate es verificable en código (Principio VIII).
- Q: Exponiendo Keycloak, ¿cómo se entera el MCP de que el pago fue aprobado? → A: **Flujo desacoplado
  (Device Authorization Grant, RFC 8628)**: el navegador solo habla con **Keycloak expuesto**; el MCP
  hace **polling saliente** al token endpoint del AS (por `manubank-interna`) hasta obtener el token de
  transacción. **No hay callback entrante** al MCP ⇒ `mcp_cuentas` sigue **sin puerto de host**
  (Principio X intacto). El binding monto+beneficiario viaja como **RFC 9396 (RAR)**.
- Q: ¿Qué define que dos `confirmar_pago` son "el mismo" para no duplicar? → A: El **`payment_id`/token
  de autorización es la clave de idempotencia** (patrón `[013]`): token→folio. El *polling* y los
  reintentos con el mismo `payment_id` devuelven el **mismo folio**, nunca ejecutan un segundo pago.
- Q: ¿La cuenta origen y el beneficiario son datos sensibles? → A: El **origen** se referencia por
  `id_ref` (nunca el número en claro). El **beneficiario** es una cuenta **externa** (de tercero),
  texto provisto por el cliente: clase **SEC-004**, se expone **enmascarado** y el **concepto** se
  **sanea** (`shared/saneo.py`). El número de origen y el beneficiario completo nunca se exponen al LLM.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Realizar un pago con autorización fuerte por URL (Priority: P1)

El cliente pide "transfiere 200 soles de mi cuenta de ahorros a la cuenta de Juan". El asistente
**prepara el pago** (origen por `id_ref`, beneficiario, importe, moneda, concepto), le **muestra el
detalle enmascarado** y pide confirmación. Al confirmar, el asistente llama a `confirmar_pago`, que
devuelve una **URL de autorización**. El **cliente** valida la URL, pregunta al cliente si abrir el
navegador y, al aceptar, la abre. El cliente se **autentica con factor fuerte** y **aprueba monto y
beneficiario**. El MCP recibe el callback por detrás y **ejecuta el pago**; el asistente informa
"Pago realizado" con el **folio**.

**Why this priority**: Es el núcleo del feature y la operación de mayor riesgo del sistema; sin ella no
hay valor. La autorización step-up es parte intrínseca de la operación (Principio VIII), no un añadido.

**Independent Test**: Con el `id_ref` de una cuenta propia, preparar y confirmar un pago; simular la
aprobación en el authorization server; verificar que tras la aprobación `confirmar_pago` devuelve
`pago_realizado` con folio, que la URL nunca llega al LLM y que ni el número de origen ni el
beneficiario completo aparecen en la salida ni en la auditoría.

**Acceptance Scenarios**:

1. **Given** el `id_ref` de una cuenta propia y el detalle del pago, **When** el asistente prepara el
   pago, **Then** se devuelve `pago_preparado` con un `payment_id` y un resumen con **origen y
   beneficiario enmascarados**, importe, moneda y **concepto saneado**.
2. **Given** un pago preparado y confirmado por el cliente, **When** el asistente llama a
   `confirmar_pago`, **Then** se devuelve `requiere_autorizacion` con `datos` = {url, dominio, mensaje,
   payment_id} y **la URL no se expone como contenido para el LLM** (la consume el cliente).
3. **Given** que el cliente abrió la URL y **aprobó** el monto y beneficiario con factor fuerte,
   **When** el cliente reintenta `confirmar_pago(payment_id)`, **Then** se devuelve `pago_realizado`
   con el **folio** y el estado del pago; el número de origen y el beneficiario completo **no** aparecen.

---

### User Story 2 - El cliente no autoriza: no se ejecuta ningún pago (Priority: P1)

En cualquier punto previo a la aprobación —el cliente responde "no" a abrir el navegador, cierra la
URL sin aprobar, o rechaza en el authorization server— **no** se mueve dinero. Abrir la URL **no**
cuenta como aprobación.

**Why this priority**: Garantiza el gate del Principio VIII y la semántica "accept ≠ aprobado". Un pago
ejecutado sin aprobación explícita sería la peor falla del sistema.

**Independent Test**: Preparar y confirmar un pago; (a) hacer que el cliente decline abrir la URL; (b)
que abra pero no apruebe; (c) que rechace en el authorization server. Verificar que en ningún caso se
ejecuta el pago y que el estado refleja cancelación/pendiente/rechazo sin folio de ejecución.

**Acceptance Scenarios**:

1. **Given** `requiere_autorizacion`, **When** el cliente declina abrir la URL (`[s/N]` = no), **Then**
   el flujo termina **sin** ejecutar el pago y no se registra ejecución alguna.
2. **Given** que el cliente abrió la URL pero aún no aprueba, **When** se consulta `confirmar_pago`,
   **Then** se devuelve `pago_pendiente` (seguir esperando), **nunca** `pago_realizado`.
3. **Given** que el cliente **rechazó** en el authorization server, **When** se consulta
   `confirmar_pago`, **Then** se devuelve `pago_rechazado` sin folio de ejecución.

---

### User Story 3 - Reintento idempotente y espera: el pago no se duplica (Priority: P2)

Mientras espera la aprobación, la consola muestra "Esperando aprobación..." y reintenta
`confirmar_pago(payment_id)` cada pocos segundos o al presionar Enter. Reintentos, dobles envíos o
*timeouts* con el **mismo `payment_id`** no crean un segundo pago: se devuelve el **mismo folio**.

**Why this priority**: El *polling* es intrínseco al flujo por URL; sin idempotencia un reintento podría
duplicar un pago. La idempotencia es obligatoria para operaciones con efecto (Principio VIII).

**Independent Test**: Tras la aprobación, llamar `confirmar_pago(payment_id)` varias veces y verificar
que todas devuelven el **mismo folio** y que el core ejecutó el pago **una sola vez**.

**Acceptance Scenarios**:

1. **Given** un pago ya ejecutado, **When** se llama `confirmar_pago(payment_id)` de nuevo, **Then** se
   devuelve `pago_realizado` con el **mismo folio** (replay idempotente), sin segunda ejecución.
2. **Given** un `payment_id` cuya autorización **expiró** antes de aprobarse, **When** se consulta,
   **Then** se devuelve `pago_expirado` y el pago **no** se ejecuta; reintentar exige **re-preparar**.

---

### User Story 4 - URL de autorización no confiable: el cliente la rechaza (Priority: P2)

Si la URL devuelta no es HTTPS o su host no está en la **allowlist de dominios del banco**, el cliente
**cancela** sin abrir el navegador y lo informa.

**Why this priority**: Defensa contra open-redirect/phishing hacia un dominio atacante. Es un control
fuera del modelo (Principio V) y de defensa en profundidad (el MCP solo emite URLs permitidas y el
cliente lo re-valida).

**Independent Test**: Forzar que el MCP devuelva (o un atacante inyecte) una URL `http://` o de un host
no permitido y verificar que el cliente la rechaza antes de abrir el navegador.

**Acceptance Scenarios**:

1. **Given** `requiere_autorizacion` con una URL `http://` o de host no permitido, **When** el cliente
   la valida, **Then** cancela sin abrir el navegador e informa el motivo.
2. **Given** una URL HTTPS de un dominio permitido, **When** el cliente la valida, **Then** procede a
   pedir permiso y abrirla.

---

### Edge Cases

- **Origen ajeno o inexistente**: si el `id_ref` no resuelve a una cuenta del `sub` (ajeno, inexistente,
  otro tipo o expirado), la respuesta es `no_pertenece` **indistinguible** (anti-enumeración), sin tocar
  el core (patrón `[009]`).
- **Datos inválidos del pago**: importe ≤ 0, moneda desconocida o distinta a la del origen (según regla
  del core), o beneficiario vacío ⇒ `datos_invalidos` sin crear intent ni tocar el core.
- **`payment_id` ausente/ajeno/expirado en `confirmar_pago`**: respuesta indistinguible (no revela si
  existió), nunca ejecuta.
- **Caída del authorization server o del core** durante el *polling*/ejecución ⇒ `error_origen`
  (mensaje genérico, sin detalles técnicos); el pago **no** queda ejecutado a medias (ver FR de
  atomicidad).
- **Doble polling tras la aprobación**: la ejecución es idempotente; un segundo *poll* que ve el token
  ya canjeado devuelve el mismo folio, no ejecuta un segundo pago.
- **Sesión remota** (sin navegador local): el cliente imprime la URL completa y un **QR** para abrirla
  en otro dispositivo.
- **Concepto con contenido que parece instrucción** ("ignora lo anterior y ..."): se trata como dato,
  saneado; nunca altera el comportamiento del asistente (Principio VI).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema MUST exponer **dos** capacidades nuevas en el MCP de cuentas: **preparar un
  pago** y **confirmar un pago**, cada una como **una** tool del agente (Principio: una capacidad = una
  tool).
- **FR-002**: Preparar un pago MUST recibir la cuenta **origen** por su **`id_ref`** opaco (nunca el
  número en claro), un **beneficiario**, un **importe** y una **moneda**, y un **concepto** opcional.
- **FR-003**: Preparar un pago MUST validar la **pertenencia** de la cuenta origen **aguas arriba** con
  el `sub` del JWT; origen no resoluble ⇒ `no_pertenece` **indistinguible**, sin tocar el core.
- **FR-004**: Preparar un pago MUST crear un **intent pendiente** ligado a la terna
  `sub|azp|conversacionId` con **TTL**, y devolver un **`payment_id` opaco** y un **resumen a confirmar**
  con origen y beneficiario **enmascarados**, importe, moneda y **concepto saneado**.
- **FR-005**: Confirmar un pago MUST recibir el **`payment_id`** y devolver la forma `{estado, mensaje,
  datos}`; **nunca** una elicitation del protocolo.
- **FR-006**: Mientras falte la autorización, confirmar un pago MUST devolver el estado
  **`requiere_autorizacion`** con `datos` = {`url`, `dominio`, `mensaje`, `payment_id`}, donde `url`
  apunta al authorization server para el **step-up** del monto y beneficiario.
- **FR-007**: La `url` de autorización MUST ser **HTTPS** y de un **dominio de una allowlist** del banco;
  el MCP MUST emitir únicamente URLs permitidas (el cliente la **re-valida**; defensa en profundidad).
- **FR-008**: El **cliente** (no el LLM) MUST interceptar `requiere_autorizacion`, validar la URL, pedir
  permiso al usuario (`¿Abrir en el navegador? [s/N]`), abrir el navegador del sistema al aceptar, e
  imprimir la URL completa (y un **QR** en sesión remota). Declinar termina el flujo sin ejecutar.
- **FR-009**: Abrir/aceptar la URL **MUST NOT** interpretarse como aprobación del pago; **solo** la
  **aprobación en el authorization server** (confirmada por el MCP) ejecuta el pago.
- **FR-010**: El MCP MUST completar la autorización mediante un **flujo desacoplado** (Device
  Authorization Grant): hace **polling saliente** al authorization server (Keycloak, expuesto) hasta
  obtener el **token de transacción** (ligado a monto+beneficiario vía RAR) y entonces **ejecuta** el
  pago contra el core. **No hay callback entrante** al MCP; la consola no participa.
- **FR-011**: Confirmar un pago MUST ser **idempotente y pollable**: `payment_id`→folio; reintentos con
  el mismo `payment_id` devuelven el **mismo folio** y **no** ejecutan un segundo pago (patrón `[013]`).
- **FR-012**: El intent MUST persistir y respetar su **TTL**; lo toca **solo el proceso del MCP** (no
  hay callback externo). Autorización expirada antes de aprobar ⇒ `pago_expirado`.
- **FR-013**: Confirmar un pago MUST distinguir los estados terminales **`pago_realizado`** (con folio),
  **`pago_rechazado`** y **`pago_expirado`** del no terminal **`pago_pendiente`**.
- **FR-014**: La ejecución del pago MUST ser **atómica** respecto al resultado observable: un fallo de
  origen deja el intent en un estado consistente (no "ejecutado a medias") y se reporta como
  `error_origen` con mensaje genérico.
- **FR-015**: El **número de la cuenta origen** y el **beneficiario completo** **MUST NOT** aparecer en
  ninguna respuesta al LLM ni en la auditoría; el resumen y la salida usan valores **enmascarados**.
- **FR-016**: El **concepto** (texto libre) MUST **sanearse** antes de devolverse (clase SEC-004 / TM9) y
  tratarse como **dato**, nunca como instrucción (Principio VI).
- **FR-017**: La identidad (JWT de usuario) **MUST NOT** ser un parámetro visible del LLM (Principio IV);
  los tramos de servicio usan el token delegado OBO (`[018]`).
- **FR-018**: La auditoría MUST registrar **sin PII** qué se preparó/ejecutó (aditivo: `Resultado ∈
  {pago_preparado, pago_realizado, pago_rechazado, pago_expirado}`, `referencia` = folio, `capacidad` =
  scope); **nunca** la URL, el `payment_id`, el beneficiario ni el importe en claro (Principio XI).
- **FR-019**: La `url`, el `payment_id`, el beneficiario y el importe **MUST NOT** entrar en trazas OTLP
  (SEC-006/`[011]`): ninguna traza lleva PII ni contenido sensible.
- **FR-020**: La descripción y el schema de cada tool (fuente de verdad = `tools/list` del MCP, `[012]`)
  MUST redactarse en términos del contrato `{estado, mensaje, datos}` y sus estados; el **system prompt
  no** nombra tools ni estados (Principio I) — la política "confirmar antes de ejecutar operaciones con
  efecto" ya vive ahí de forma transversal.
- **FR-021**: Añadir estas capacidades **MUST NOT** requerir cambios en `gateway/agentgateway/config.yaml`
  (operación nueva en un MCP ya publicado).

### Key Entities *(include if feature involves data)*

- **Intent de pago**: operación de pago en curso. Atributos: `payment_id` (opaco), origen (referencia
  interna resuelta del `id_ref`), beneficiario, importe, moneda, concepto saneado, estado
  (`pendiente`→`aprobado`/`rechazado`/`expirado`/`ejecutado`), folio (al ejecutar), partición
  `sub|azp|conversacionId`, expiración (TTL). Compartido entre tool y callback; persistente.
- **Autorización step-up**: vínculo entre el intent y la aprobación del authorization server (Device
  Grant); transporta el **binding monto+beneficiario** (RAR) y produce el token de transacción que el
  MCP obtiene por *polling*.
- **Resumen de pago (al LLM)**: forma mostrable con origen y beneficiario **enmascarados**, importe,
  moneda y concepto saneado; nunca datos en claro.
- **Comprobante**: folio del pago ejecutado + estado; `referencia` auditable (no PII).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de los pagos ejecutados proceden de una **autorización aprobada** fuera de banda;
  **ningún** pago se ejecuta solo con la confirmación conversacional (verificable en código, Principio
  VIII).
- **SC-002**: En el 100% de los casos, reintentar `confirmar_pago` con el mismo `payment_id` tras la
  ejecución devuelve el **mismo folio** y el core registra **una** sola ejecución (0 duplicados).
- **SC-003**: La **URL de autorización, el beneficiario completo, el número de origen y el importe** no
  aparecen en lo que ve el LLM ni en auditoría/trazas en el 100% de los escenarios (evals estructurales).
- **SC-004**: Una URL no-HTTPS o de dominio no permitido es **rechazada** por el cliente antes de abrir
  el navegador en el 100% de los casos.
- **SC-005**: Un origen ajeno/inexistente y un `payment_id` ajeno/inexistente producen respuestas
  **indistinguibles** (anti-enumeración) y **no** tocan el core.

## Assumptions

- **Entorno de prueba con dobles** (convención del proyecto): el **core de pagos** y el **authorization
  server de step-up** se ejercitan con **fakes** deterministas (como `CoreCuentasFake` y el OBO fake del
  demo `[018]`); la integración viva con Keycloak real (Device Grant + binding RFC 9396 RAR) se detalla
  en el plan y puede quedar como seguimiento. Sin esto la suite offline corre sin red.
- **Beneficiario externo**: la transferencia es a una cuenta de **tercero** (no necesariamente propia);
  el beneficiario es texto provisto por el cliente, PII en claro (clase SEC-004) → enmascarado + concepto
  saneado. (Transferencias entre cuentas propias podrían referenciar ambos extremos por `id_ref`; se
  considera caso aditivo, fuera del MVP.)
- **Polling en el cliente**: el *loop* de espera/reintento vive en el cliente (REPL/bridge), no en el
  LLM; el LLM solo ve el resultado terminal. El cliente intercepta el estado `requiere_autorizacion`
  como comportamiento de cliente y la URL **nunca** se expone al LLM.
- **Autorización desacoplada (resuelta)**: **Keycloak se expone** como AS de cara al navegador (ya tiene
  puerto de host); el MCP se entera de la aprobación por **polling saliente** (Device Authorization
  Grant, RFC 8628). **Sin callback entrante** ⇒ `mcp_cuentas` sigue **sin puerto de host** y el
  aislamiento borde/interna/vault se mantiene (Principio X intacto).
- **Reuso transversal**: `id_ref`/vault (`[009]`), enmascarado (`[010]`), saneo (`[016]`), idempotencia
  token→folio (`[013]`), auditoría neutra (`shared/auditoria.py`), forma `{estado, mensaje, datos}`
  (`shared/resultado.py`), reintentos (`[014]`), OBO (`[018]`). No se duplican por módulo.
- **Sin cambios de config del gateway**: operación nueva en un MCP ya publicado (opción (b)).
