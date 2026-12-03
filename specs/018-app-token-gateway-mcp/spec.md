# Feature Specification: Delegación OBO — tokens de usuario audience-bound y de mínimo privilegio hacia los MCP

**Feature Branch**: `018-app-token-gateway-mcp`

**Created**: 2026-12-03

**Status**: Implementando

**Input**: User description: "agrega la verificacion de JWT entre el gateway y MCP con el token de aplicación. Se peude aplicar un OBO?" — resuelto en discusión: se adopta el modelo **OBO / token-exchange** (delegación idiomática), no el modelo de dos tokens separados.

## Resumen

El agente actúa como **delegado del usuario**: recibe un JWT de usuario y, para invocar los MCP, lo
hace **en nombre de** ese usuario. Esta feature adopta el modelo de **delegación OAuth (On-Behalf-Of
/ token-exchange, RFC 8693)**: cada llamada aguas abajo porta un **token de usuario delegado** que
está **ligado por audiencia** al MCP destino, **reducido (downscoped)** a la capacidad mínima
necesaria, y sellado con una **cadena de actor** (`act`) que identifica al delegado (agente/gateway).
El MCP valida ese token como **resource server** (firma, emisor, `aud`=sí mismo, vigencia, scope) y
rechaza cualquier token que no fue emitido para él (**sin passthrough**, anti *confused deputy*).

Esto hace dos cosas a la vez:

1. **Cierra SEC-002 y SEC-005** (los tramos hoy no verificados pasan a exigir un token verificable).
2. **Añade mínimo privilegio por salto y consentimiento delegado verificable**: un token emitido
   para cuentas no sirve para tarjetas ni reclamos, y el token acota *qué* puede intentar el agente,
   no solo *quién* es el usuario.

> **Impacto en la constitución**: el **Principio X** hoy prescribe el modelo de **dos tokens
> separados** ("token de aplicación entre servicios y JWT de usuario extremo a extremo"). OBO fusiona
> identidad de usuario y permiso de invocación en un **token delegado con cadena de actor**, por lo
> que esta feature **requiere enmendar el Principio X** (vía `/speckit-constitution`) y registrar el
> cambio en WARNING.MD. Ver *Dependencies* y *Assumptions*.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El MCP solo acepta un token delegado emitido para él (Priority: P1)

Como plataforma, cada MCP (cuentas, tarjetas, reclamos) debe aceptar **únicamente** un token de
usuario delegado cuya **audiencia sea ese MCP**, con **firma válida**, **vigente** y con el **scope
de la capacidad** invocada; y debe **rechazar** cualquier token sin esas condiciones **antes** de
tocar el core o el vault. Un token emitido para otro MCP (o para el borde, o para el vault) **no
funciona** aquí. Esto cierra el núcleo de SEC-002 y establece el **mínimo privilegio por salto**.

**Why this priority**: Es el control que cierra la brecha de mayor superficie y el que materializa
el beneficio de OBO frente al modelo anterior (audience binding + no passthrough). Sin él, un token
capturado o mal dirigido podría reutilizarse en otro MCP.

**Independent Test**: Invocar un MCP con (a) sin token, (b) token mal firmado/expirado, (c) token
válido pero con **audiencia de otro MCP**, (d) token válido sin el scope de la operación, y (e)
token delegado válido con `aud` del MCP y el scope correcto: solo (e) alcanza la lógica; (a)–(d) se
rechazan sin tocar el core, con respuesta genérica y auditoría sin PII.

**Acceptance Scenarios**:

1. **Given** una llamada a un MCP sin token delegado, **When** llega, **Then** se rechaza antes de
   consultar el core/vault.
2. **Given** un token delegado con `aud` de **otro** MCP, **When** llega, **Then** se rechaza por
   audiencia incorrecta (un token de cuentas no sirve en tarjetas ni reclamos).
3. **Given** un token delegado válido **sin** el scope de la capacidad invocada, **When** llega,
   **Then** se rechaza por falta de permiso.
4. **Given** un token delegado válido con `aud` del MCP y el scope correcto, **When** llega,
   **Then** la operación procede con normalidad.
5. **Given** firma inválida, emisor desconocido, `exp` vencido o `alg` inseguro, **When** el MCP lo
   valida, **Then** lo rechaza (fail-closed).

---

### User Story 2 - La invocación obtiene un token reducido a la capacidad mínima (Priority: P1)

Como delegado del usuario, al invocar una capacidad el sistema debe obtener del authorization server
—mediante **token-exchange**— un token **downscoped** a exactamente esa capacidad y **ligado** al
MCP destino, a partir del JWT de usuario entrante y de la identidad del delegado (**cadena de
actor**). El agente nunca amplía por su cuenta el alcance: el token resultante no puede hacer más que
la capacidad pedida.

**Why this priority**: Es la mitad "emisora" de OBO; sin ella US1 no tiene qué validar. Juntas
materializan el **consentimiento delegado verificable**: el token dice "el agente, por el usuario X,
puede *leer cuentas*", no "todo lo del usuario X".

**Independent Test**: Para una invocación de "consultar cuentas", verificar que el token obtenido
tiene `aud`=MCP de cuentas, `scope`=capacidad de lectura de cuentas, `sub`=usuario y `act`=delegado;
y que ese mismo token es **rechazado** por el MCP de tarjetas.

**Acceptance Scenarios**:

1. **Given** un JWT de usuario válido y una invocación de una capacidad, **When** se prepara la
   llamada al MCP, **Then** se obtiene un token delegado con la audiencia del MCP y el scope mínimo
   de esa capacidad, preservando `sub` y la cadena de actor.
2. **Given** el authorization server / su endpoint de intercambio inalcanzable, **When** se intenta
   obtener el token delegado, **Then** la invocación falla de forma segura (fail-closed), sin llamar
   al MCP.
3. **Given** un JWT de usuario **inválido o expirado**, **When** se intenta el intercambio, **Then**
   no se emite token delegado y la invocación se rechaza (`no_autenticado`).

---

### User Story 3 - El tramo MCP→vault usa un token delegado con scope de tipo (Priority: P2)

Como servicio de tokenización, el vault debe aceptar solo un token delegado con **su audiencia** y el
**scope por tipo** (`tokens:{tipo}:{emitir|resolver}`), terminando el "modo relajado" en que, si el
token no declaraba scopes, no se exigía ninguno. El MCP obtiene ese token (intercambio encadenado o
equivalente) acotado a la operación y el tipo que necesita. Cierra SEC-005.

**Why this priority**: Completa la delegación en el tramo más sensible (el único que resuelve PII en
claro) y cierra SEC-005, pero depende de que US1/US2 estén en pie.

**Independent Test**: Pedir al vault emitir/resolver con (a) sin token, (b) token sin el scope del
tipo, (c) token con scope de otro tipo, (d) token con audiencia del vault y el scope correcto: solo
(d) procede.

**Acceptance Scenarios**:

1. **Given** una llamada MCP→vault sin token o con token inválido/audiencia equivocada, **When**
   llega al vault, **Then** se rechaza antes de emitir/resolver.
2. **Given** un token válido **sin** el scope `tokens:{tipo}:{operación}`, **When** se pide esa
   operación sobre ese tipo, **Then** el vault la rechaza (fin del modo relajado).
3. **Given** un token con audiencia del vault y el scope correcto, **When** se pide la operación,
   **Then** procede con normalidad.

---

### Edge Cases

- **La identidad del usuario NUNCA es visible ni parametrizable por el modelo**: viaja en el token
  de transporte, no como argumento de la tool (se preserva el Principio IV; el LLM no ve el token).
- **Rotación de claves** del authorization server (`kid` nuevo): la validación en el MCP/vault la
  tolera re-descubriendo claves, sin reinicio.
- **Token delegado que expira a mitad de una sesión persistente** del gateway: el MCP lo rechaza; la
  siguiente invocación obtiene uno nuevo por intercambio (sin duplicar efectos en escrituras:
  idempotencia).
- **Intento de escalada de scope**: un token para una capacidad no puede invocar otra; el MCP
  rechaza por scope/audiencia (defensa en profundidad con la pertenencia por `sub` en el core).
- **Endpoint de intercambio caído**: fail-closed (la invocación falla), nunca se degrada a un token
  amplio ni a "anónimo".
- **Compatibilidad con gateway stateless y sesión MCP persistente**: el token viaja por petición en
  `Authorization`; la conexión sigue reutilizable aunque el token sea por-usuario-por-llamada.
- **Ruta de prueba sin authorization server**: con la bandera de prueba explícita, el intercambio y
  la validación usan dobles en memoria; fuera de ella, el arranque falla si no están configurados
  (fail-closed).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Cada llamada agente→MCP DEBE portar un **token de usuario delegado** (obtenido por
  token-exchange a partir del JWT de usuario) **ligado por audiencia** al MCP destino y **reducido**
  (downscoped) a la capacidad mínima necesaria.
- **FR-002**: El token delegado DEBE contener: identidad del usuario (`sub`), **audiencia** del MCP
  destino, **scope** de la capacidad invocada, **vigencia** (`exp`/`nbf`) y **cadena de actor**
  (`act`) que identifique al delegado (agente/gateway).
- **FR-003**: Cada MCP (y el vault) DEBE validar el token como **resource server**: firma contra las
  claves públicas del authorization server, **emisor** esperado, **audiencia = sí mismo**,
  **vigencia**, **scope requerido** por la operación, rechazando algoritmos inseguros (`alg=none`).
- **FR-004**: **Prohibición de passthrough / anti confused-deputy**: un MCP DEBE rechazar cualquier
  token cuya audiencia no sea él mismo; un token emitido para un MCP **no** DEBE funcionar en otro
  (mínimo privilegio por salto).
- **FR-005**: El scope DEBE ser **mínimo por capacidad** (p. ej. lectura de cuentas, lectura de
  tarjetas, lectura de movimientos, escritura de reclamos); una operación sin el scope
  correspondiente ⇒ rechazo.
- **FR-006**: El tramo **MCP→vault** DEBE usar un token delegado con **audiencia del vault** y el
  **scope por tipo** (`tokens:{tipo}:{emitir|resolver}`); termina el "modo relajado" (cierra SEC-005).
- **FR-007**: La identidad del usuario DEBE viajar en el **token de transporte** (`Authorization`),
  **nunca** como argumento visible al modelo; el LLM no ve ni parametriza el token ni la identidad
  (se preserva el Principio IV).
- **FR-008**: Comportamiento **fail-closed** en todo punto: intercambio no disponible, JWKS
  inalcanzable, token ausente/inválido/expirado/con audiencia o scope equivocados ⇒ rechazo sin
  tocar el core ni el vault, con respuesta **genérica** (mapeable a `no_autenticado`/`error_origen`),
  sin revelar el motivo técnico.
- **FR-009**: La **pertenencia** DEBE seguir validándose en el core por `sub` (el scope autoriza la
  *capacidad*, la pertenencia autoriza el *recurso*): el scope **no** sustituye el ownership
  (defensa en profundidad; Pertenencia ≠ autenticación).
- **FR-010**: Toda invocación y rechazo DEBE auditarse **sin PII** y **sin el token** (Principio XI):
  identidad hasheada, capacidad/scope y resultado; nunca el `sub` en claro ni el token.
- **FR-011**: DEBE existir una **ruta de prueba explícita** (bandera de entorno) con dobles en
  memoria para correr sin authorization server; **fuera** de ella, el servicio NO DEBE arrancar si
  el intercambio o la validación no están configurados (fail-closed en arranque).
- **FR-012**: La verificación/emisión DEBE ser **transversal y reutilizar** el verificador JWKS y la
  infraestructura de identidad de `017`, ampliando el authorization server con **token-exchange**,
  **audiencias por MCP** y **scopes por capacidad**, sin duplicar la política de identidad.
- **FR-013**: DEBE ser **compatible** con el gateway stateless y con la sesión MCP persistente: el
  token viaja por petición, la conexión se reutiliza. La identidad deja de inyectarse como argumento
  (supersede el mecanismo de `[014]`/`[012]` de `jwt_usuario` como argumento): ahora se usa el JWT de
  usuario para **obtener el token delegado**, que viaja en el transporte.
- **FR-014**: Esta feature REQUIERE **enmendar el Principio X** (de "dos tokens separados" a "token
  de usuario delegado con cadena de actor hacia los servicios"), tramitada por
  `/speckit-constitution`, y registrar el cambio/suspensión en WARNING.MD con su justificación.
- **FR-015**: No DEBE haber regresión en la autenticación de identidad de `017` (SEC-011): un `sub`
  forjado o un token expirado siguen produciendo `no_autenticado` sin tocar el core.

### Key Entities *(include if feature involves data)*

- **Token de usuario delegado (OBO)**: credencial principal agente→MCP; resultado del
  token-exchange. Lleva `sub` (usuario), `aud` (MCP destino), `scope` (capacidad), `exp` y `act`
  (delegado). No es PII.
- **Cadena de actor (`act`)**: claim que identifica al delegado (agente/gateway) que actúa por el
  usuario; permite auditar "quién actuó por quién".
- **Scope de capacidad**: permiso mínimo por operación/MCP (lectura de cuentas, de tarjetas, de
  movimientos, escritura de reclamos; y para el vault, `tokens:{tipo}:{emitir|resolver}`).
- **Audiencia por MCP/servicio**: distingue el destinatario legítimo de cada token; impide reutilizar
  un token de un MCP en otro o en el vault.
- **Endpoint de intercambio (token-exchange)** del authorization server: emite el token delegado a
  partir del JWT de usuario y la identidad del delegado.
- **Resource server (MCP / vault)**: punto que valida el token delegado antes de la lógica de negocio.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de las llamadas agente→MCP sin un token delegado válido y **audience-bound** se
  rechazan **antes** de alcanzar el core o el vault.
- **SC-002**: Un token emitido para un MCP **no** funciona en otro MCP ni en el vault (mínimo
  privilegio por salto) en el 100% de los casos.
- **SC-003**: El 100% de las operaciones invocadas **sin** el scope de capacidad correspondiente se
  rechazan.
- **SC-004**: El 100% de las emisiones/resoluciones del vault cuyo token carece del scope del tipo
  solicitado se rechazan (fin del modo relajado).
- **SC-005**: Ninguna respuesta de rechazo ni registro de auditoría filtra el token, el `sub` en
  claro o detalles técnicos del origen (verificado por eval estructural).
- **SC-006**: **SEC-002** y **SEC-005** pasan a **cerradas** en WARNING.MD, y el **Principio X**
  queda **enmendado y registrado**.
- **SC-007**: El LLM **nunca** ve el token ni recibe la identidad como argumento (eval del Principio
  IV en verde).
- **SC-008**: Fuera de la ruta de prueba, el 100% de los servicios **no arrancan** si el intercambio
  o la validación no están configurados (fail-closed en arranque).
- **SC-009**: Sin regresión funcional: el 100% de los escenarios de aceptación vigentes de cuentas,
  tarjetas, movimientos y reclamos siguen pasando con el token delegado correcto presente.

## Assumptions

- **Modelo adoptado — OBO / token-exchange**: se adopta la delegación con token de usuario
  **audience-bound** y **downscoped** por capacidad, con cadena de actor, frente al modelo de dos
  tokens separados. Decisión tomada en discusión con el usuario; implica enmendar el Principio X.
- **Quién ejecuta el token-exchange — DECIDIDO**: el **gateway** ejecuta el OBO del salto
  **agente→MCP** (es la frontera de confianza / *middle-tier*, y queda como actor `act` del token;
  el agente permanece "token-poor"), y el **MCP** ejecuta el intercambio **encadenado** del salto
  **MCP→vault** (el vault no es target del gateway, Principio X; el MCP es el actor de ese hop). El
  invariante: **cada caller intercambia para su propio downstream y es el actor de ese tramo**.
- **Spike RESUELTO (desenlace 1 — "gateway solo-config")**: **agentgateway soporta token-exchange
  RFC 8693 de forma nativa y declarativa** en el **data plane OSS** (`backendAuth.oauthTokenExchange`,
  `grantType: tokenExchange`), con **audiencias/scopes/resources por backend** (RFC 8707 resource
  indicators para audiencias MCP), **cadena de actor** (`actorToken` → claim `act`, "el agente actúa
  POR el usuario") y soporte explícito de **Keycloak**. Lee el token entrante del header
  `Authorization: Bearer`, lo canjea en el endpoint configurado y adjunta el token resultante al
  backend; **la validación del token entrante es una política route-level separada** (JWT/MCP auth)
  que rechaza tokens inválidos *antes* del intercambio. ⇒ **No hace falta sidecar ni que el agente
  ejecute el exchange**; el gateway queda como actor y se preserva el "solo-config" de `[011]`.
  - **Pendiente de versión (para `plan.md`)**: el token-exchange de Keycloak está **gated por
    versión/bandera**; la imagen actual es **`quay.io/keycloak/keycloak:26.0`** y el walkthrough de
    agentgateway con Keycloak usa el *JWT Authorization Grant* (**preview en 26.5+**). Decidir:
    **bump de imagen de Keycloak** (y/o `--features=token-exchange`/standard token exchange) vs
    variante soportada. No bloquea el diseño, sí el cableado.
- **Cambio en el borde**: el JWT de usuario debe llegar al gateway en un canal que pueda leer para el
  intercambio (cabecera), con **`aud`=audiencia del gateway** (el *subject_token* de OBO debe ser
  válido para quien intercambia); el gateway lo sustituye por el token delegado hacia el MCP. Afecta
  el realm de `017` (audiencia del JWT de usuario) y supersede el transporte de identidad como
  argumento de `[014]`/`[012]`.
- **Otras decisiones de HOW para `/speckit-plan`** (no en la spec):
  - **Mapeo capacidad → (audiencia, scope)**: dónde se resuelve (config del gateway por target;
    nunca en el system prompt — Principio I).
- **El authorization server (Keycloak) y el realm de `017` ya existen**; esta feature **habilita
  token-exchange**, añade **audiencias por MCP** y **scopes por capacidad**, y **cablea** la
  validación. Debe verificarse que la versión en uso soporta token-exchange (puede ser una capacidad
  bajo bandera) y documentar sus implicaciones de seguridad.
- **El `mTLS` entre servicios queda fuera de alcance** (control complementario, no sustituto).
- Se mantiene la **ruta de prueba** con dobles en memoria (sin Keycloak ni red) para los tests.

## Dependencies

- **Constitución — enmienda del Principio X** (vía `/speckit-constitution`): de "token de aplicación
  entre servicios + JWT de usuario extremo a extremo" a "token de usuario **delegado** con cadena de
  actor hacia los servicios". Bloqueante para `/speckit-plan`.
- **`017-keycloak-identidades`**: authorization server, verificador JWKS transversal, realm. Base;
  se amplía con token-exchange, audiencias por MCP y scopes por capacidad.
- **`008-tokenizacion-pii`**: vault y scopes por tipo (tramo MCP→vault, SEC-005).
- **`011-trazabilidad-llm-gateway` / `014-agente-gateway-resiliente`**: gateway (stateless,
  solo-config) y cliente del gateway (sesión persistente, identidad hoy como argumento); esta feature
  **supersede** el transporte de identidad como argumento por el token delegado.
- **`002-gateway-agentgateway`**: configuración del gateway y su borde (SEC-002).

## Brechas de seguridad afectadas

- **SEC-002** (gateway→MCP sin credencial verificada): **se cierra** con el token delegado
  audience-bound validado por el MCP (US1).
- **SEC-005** (MCP→vault sin verificación + modo relajado de scope): **se cierra** con el token
  delegado con scope de tipo (US3).
- **SEC-011** (JWT de usuario sin verificar): **no se toca** salvo para garantizar no regresión
  (FR-015); ya cerrada por `017`.
- **Nueva consideración**: habilitar **token-exchange** en el authorization server amplía su
  superficie (endpoint de intercambio, posibles escaladas de scope si se configura mal); debe
  evaluarse en el threat model del `plan.md` y, si aplica, registrarse como brecha/aceptación nueva.
