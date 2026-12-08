# Data Model — 025 Federación del login del AS de step-up

No hay entidades de negocio nuevas. El "modelo" es: el **cliente del realm** nuevo, la **identidad del
autorizador**, la **config del brokering** del AS y la regla de **match de `sub`**.

## 1. Cliente nuevo en el realm (`keycloak/realms/manubank-realm.json`)

| Campo | Valor (demo) | Para qué |
|---|---|---|
| `clientId` | `stepup-as` | Cliente OIDC que usa el AS para el auth-code del brokering |
| `publicClient` | `false` | El AS es confidential (servidor) |
| `standardFlowEnabled` | `true` | Authorization code (el único que lo tendrá) |
| `redirectUris` | `["https://auth.manubank.test:9005/federacion/callback"]` | Callback del AS |
| `secret` | por entorno (prueba) | Credencial del cliente — **clase SEC-012** |

El `sub` del usuario `cli-001` ya es `cli-001` (id = username + `oidc-sub-mapper`): coincide con el dueño
del pago.

## 2. Identidad del autorizador

- Tras el brokering, el AS obtiene el **`sub`** del `id_token` de Keycloak (= `cli-001` para ese usuario).
- Se fija como `accountId` en la interacción ⇒ node-oidc-provider lo emite como **`sub`** del token de
  step-up.

## 3. Config del brokering en el AS (env)

| Var | Ejemplo | Canal |
|---|---|---|
| `MANUBANK_STEPUP_OIDC_ISSUER` | `http://keycloak:8080/realms/manubank` | **Backchannel** (token/userinfo/jwks) |
| `MANUBANK_STEPUP_OIDC_BROWSER_BASE` | `http://localhost:8081/realms/manubank` | **Frontchannel** (redirect del navegador) — D3 |
| `MANUBANK_STEPUP_OIDC_CLIENT_ID` | `stepup-as` | Cliente del realm |
| `MANUBANK_STEPUP_OIDC_CLIENT_SECRET` | (prueba) | Secreto del cliente |
| `MANUBANK_STEPUP_OIDC_REDIRECT_URI` | `https://auth.manubank.test:9005/federacion/callback` | Callback del AS |

Se **elimina** el usuario demo local (`MANUBANK_STEPUP_DEMO_PASS` deja de usarse).

## 4. Regla de match de `sub` (US2) — en `confirmar_pago`

Antes de capturar, además del binding de `024`/`020`:

```
sub(token_step-up) == IntentPago.sub   ?  continuar  :  pago_no_autorizado  (fail-closed, sin capturar)
```

- No añade estados (reusa `pago_no_autorizado`).
- `binding.py` (importe/moneda/beneficiario/paymentId) **no** cambia; el match de `sub` vive en el handler.

## 5. Invariantes (ver `contracts/federacion-stepup.md`)

- **INV-025-1** — El AS **no** tiene usuario/credencial local; la autenticación es siempre contra Keycloak.
- **INV-025-2** — Con sesión activa en Keycloak, autorizar un pago **no** pide re-login (SSO).
- **INV-025-3** — El token de step-up porta `sub` = identidad real (Keycloak) del autorizador.
- **INV-025-4** — `confirmar_pago` captura **solo** si `sub(token) == IntentPago.sub`; si difiere ⇒ `pago_no_autorizado`.
- **INV-025-5** — Keycloak caído / login cancelado ⇒ no se aprueba ni captura (fail-closed).
- **INV-025-6** — El `iss` central (`http://keycloak:8080/realms/manubank`) **no** cambia; MCP/core/vault/gateway siguen validando igual.
- **INV-025-7** — El AS sigue sin ser target del gateway; suite offline verde con el fake.
