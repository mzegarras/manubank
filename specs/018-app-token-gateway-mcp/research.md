# Research — 018 Delegación OBO / token-exchange

Fase 0. Resuelve los NEEDS CLARIFICATION del plan y fija decisiones de diseño (HOW). Cada entrada:
**Decisión / Rationale / Alternativas**.

## D1 — Quién ejecuta el token-exchange

**Decisión**: El **gateway** ejecuta el canje del tramo **agente→MCP** (actor `act`=gateway); el
**MCP** ejecuta el canje **encadenado** del tramo **MCP→vault** en **código** (el vault no es target
del gateway, Principio X; `act`=gateway→MCP). Invariante: cada caller intercambia para su propio
downstream y es el actor de ese tramo.

**Rationale**: El gateway es la frontera de confianza; concentra la autZ por capacidad y deja al
agente *token-poor* (menor radio ante prompt injection, TM9). Decidido con el usuario (ver spec).

**Alternativas**: (a) el agente canjea con sus client-credentials — rechazada: pone el token-minting
junto al LLM y derrama la autZ por capacidad al agente. (b) sidecar — innecesaria (ver D2).

## D2 — Soporte de token-exchange en agentgateway

**Decisión**: Usar `backendAuth.oauthTokenExchange` **nativo del data plane OSS** (`grantType:
tokenExchange`), con `audiences`/`scopes`/`resources` **por backend (target)**, `clientAuth` del
gateway contra el STS, `actorToken` (→ claim `act`) y caché de tokens en memoria. La **validación**
del token entrante es una **política route-level** (JWT auth) separada, que rechaza inválidos
**antes** del canje.

**Rationale**: Confirmado en docs oficiales y blog (2026): RFC 8693 + RFC 7523 + Entra OBO, OSS, con
Keycloak soportado y audiencias por MCP (RFC 8707 resource indicators). ⇒ el gateway queda
**solo-config** (preserva `[011]`), sin sidecar ni código.

**Alternativas**: sidecar / ext_proc — rechazada por innecesaria. Fuentes en el mensaje del spike.

## D3 — Versión de Keycloak y features

**Decisión**: **Bump `quay.io/keycloak/keycloak:26.0` → `:26.8` (o superior)** y arrancar con
`--features=token-exchange-delegation,parameterized-scopes` (además del comportamiento por defecto).
Justificación por capa:

- **Token-exchange estándar V2 (RFC 8693)**: **GA desde Keycloak 26.2**, habilitado por defecto, se
  activa por un switch en el cliente. Cubre audience-binding e intercambio token→token en el mismo
  realm (nuestro caso, todo interno).
- **Cadena de actor (`act`) + parameterized-scopes (downscope por capacidad)**: **preview en 26.8.0**
  (oct 2026), requiere los flags `token-exchange-delegation` y `parameterized-scopes`. El Principio X
  (v2.0.0) **exige** `act` y el downscope ⇒ necesitamos estas features.

**Rationale**: Es la vía mínima que cumple el Principio X enmendado. Entorno de prueba → aceptar
dependencia de **features preview** (ver *Threat model* / brecha nueva candidata).

**Alternativas**: (a) quedarse en V2 GA sin `act` — rechazada: incumpliría el Principio X (sin cadena
de actor). (b) RFC 7523 JWT-bearer (jwt-assertion, preview 26.5+ en el walkthrough de agentgateway) —
rechazada: `act` y downscope quedan mejor cubiertos por token-exchange-delegation.

**Fuentes**: [Standard Token Exchange en KC 26.2](https://www.keycloak.org/2025/05/standard-token-exchange-kc-26-2),
[Configuring and using token exchange — Keycloak](https://www.keycloak.org/securing-apps/token-exchange),
[agentgateway token-exchange/Entra OBO (blog)](https://agentgateway.dev/blog/2026-07-12-agentgateway-token-exchange-jwt-assertion-entra-obo/).

## D4 — Audiencias por MCP (fin de la audiencia compartida)

**Decisión**: Partir la audiencia única `manubank-mcp` en **una por MCP**: `manubank-mcp-cuentas`,
`manubank-mcp-tarjetas`, `manubank-mcp-reclamos`. `manubank-vault` se conserva. El gateway pide en
cada canje la audiencia del target; cada MCP valida `aud`=su propia audiencia (anti passthrough).

**Rationale**: El mínimo privilegio por salto exige que un token de cuentas **no** sirva en tarjetas
ni reclamos. Hoy los 3 comparten `manubank-mcp` (lo rompe).

**Alternativas**: mantener `manubank-mcp` compartida — rechazada (anula el beneficio central de OBO).

## D5 — Scopes por capacidad

**Decisión**: Scope mínimo por capacidad (tool), solicitado por el gateway en el canje y exigido por
el MCP resource-server:

| Capacidad (tool MCP) | MCP | Scope de capacidad |
|---|---|---|
| consultar_cuentas | cuentas | `cuentas:leer` |
| consultar_movimientos_cuenta | cuentas | `cuentas:movimientos:leer` |
| consultar_tarjetas | tarjetas | `tarjetas:leer` |
| consultar_movimientos_tarjeta | tarjetas | `tarjetas:movimientos:leer` |
| preparar_reclamo | reclamos | `reclamos:preparar` |
| presentar_reclamo | reclamos | `reclamos:presentar` |
| consultar_reclamos | reclamos | `reclamos:leer` |

El tramo **MCP→vault** conserva los scopes de tipo existentes: `tokens:cuenta:{emitir|resolver}`,
`tokens:tarjeta:{emitir|resolver}` (ya en el realm).

**Rationale**: Granularidad por operación ⇒ `reclamos:presentar` (efecto) separable de la lectura;
movimientos separados de la consulta base. Habilita *parameterized-scopes* por target en el canje.

**Alternativas**: un scope por MCP (p. ej. `cuentas:*`) — rechazada (menos mínimo privilegio).

## D6 — Cambio de borde (agente→gateway) y identidad de servicio del agente

**Decisión**: El **JWT de usuario** viaja en una **cabecera dedicada** (`x-user-authorization`) y se
configura `oauthTokenExchange.subjectToken` para leerlo de ahí; una **política route-level JWT auth**
la valida (`aud=manubank-gateway`, firma, `exp`) **antes** del canje. El **`Authorization: Bearer`
conserva el app-token de servicio del agente** (apiKey de borde, `aud=manubank-gateway` vía
client-credentials) → **se mantiene la identidad de servicio del agente en el borde** sin re-diseño.
Solo la ruta **MCP (:3000)** gana JWT-auth + token-exchange; la ruta del **modelo (:4000)** no cambia
(la llamada al modelo no requiere identidad de usuario).

**Rationale**: Resuelve limpio el "redecidir identidad de servicio del agente en el borde" que dejó
la spec: no hay que sacrificar el app-token del borde. agentgateway permite configurar el origen del
subject token, así que el JWT de usuario no necesita ocupar `Authorization`. Mantiene `[014]`
(sesión identidad-agnóstica: la cabecera de usuario es por-petición).

**Supersede** la nota tentativa de la spec ("`Authorization` pasa a llevar el JWT de usuario"): es
preferible la cabecera dedicada + `Authorization` con app-token.

**Alternativas**: poner el JWT de usuario en `Authorization` y repensar la identidad de servicio del
agente — rechazada (peor, fuerza re-diseño del borde y abre residual).

## D7 — Canje MCP→vault en código

**Decisión**: Nuevo helper transversal `src/shared/seguridad/token_exchange.py`:
`ProveedorTokenDelegado` (cliente RFC 8693) + `TokenDelegadoNoDisponible` + fake para tests. El MCP
(cuentas/tarjetas) lo usa en el handler **antes** de llamar al vault: `subject_token` = el token
delegado entrante (`aud=manubank-mcp-cuentas`), `actor` = cliente del MCP (`mcp-cuentas`),
`requested audience` = `manubank-vault`, `scope` = `tokens:{tipo}:{emitir|resolver}`. Cacheo por
(subject, target, scope) hasta ~`exp` (patrón de `ProveedorTokenServicio`). Fallo ⇒ **fail-closed**
→ `error_origen`, nunca número en claro.

**Rationale**: El vault no es target del gateway (Principio X) ⇒ el canje de ese hop es
responsabilidad del MCP en código. Reutiliza el patrón fake/http de `[017]`.

**Alternativas**: exponer el vault al gateway para que canjee — **rechazada** (viola Principio X).

## D8 — Verificación resource-server en los MCP y el vault

**Decisión**: Reutilizar `VerificadorOIDC` con **`audiencia` = la del servicio** (ya es parámetro de
`verificador_desde_config(..., audiencia=...)`). Añadir helper `verificar_scope(claims, requerido)`
en `verificacion.py`. Un **middleware** en `server.py` de cada MCP valida: token presente, firma/iss/
`aud`=sí mismo/`exp`, y **scope requerido por la tool** invocada, **antes** de la lógica de negocio.
El vault exige `aud=manubank-vault` + el scope de tipo (fin del modo relajado). Rechazo ⇒ fail-closed
(`no_autenticado`/`error_origen`) + auditoría `token_invalido` sin PII.

**Rationale**: Sin verificador nuevo por componente (Principio: transversal). El mapeo tool→scope
vive en el wrapper del `@mcp.tool()` (código, no system prompt — Principio I).

**Alternativas**: verificación ad-hoc por handler — rechazada (duplica política).

## D9 — Dobles de prueba (offline, sin Keycloak)

**Decisión**: La ruta `MANUBANK_AUTH_FAKE=true` sigue activa. Para probar rechazos por **audiencia**
y **scope** sin firmar: `VerificadorSinFirma` **parsea los claims** (`aud`, `scope`, `act`, `sub`) y
el middleware aplica las comprobaciones de `aud`/`scope` **igual que en real** (independientes de la
verificación de firma). Fake de `ProveedorTokenDelegado` que emite un JWT sin firmar con los claims
pedidos. Así las evals estructurales y los tests de integración corren sin red.

**Rationale**: Mantiene la suite sin Keycloak (convención del repo) cubriendo los caminos de rechazo.

**Alternativas**: exigir Keycloak en tests — rechazada (rompe la disciplina de dobles del repo).

## D10 — Caché, renovación e idempotencia

**Decisión**: El gateway cachea el token delegado en memoria por (subject, backend). El
`ProveedorTokenDelegado` del MCP cachea por (subject, target, scope) hasta ~`exp` con margen. En
caliente no hay ida/vuelta extra al STS. El reintento transitorio (`[014]`) **no duplica** escrituras
(idempotencia token→folio de `[013]`). `exp` de los tokens delegados: corto (≤ `accessTokenLifespan`,
hoy 900 s; evaluar reducir el del token delegado).

**Rationale**: Latencia acotada y fail-closed compatibles.

## Threat model — superficie nueva (endpoint de token-exchange)

| Amenaza | Mitigación |
|---|---|
| **Escalada de scope** (un requester pide más de lo permitido) | Keycloak Client Policies + `optionalClientScopes`/parameterized-scopes restringen qué scopes/audiencias puede obtener cada cliente (gateway, mcp-*); cada MCP revalida el scope recibido. |
| **Confused deputy / passthrough** | Audiencias **por MCP** (D4) + validación `aud`=sí mismo en el resource server; un token de un MCP no sirve en otro. |
| **Amplificación/DoS contra el STS** con subjects inválidos | Política **route-level JWT auth** valida el JWT de usuario **antes** del canje (agentgateway); subjects inválidos nunca llegan al STS. |
| **Replay dentro de `exp`** | `exp` corto en el token delegado; caché con margen; auditoría del uso. |
| **Fuga de `act`/`sub` en logs/trazas** | Auditoría sin PII (Principio XI): `sub` hasheado, nunca el token; trazas sin contenido (`[011]`). |
| **Dependencia de features preview de Keycloak** (`token-exchange-delegation`, `parameterized-scopes`) en ruta crítica | **Brecha nueva candidata SEC-013** (abajo): solo entorno de prueba; endurecer/revisar al pasar a GA. |

### Brechas de seguridad

- **SEC-002** (gateway→MCP sin credencial verificada) → **se cierra** (US1): token delegado
  audience-bound validado por el MCP.
- **SEC-005** (MCP→vault sin verificación + modo relajado) → **se cierra** (US3): token delegado
  `aud=vault` + scope de tipo exigido.
- **SEC-013 (NUEVA, candidata, Media/Aceptada — solo prueba)**: la plataforma depende de **features
  preview** de Keycloak (`token-exchange-delegation`, `parameterized-scopes`, 26.8) para la cadena de
  actor y el downscoping, en ruta crítica de seguridad. Registrar en WARNING.MD con remediación: fijar
  a versión GA cuando `act`/parameterized-scopes lo sean; revisar Client Policies. Confirmar su alta
  al implementar (US final del tasks).
- **SEC-012** (consola admin Keycloak / secretos de prueba): sin cambio material (el bump no la
  endurece); sigue abierta/aceptada.
