# Feature Specification: Identidades de servicio (agente y MCPs) y de usuario con un authorization server (Keycloak)

**Feature Branch**: `017-keycloak-identidades`

**Created**: 2026-12-03

**Status**: Publicado (US1 entregada — cierra SEC-011; US2/US3 —tramos de app-token: política JWT del gateway, middleware del MCP, scope del vault— quedan como seguimiento)

**Input**: User description: "Necesito agregar keycloak y darle al agente una identidad y también a los MCP. El usuario también debe recibir/generar un jwt y pasarlo al agente pero sin pasar por el modelo."

## User Scenarios & Testing *(mandatory)*

Hoy la plataforma no tiene un **authorization server**: el JWT del usuario se acepta **sin verificar
la firma** cuando no hay secreto (identidad autoafirmada, `sub` forjable, `exp` ignorado — **SEC-011**,
Alta), y los tramos entre servicios (agente→gateway, gateway→MCP, MCP→vault) se apoyan en el
**aislamiento de red** porque **no hay quién emita ni firme un token de aplicación** (**SEC-002**,
**SEC-005**, ambas Media, "Aceptadas (temporal)"). El objetivo rector del proyecto es identificar y
**cerrar** brechas de seguridad; esta feature introduce un authorization server (**Keycloak**) que da
**identidad propia** a cada componente (el agente, cada MCP y el vault) y permite emitir y **verificar
criptográficamente** tanto el **JWT del usuario** como los **tokens de aplicación** entre servicios.

Se preserva el invariante central del proyecto: el **JWT del usuario nunca pasa por el modelo**
(Principio IV). El usuario (o el borde que lo representa) **obtiene su JWT del authorization server** y
lo entrega al agente **fuera de banda**; el agente lo liga a la petición por contexto (patrón
`ContextVar` ya existente) y **nunca** lo expone como argumento visible al LLM ni en el prompt.

### User Story 1 - El usuario tiene una identidad verificable emitida por el authorization server y el modelo nunca la ve (Priority: P1)

Como plataforma ManuBank, quiero que el JWT del usuario lo **emita y firme** un authorization server
(Keycloak) y que la frontera lo **verifique criptográficamente** (firma, expiración, emisor y
audiencia) antes de resolver cualquier dato, de modo que la identidad que sostiene toda la pertenencia
(`sub`/`azp`/`conversacionId`) deje de ser autoafirmada; y quiero que ese JWT llegue al agente **fuera
de banda**, sin pasar por el modelo en ningún momento.

**Why this priority**: Cierra **SEC-011** (severidad Alta, la brecha más sistémica: toda la pertenencia
—filtrado por `sub` en el core, partición del vault, ligazón del token de reclamos— descansa hoy sobre
una identidad no verificada). Entrega valor por sí sola: con solo esta historia, un `sub` forjado o un
JWT expirado dejan de ser aceptados. Mantiene intacto el Principio IV (el JWT no es visible al LLM).

**Independent Test**: Se puede probar de forma aislada presentando a la frontera (a) un JWT válido
emitido por el authorization server (se acepta y resuelve la pertenencia), (b) un JWT con firma
inválida o emisor/audiencia incorrectos (se rechaza con `no_autenticado`), (c) un JWT expirado (se
rechaza), y verificando con una eval estructural que el JWT **no** aparece en el schema de ninguna tool
ni en el contexto que ve el modelo.

**Acceptance Scenarios**:

1. **Given** un JWT de usuario emitido por el authorization server con firma, emisor y audiencia
   correctos y no expirado, **When** el agente invoca una capacidad, **Then** la frontera lo acepta,
   extrae la terna `sub`/`azp`/`conversacionId` y resuelve la pertenencia como hasta ahora.
2. **Given** un JWT con firma inválida (o `sub` manipulado sin re-firmar), **When** llega a la
   frontera, **Then** se rechaza con `no_autenticado` **sin** consultar el core ni el vault.
3. **Given** un JWT **expirado** (o aún no válido, `nbf` futuro), **When** llega a la frontera,
   **Then** se rechaza con `no_autenticado`.
4. **Given** un JWT cuyo emisor (`iss`) o audiencia (`aud`) no corresponde al authorization server /
   cliente esperado, **When** llega a la frontera, **Then** se rechaza con `no_autenticado`.
5. **Given** la feature implementada, **When** se inspecciona el schema de cada tool y el contexto del
   modelo, **Then** el JWT del usuario **no** aparece como parámetro ni en el prompt (se liga fuera de
   banda, Principio IV).

---

### User Story 2 - El agente tiene identidad de servicio propia y el borde la verifica (Priority: P2)

Como plataforma ManuBank, quiero que el **agente** autentique su propio egress (hacia el gateway, tanto
para el modelo como para las herramientas) presentando un **token de aplicación firmado** obtenido del
authorization server con su **identidad de servicio** (flujo cliente-a-servicio), y que el borde
**verifique** ese token, de modo que la autenticación de borde deje de depender de una credencial
estática sin emisor.

**Why this priority**: Cierra la parte de "no hay authorization server que emita/firme el token de
aplicación" de **SEC-002** en el **tramo de borde** (agente→gateway, rutas LLM y MCP). El JWT del
usuario sigue viajando como identidad extremo a extremo, **separado** del token de aplicación (que
viaja en `Authorization`): dos credenciales con dos propósitos (servicio vs. usuario), nunca
confundidas.

**Independent Test**: Se puede probar aislando el borde: una petición del agente **con** token de
aplicación válido del authorization server pasa; una **sin** token (o con token no firmado por el
authorization server / audiencia incorrecta) es rechazada en el borde **antes** de alcanzar cualquier
MCP o el modelo.

**Acceptance Scenarios**:

1. **Given** el agente con su identidad de servicio registrada en el authorization server, **When**
   arranca y necesita llamar al gateway, **Then** obtiene un token de aplicación firmado y lo presenta
   en `Authorization`.
2. **Given** una petición al borde **sin** token de aplicación o con uno no verificable, **When**
   llega al gateway, **Then** se rechaza en el borde sin exponer el MCP ni el modelo.
3. **Given** una petición al borde con token de aplicación válido **y** JWT de usuario, **When** se
   procesa, **Then** ambas credenciales se tratan por separado: el token de aplicación autentica al
   **servicio**, el JWT autentica al **usuario**, y el JWT no viaja en `Authorization`.

---

### User Story 3 - Cada MCP y el vault tienen identidad de servicio y los tramos internos se autentican (Priority: P2)

Como plataforma ManuBank, quiero que **cada MCP** (cuentas, tarjetas, reclamos) y el **vault de
tokenización** tengan su **propia identidad de servicio** en el authorization server, y que los tramos
internos —gateway→MCP y MCP→vault— se autentiquen con un **token de aplicación firmado y verificado**
(con **scopes** de mínimo privilegio, p. ej. `tokens:{tipo}:{emitir|resolver}` para el vault), de modo
que la confianza deje de apoyarse **solo** en el aislamiento de red.

**Why this priority**: Cierra la parte de "no hay authorization server" de **SEC-002** (tramo
gateway→MCP) y **SEC-005** (tramo MCP→vault, incluida la resolución de `id_ref` de `[009]`). Cada
componente opera con **mínimo privilegio** (Principio X): el vault exige el scope de tipo que el token
declare y verifica su firma/audiencia, y un MCP sin la identidad/scope adecuado no puede emitir ni
resolver.

**Independent Test**: Se puede probar aislando el vault: una llamada de un MCP **con** token de
aplicación válido y el scope correcto resuelve/emite; una llamada **sin** token verificable, o con un
token **sin** el scope del tipo solicitado, es rechazada por el vault (ya no "modo relajado").

**Acceptance Scenarios**:

1. **Given** un MCP con su identidad de servicio y el scope `tokens:cuenta:resolver`, **When** resuelve
   un `id_ref` de cuenta contra el vault, **Then** el vault verifica el token de aplicación y su scope y
   responde; la partición por terna `sub|azp|conversacionId` se mantiene.
2. **Given** un llamador interno **sin** token de aplicación verificable, **When** invoca al vault,
   **Then** el vault lo rechaza (deja de confiar solo en la red).
3. **Given** un token de aplicación **sin** el scope del tipo solicitado (p. ej. intenta `resolver`
   un tipo que no tiene autorizado), **When** llama al vault, **Then** se rechaza por falta de scope.
4. **Given** el tramo gateway→MCP, **When** el gateway invoca un MCP, **Then** presenta un token de
   aplicación verificable por el MCP; una invocación directa al MCP sin ese token es rechazada.

---

### Edge Cases

- **Authorization server no disponible** (caído o inalcanzable al validar/obtener token): la frontera
  NO DEBE degradar a "aceptar sin verificar"; una verificación de JWT de usuario que no puede
  completarse se resuelve como `no_autenticado`, y un token de aplicación que no puede obtenerse hace
  que el egress del servicio falle de forma segura (fail-closed), nunca abriendo el acceso.
- **Clave de firma rotada (rotación de JWKS)**: la frontera DEBE poder descubrir/actualizar las claves
  públicas de verificación del authorization server sin reconfiguración manual, de modo que un JWT
  firmado con una clave nueva se verifique correctamente.
- **Token de aplicación expirado**: el servicio DEBE renovarlo (o re-obtenerlo) antes de usarlo; un
  token caducado se trata como ausente (se rechaza en el destino).
- **Confusión de credenciales**: un JWT de usuario presentado como token de aplicación (o viceversa) DEBE
  rechazarse; cada frontera valida la credencial del **tipo** que le corresponde (servicio vs. usuario).
- **Entorno sin authorization server (solo pruebas unitarias/offline)**: el modo de prueba actual
  (JWT sin verificar) queda **confinado tras un flag explícito de prueba**; no es el camino por defecto.
  Un servicio en entorno **no-prueba** sin verificación configurada **no arranca** (fail-closed de
  arranque, FR-011).
- **`alg=none` / confusión de algoritmo**: la verificación DEBE fijar el algoritmo esperado y rechazar
  `none`, igual que ya hace la ruta con secreto.

## Clarifications

### Session 2026-12-03

- Q: In the composed/test environment, how does the user's JWT get minted so the agent receives it out-of-band? → A: A tiny test helper/edge obtains a user token from Keycloak (direct-grant client in the test realm) and hands it to the agent boundary; the agent never handles user credentials and no login UI is built.
- Q: How should the frontier verify tokens — local JWKS or online introspection? → A: Offline verification against cached JWKS public keys, auto-refreshed on rotation; no per-request call to Keycloak (applies to both user JWTs and service app-tokens).
- Q: Which trust-boundary hops must enforce a verified service app-token in this feature? → A: All three — agent→gateway, gateway→MCP, and MCP→vault — closing the authorization-server part of SEC-002 and SEC-005 fully (mTLS/secret rotation remain deferred).
- Q: Outside test mode, should a service refuse to start without token verification configured, or only reject at runtime? → A: Fail-closed at boot in non-test environments (refuse to start without a configured issuer/JWKS); the unverified path stays confined to an explicit test flag.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: La plataforma DEBE incorporar un **authorization server** (Keycloak) como nuevo componente,
  que emita y firme tokens (JWT de usuario y tokens de aplicación de servicio) y publique sus claves de
  verificación.
- **FR-002**: El **JWT del usuario** DEBE ser emitido por el authorization server e incluir la terna
  requerida (`sub`, `azp`, `conversacionId`) que la plataforma ya usa para pertenencia y partición.
- **FR-003**: La frontera DEBE **verificar criptográficamente** el JWT del usuario —firma, expiración
  (`exp`), validez temporal (`nbf`), **emisor** (`iss`) y **audiencia** (`aud`)— contra las claves
  públicas del authorization server, **antes** de consultar el core o el vault. Un JWT que no verifica
  (firma inválida, expirado, emisor/audiencia incorrectos, ausente) ⇒ `no_autenticado`, sin tocar
  sistemas aguas abajo.
- **FR-004**: La verificación DEBE fijar el algoritmo de firma esperado y **rechazar `alg=none`** y la
  confusión de algoritmo.
- **FR-005**: El JWT del usuario DEBE llegar al agente **fuera de banda** (ligado por contexto de la
  petición, patrón `ContextVar`), NO DEBE ser un argumento de ninguna tool visible al LLM ni aparecer
  en el system prompt (Principio IV), y NO DEBE viajar en la cabecera `Authorization` (reservada al
  token de aplicación).
- **FR-006**: El **agente** DEBE tener una **identidad de servicio** registrada en el authorization
  server y obtener de él un **token de aplicación firmado** (flujo de credenciales de cliente) para
  autenticar su egress hacia el gateway (rutas de modelo y de herramientas).
- **FR-007**: **Cada MCP** (cuentas, tarjetas, reclamos) y el **vault de tokenización** DEBEN tener su
  **propia identidad de servicio** en el authorization server (una identidad por componente, mínimo
  privilegio, Principio X).
- **FR-008**: El tramo **gateway→MCP** DEBE autenticarse con un **token de aplicación verificable** por
  el MCP; una invocación directa a un MCP sin ese token DEBE ser rechazada (deja de depender solo del
  aislamiento de red — cierra la parte de authorization-server de SEC-002).
- **FR-009**: El tramo **MCP→vault** DEBE presentar un **token de aplicación firmado**, y el vault DEBE
  **verificarlo** (firma/audiencia) y **exigir el scope de tipo** correspondiente
  (`tokens:{tipo}:{emitir|resolver}`) para emitir o resolver referencias, en lugar del "modo relajado"
  actual (cierra la parte de authorization-server de SEC-005). La partición por terna
  `sub|azp|conversacionId` se mantiene.
- **FR-010**: El **token de aplicación** y el **JWT de usuario** DEBEN tratarse como credenciales
  distintas con propósitos distintos (servicio vs. usuario) y NO DEBEN confundirse: cada frontera valida
  el tipo que le corresponde; presentar uno en lugar del otro se rechaza.
- **FR-011**: La obtención y verificación de tokens DEBE ser **fail-closed**, en dos niveles: (a) **en
  arranque**, un servicio en entorno **no-prueba** DEBE **negarse a iniciar** si no tiene configurada la
  verificación (emisor/JWKS del authorization server), en lugar de degradar silenciosamente a la ruta
  "sin verificar"; el camino sin verificar queda confinado a un **flag explícito de prueba**; (b) **en
  ejecución**, si el authorization server no está disponible, la verificación del JWT de usuario que no
  puede completarse ⇒ `no_autenticado`, y un servicio que no puede obtener su token de aplicación falla
  de forma segura (no abre el acceso).
- **FR-012**: La frontera DEBE verificar los tokens **offline** contra las **claves públicas (JWKS)**
  publicadas por el authorization server, cacheándolas y **tolerando la rotación** (refresco automático
  de claves) sin reconfiguración manual ni una llamada por petición a Keycloak; esto aplica tanto al JWT
  de usuario como al token de aplicación de servicio.
- **FR-013**: La feature NO DEBE cambiar el **system prompt** (Principio I) ni la forma del resultado
  `{estado, mensaje, datos}` (Principio III); reutiliza el estado `no_autenticado` existente (sin
  estados nuevos para el fallo de identidad).
- **FR-014**: La **auditoría** DEBE seguir sin PII (Principio XI): identidad hasheada, nunca el `sub` en
  claro ni los tokens; un intento rechazado por identidad/credencial se audita sin revelar la credencial.
- **FR-015**: Las **evals** obligatorias (Principio IX) DEBEN cubrir identidad: JWT válido aceptado,
  firma inválida/expirado/emisor-audiencia incorrectos rechazados, y la eval estructural que afirma que
  el JWT no es visible al modelo (Principio IV).
- **FR-016**: El authorization server y las identidades de servicio DEBEN respetar la **topología de
  redes** y el Principio X: el vault y el core **no** se exponen al agente ni al gateway; el
  authorization server **no** es target del gateway (no es una capacidad del agente).

### Key Entities *(include if feature involves data)*

- **Authorization server (Keycloak)**: componente nuevo que emite y firma tokens y publica sus claves de
  verificación (JWKS); define el **realm**, las identidades de servicio (clientes) y los scopes. No es
  una capacidad del agente (no se publica en el gateway).
- **Identidad de servicio (cliente)**: representación de un componente (agente, MCP de cuentas, MCP de
  tarjetas, MCP de reclamos, vault) en el authorization server; obtiene **tokens de aplicación** por
  credenciales de cliente, con los **scopes** de mínimo privilegio que necesita.
- **Token de aplicación**: credencial firmada que autentica a un **servicio** ante otro (agente→gateway,
  gateway→MCP, MCP→vault); viaja en `Authorization`; porta scopes (p. ej. de tipo para el vault). No
  porta identidad de usuario.
- **JWT de usuario**: credencial firmada que autentica al **usuario** extremo a extremo; porta la terna
  `sub`/`azp`/`conversacionId`; se liga al agente **fuera de banda** y **nunca** es visible al modelo ni
  viaja en `Authorization`.
- **Terna de identidad (`sub`, `azp`, `conversacionId`)**: entidad existente; ahora proviene de un JWT
  **verificado** (deja de ser autoafirmada).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de los JWT de usuario aceptados por la frontera han sido **verificados**
  criptográficamente (firma + `exp`/`nbf` + `iss`/`aud`); ningún JWT con firma inválida, expirado o de
  emisor/audiencia incorrectos es aceptado (cierre de SEC-011 en la plataforma compuesta).
- **SC-002**: Un `sub` forjado (JWT re-armado sin re-firmar con la clave del authorization server) es
  **rechazado** en el 100% de los casos (no concede acceso a cuentas, tarjetas, movimientos ni reclamos).
- **SC-003**: El JWT de usuario **no** aparece en el schema de ninguna tool ni en el contexto del modelo
  (eval estructural de Principio IV pasa; 0 exposiciones).
- **SC-004**: Toda llamada **gateway→MCP** y **MCP→vault** que llega a destino presenta un **token de
  aplicación verificable**; una llamada sin token válido es rechazada en el 100% de los casos
  (cierre de la parte de authorization-server de SEC-002 y SEC-005).
- **SC-005**: El vault **exige el scope de tipo** en el 100% de las emisiones/resoluciones; un token sin
  el scope del tipo solicitado es rechazado (fin del "modo relajado").
- **SC-006**: Con el authorization server **caído**, ninguna petición resuelve datos sin verificación:
  las verificaciones de usuario que no pueden completarse ⇒ `no_autenticado` y los servicios no obtienen
  acceso (comportamiento fail-closed verificado; 0 accesos abiertos por indisponibilidad).
- **SC-007**: El system prompt **no cambia** y no se introducen estados nuevos (Principios I/III); las
  evals obligatorias y las de contrato siguen verdes.

## Assumptions

- **Keycloak** cumple el rol de authorization server (realm dedicado de ManuBank). El flujo entre
  servicios es **client-credentials** (un cliente por componente); la verificación de JWT usa las
  **claves públicas publicadas** por Keycloak (JWKS), descubribles por la frontera.
- **Emisión del JWT de usuario** (clarificado 2026-12-03): un **helper de prueba / el borde** obtiene el
  JWT de usuario de Keycloak mediante un **cliente direct-grant en el realm de prueba** y lo entrega al
  borde del agente, que lo liga por petición (`ContextVar`, patrón ya existente de `[014]`). El agente
  **no** maneja credenciales del usuario ni realiza el login del usuario, y **no se construye UI de
  login** (fuera de alcance, coherente con mínimo privilegio). El "sin pasar por el modelo" ya está
  resuelto arquitectónicamente por ese patrón; esta feature lo mantiene y añade la **verificación** del
  token.
- Esta feature **cierra** **SEC-011** (JWT de usuario verificado) y **cierra la parte de
  "authorization-server ausente"** de **SEC-002** (tramos agente→gateway y gateway→MCP) y de **SEC-005**
  (tramo MCP→vault con scopes) **en la plataforma compuesta con Keycloak**. El endurecimiento adicional
  de producción que ya figuraba en esas fichas (p. ej. **mTLS** entre servicios, rotación/gestión de
  secretos de cliente) puede seguir pendiente y se anota en WARNING.MD; la UI de Keycloak en entorno de
  prueba podría quedar expuesta sin endurecer, análogo a **SEC-006** (Jaeger) —se evaluará al planificar.
- Se mantiene la **topología de redes** del proyecto: el vault en `manubank-vault`, el core nunca
  expuesto al agente, el authorization server **no** es target del gateway. La ubicación de red exacta
  de Keycloak (qué servicios lo alcanzan para obtener/validar tokens) se decide en el plan, respetando
  el mínimo privilegio.
- El **modo de prueba** sin authorization server (JWT sin verificar) sigue existiendo **solo** para
  pruebas unitarias/offline, marcado explícitamente; deja de ser el camino por defecto cuando Keycloak
  está presente (coherente con la remediación fail-closed de SEC-011).
- Se reutilizan los mecanismos existentes: `src/shared/seguridad/contexto.py` (validación de JWT y
  extracción de la terna), el `ContextVar` de identidad por petición (`[014]`), la autorización por
  scope de tipo del vault (`[008]`) y la autenticación de borde del gateway (`[002]`/`[011]`).

## Dependencies

- **Keycloak** (authorization server) como componente de la plataforma, con un realm y los clientes
  (identidades de servicio) de agente, MCPs y vault.
- Brechas que esta feature remedia y cuyas fichas se actualizan: **SEC-011** (cierre), **SEC-002** y
  **SEC-005** (cierre parcial: parte de authorization-server; mTLS/secretos de producción como
  pendiente). Posible nueva brecha análoga a **SEC-006** si la consola de administración de Keycloak
  queda expuesta sin endurecer en entorno de prueba (se registrará si aplica).
- Infra existente: gateway (`agentgateway`), vault de tokenización, los tres MCP y el agente.

## Out of Scope

- **mTLS** entre servicios y la **gestión/rotación de secretos de cliente** de grado producción (quedan
  como endurecimiento posterior; se anotan en WARNING.MD como remanente de SEC-002/SEC-005).
- **Login del usuario / UI de autenticación**: cómo el usuario se autentica y obtiene su JWT del
  authorization server (frontend, pantallas, MFA) es ajeno al agente y a esta feature.
- **Autorización de negocio** más allá de la pertenencia ya existente (filtrado por `sub`): no se
  introducen roles ni políticas de negocio nuevas.
- **Tokenización / saneo de datos en claro** de movimientos y reclamos (**SEC-004**, **SEC-008**): clase
  de riesgo distinta, no la toca esta feature.
- **Cambios en el system prompt** (Principio I) y en el contrato de resultado (Principio III).
