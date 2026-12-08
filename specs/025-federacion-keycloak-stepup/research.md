# Research — 025 Federación del login del AS de step-up a Keycloak

El AS de step-up (`pago-stepup-as`, node-oidc-provider) sigue siendo el OP del Device Grant hacia el MCP;
lo que cambia es **cómo autentica al usuario**: en vez de un form local, actúa como **RP OIDC** contra
Keycloak.

---

## D1 — Brokering OIDC en el AS (RP contra Keycloak)

**Decisión**: la **interacción de login** del AS (hoy un form con usuario demo) se reemplaza por un flujo
**authorization-code** contra Keycloak: el AS redirige el navegador a Keycloak, recibe el `code` en su
callback, lo canjea por el `id_token`/userinfo, extrae el `sub` y finaliza la interacción con
`accountId = sub`. Se usa un cliente OIDC en Node (`openid-client`). Se **elimina** el usuario local.

**Rationale**: es el mecanismo estándar de federación (identity brokering) y node-oidc-provider deja la
autenticación del usuario **a cargo de la interacción**, así que encaja sin tocar el Device Grant/RAR.
Cierra la parte de "usuario local" de SEC-018.

**Alternativas descartadas**: mantener el form local (SEC-018); usar Keycloak como broker "nativo" (no
aplica: el AS **es** node-oidc-provider, no Keycloak).

---

## D2 — Cliente `stepup-as` en el realm de Keycloak

**Decisión**: añadir a `manubank-realm.json` un cliente **`stepup-as`** confidential con
`standardFlowEnabled: true` y `redirectUris` = callback del AS (p. ej.
`https://auth.manubank.test:9005/federacion/callback`). Secreto por entorno (de prueba).

**Rationale**: ningún cliente actual tiene `standardFlowEnabled` ni el redirect del AS. Es el cliente que
Keycloak necesita para el auth-code del brokering. El `sub` del usuario `cli-001` ya es `cli-001` (id =
username + `oidc-sub-mapper`), así que el `sub` que recibe el AS **coincide** con el dueño del pago (D4).

**Nota de seguridad**: el secreto del cliente `stepup-as` en el demo es de **prueba** (clase SEC-012, como
los demás secretos del realm). Sin brecha nueva de numeración; se menciona en SEC-012/SEC-018.

**Alternativas descartadas**: cliente público (PKCE) — el AS es confidential (servidor), mejor secreto;
reusar `app-agente` — es direct-grant, no auth-code, y su redirect no es el del AS.

---

## D3 — Split host frontend/backend de Keycloak (**riesgo principal**)

**Problema**: el **navegador** debe alcanzar el **authorization endpoint** de Keycloak, pero el `iss`
interno es `http://keycloak:8080/realms/manubank` (lo usan MCP/core/vault/gateway para validar el `iss` del
token). El navegador **no** resuelve `keycloak:8080`. Y **no se puede** cambiar `KC_HOSTNAME` sin romper el
`iss` de toda la plataforma.

**Decisión**: separar los dos canales en el AS (RP):
- **Backchannel** (token/userinfo/jwks, servidor→Keycloak): `http://keycloak:8080/...` (interno, como hoy).
- **Frontchannel** (redirect del navegador al authorize): una URL **browser-reachable** de Keycloak
  (`http://localhost:8081/realms/manubank/...`, el puerto de host `KC_HOST_PORT`). El AS **construye la URL
  de autorización con el host del navegador** y canjea el code por el backchannel interno. `KC_HOSTNAME`
  **no** cambia; el `iss` del `id_token` sigue siendo `http://keycloak:8080` y el AS lo valida con
  `KC_HOSTNAME_STRICT=false` ya activo.

**Rationale**: es el patrón conocido de Keycloak "frontend URL ≠ backend URL" y evita tocar el `iss`
central. **Riesgo**: `openid-client` valida `iss`/endpoints desde el discovery; habrá que **forzar** el
authorization_endpoint al host del navegador (override) y dejar el resto interno. Punto más probable de
ajuste en la 1ª corrida (análogo al host dual de `024` D3).

**Alternativas descartadas**: cambiar `KC_HOSTNAME` a un host compartido (rompería el `iss` de todos);
poner Keycloak solo en localhost (rompería el backchannel de los servicios internos).

---

## D4 — Propagación y match de `sub` (US2)

**Decisión**: el AS fija `accountId = sub` de Keycloak; node-oidc-provider lo emite como `sub` del token de
step-up. En `confirmar_pago`, antes de capturar, el MCP **compara** `sub` del token con `IntentPago.sub`;
si difieren ⇒ **`pago_no_autorizado`** (estado existente, sin estados nuevos), sin capturar. Es una adición
**contenida** en el handler; `binding.py` (importe/beneficiario) **no** cambia.

**Rationale**: es el valor de seguridad de la federación (Principio IV/VIII). El `sub` de Keycloak de
`cli-001` ya es `cli-001`, igual que el `sub` del JWT que inició el pago → coincide para el dueño y difiere
para un tercero. Reusar `pago_no_autorizado` evita ampliar la máquina de estados.

**Alternativas descartadas**: no verificar identidad (federación = solo comodidad); meter el match en
`binding.py` (mezcla responsabilidades: binding = detalle del pago; identidad = quién autoriza).

---

## D5 — No-regresión y alcance de SEC-018

**Decisión**: el **AS fake** se conserva para pruebas offline; Device Grant + RAR + binding de `024`/`020`
no cambian. El match de `sub` se prueba offline con un doble que emite un token con `sub` distinto. SEC-018
**se reduce** (sin usuario local); **residuos**: TLS self-signed del demo + secreto de prueba del cliente
`stepup-as` (clase SEC-012).

**Rationale**: preserva la suite determinista y acota honestamente qué cierra la feature.

---

## Riesgos de integración (no verificables aquí)

1. **D3 split host**: forzar el authorization_endpoint al host del navegador sin romper la validación de
   `iss`/discovery de `openid-client`. Ajuste probable en la 1ª corrida.
2. **node-oidc-provider + interacción de federación**: la interacción custom que hace de RP y finaliza con
   `accountId = sub` depende de la API de la versión; no validable sin stack vivo.
3. **`sub` en el token de step-up**: confirmar que node-oidc-provider pone `accountId` como `sub` del
   access token que lee el MCP (coherente con `claims_de_token`).
