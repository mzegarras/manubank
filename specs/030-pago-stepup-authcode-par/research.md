# Research — 030 Autorización fuerte del pago (Auth Code + PAR + PKCE sobre Keycloak, banco como cliente)

## D1 — Authorization server: Keycloak (capacidades nativas vs RAR)

**Decisión**: el AS es **Keycloak** (ya en el stack, identidad del sistema). Provee de forma **nativa**:
Authorization Code, **PAR (RFC 9126)**, **PKCE (RFC 7636)**, **private_key_jwt (RFC 7523)** como autenticación
de cliente, el parámetro **`iss` en la respuesta (RFC 9207)**, access tokens JWT verificables (RFC 9068) y
**`acr`/step-up** (mapeo acr→LoA, `acr_values`).

**Rationale**: reusar el IdP presente evita un AS nuevo (coste/scaffold de `024`), conserva la limpieza de
`029` (sin node-oidc-provider) y mantiene el `iss` central intacto. Keycloak **no** soporta **RAR (RFC 9396)**
nativo — por eso `024` usó node-oidc-provider y `026` escribió una extensión Java (revertida); ambas
descartadas. Ver D2 para cómo se liga el detalle sin RAR.

**Alternativas descartadas**: node-oidc-provider (`029`, fuera); extensión Java RAR en Keycloak (`026`,
revertida); AS RAR-capaz nuevo (Ory Hydra/…): reabre el scaffold de borde con su propia app de login/consent.

## D2 — Binding del detalle **del lado del banco** (sin RAR)

**Decisión**: el detalle del pago (importe/moneda/beneficiario) **no** viaja al AS ni se atestigua en el token.
El banco liga la autorización a la reserva por un **mapa `state`↔reserva** que controla: al iniciar, genera un
`state` de un solo uso y lo guarda **junto a la reserva** (lado servidor); a la vuelta, resuelve la reserva por
`state`. El **consentimiento con importe + beneficiario enmascarado** lo muestra la **página del banco**
(`/pagar`, desde la reserva — fuente de verdad) **antes** de redirigir a Keycloak para el factor fuerte.

**Rationale**: satisface US1-escenario-2 (el cliente ve el importe/beneficiario de *ese* pago) y FR-006(a)
(binding verificado a la vuelta) sin depender de RAR. El `state` de un solo uso ata la aprobación a *esa*
reserva; la reserva es la instrucción; el token aporta **quién/`acr`/`iss`**. **Residual (SEC-021)**: el AS no
atestigua criptográficamente el importe/beneficiario (lo atestigua el banco, que los posee y los mostró).

**Alternativas descartadas**: `authorization_details` en el token (requiere RAR, no disponible, D1);
parameterized-scopes con hash del detalle (preview, clase SEC-013, hacky).

## D3 — El core como cliente OAuth (PAR / token / verificación offline)

**Decisión**: el **core** (banco) es el cliente OAuth. En `iniciar_autorizacion`: genera `state` +
`code_verifier` + `code_challenge`, los guarda con la reserva, hace **PAR** a Keycloak autenticándose con
**private_key_jwt**, y devuelve al borde la URL `/authorize?...&request_uri=...`. En `procesar_vuelta`:
resuelve `state` (existe, vigente, no usado → usado), verifica `iss` (RFC 9207), canjea el código en `/token`
con el `code_verifier` + private_key_jwt, **verifica el token offline** (JWKS, `iss`, `aud`, `exp`, `acr`,
`sub`==dueño) y, si todo coincide, **autoriza + captura en una transacción** (revalida fondos, debita, folio,
`capturada`). Descarta el token y borra `state`/`code_verifier`.

**Rationale**: el banco es la única fuente de verdad de la instrucción y de la verificación (SEC-016/VIII); no
hay un 3.er componente con secretos (a diferencia de `028`). Reusa la verificación OIDC/JWKS ya presente en el
core (`seguridad.py`).

**Alternativas descartadas**: verificación en el borde o en el MCP (el banco debe decidir el cobro; el borde es
fino y sin secretos; el MCP no tiene callback).

## D4 — Borde de pagos fino + nginx (2 rutas, TLS, split front/backchannel)

**Decisión**: un **borde de pagos** (`pagos.manubank.test`) detrás de **nginx** expone **exactamente 2 rutas
públicas**: `GET /pagar/{payment_id}` (pide al core iniciar → muestra la página del banco → redirige a
Keycloak) y `GET /callback` (reenvía `code`/`state`/`iss` al core → muestra el resultado). El borde **no** tiene
secretos ni hace crypto: **relaya** al core. nginx termina **TLS** (self-signed demo) y no publica más rutas.

**Rationale**: auth-code necesita un `redirect_uri` entrante; alojarlo en el MCP violaría Principio X. El borde
lo encapsula; nginx acota la superficie (2 rutas) y da TLS. **Split front/backchannel de Keycloak** (lección D3
de `025`): el navegador alcanza Keycloak por el host (`localhost:8081`) mientras el core lo alcanza por
backchannel (`keycloak:8080`, `iss` central sin cambiar). El borde va en `manubank-borde` (navegador vía nginx)
+ `manubank-core` (alcanzar el core); **no** es target del gateway.

**Alternativas descartadas**: borde sin proxy (TLS/superficie sin acotar); callback en el MCP (Principio X).

## D5 — `confirmar_pago` pollable + estado de la reserva

**Decisión**: `confirmar_pago` vuelve a ser *pollable*. Primera llamada (intent `pendiente`): marca
`autorizando` y devuelve `requiere_autorizacion` con el enlace `{pago_borde_url}/pagar/{payment_id}`.
Siguientes (intent `autorizando`): **consulta el estado de la reserva** en el core →
`registrada`⇒`pago_pendiente`; `capturada`⇒`pago_realizado` + folio; `cerrada`/`expirada`⇒`pago_expirado`. El
MCP **no** inicia la autorización (lo hace el borde cuando el usuario abre el enlace); solo entrega el enlace y
sondea. El enlace es **determinista** desde `payment_id` (base configurada), así el MCP no necesita al core
para construirlo.

**Rationale**: sin callback entrante al MCP (Principio X), el polling del estado durable de la reserva es la
vía (igual espíritu que `024`, pero el estado vive en el core, no en un AS). El binding/identidad ya no están
en el MCP (los hace el core), así que el handler es **más simple** que el de `019`.

## D6 — `acr` e identidad del autorizador

**Decisión**: el core verifica el **`acr`** del token contra el exigido (fail-closed). La **identidad**: como
el **mismo realm de Keycloak** emite el JWT de usuario y el token de step-up y el cliente se autentica como sí
mismo (sin brokering externo, a diferencia de `025`), el `sub` del token **coincide nativamente** con el dueño
del pago; el core exige `sub`==dueño.

**Rationale / residual (SEC-021)**: el Keycloak del demo ofrece un solo nivel de autenticación, así que la
exigencia **real de MFA** no se prueba en vivo; el caso "`acr` insuficiente ⇒ no captura" se cubre con un
**doble** (token de prueba con `acr` bajo). La lógica de verificación queda en código y lista para un IdP con
MFA real.

## D7 — Pruebas offline con AS fake

**Decisión**: un **AS fake** (en el core de pruebas) emite tokens controlables (`sub`, `acr`, `iss`,
`authorization`) sin red, al estilo del fake de `024`; el core verifica contra él. El MCP usa un **core fake
pollable** (estado de reserva programable). La interacción del agente se inyecta (sin navegador/espera reales).
Así la suite corre **sin red** y cubre las negativas (identidad ajena, `state` reusado, `iss` ajeno, `acr`
bajo, detalle alterado). El flujo vivo (Keycloak + navegador) se difiere al quickstart.
