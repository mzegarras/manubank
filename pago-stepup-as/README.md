# pago-stepup-as — AS de step-up de pago `[024]`

Authorization server **dedicado del borde** para la autorización fuerte del pago: **Device Authorization
Grant (RFC 8628) + Rich Authorization Requests (RFC 9396)** con `node-oidc-provider`. Emite un **access
token JWT** con `authorization_details` (`payment_initiation`: paymentId + importe + moneda + hash del
beneficiario) que el MCP de cuentas **reverifica** a la vuelta (binding, SEC-015/`[020]`).

- **No reemplaza a Keycloak**: identidad de usuario, OBO/token-exchange y verificación resource-server
  siguen en Keycloak. Esto solo hace el step-up del pago.
- **No es target del gateway** (Principio X). Es alcanzable por el **navegador del cliente** (TLS) y por el
  **polling saliente** del MCP.
- **Rutas estilo Keycloak** (`/protocol/openid-connect/auth/device`, `/protocol/openid-connect/token`) para
  que `AutorizacionStepUpHttp` y `binding.py` del MCP **no cambien**.

## ⚠️ Estado: scaffold NO validado en vivo

Este servicio se escribió sin poder ejecutarlo/iterarlo contra `node-oidc-provider` real. Puntos marcados
como «RIESGO» en `server.js` (formato JWT del access token, inclusión del `authorization_details` como
claim, API de `Grant` para asociar el RAR) **muy probablemente requieran un ajuste** en la primera corrida.
Verificación: `specs/024-pago-device-grant-real/quickstart.md` Parte B.

## Config (env)

| Var | Default | Para qué |
|---|---|---|
| `MANUBANK_STEPUP_ISSUER` | `https://auth.manubank.test` | Issuer y base única (navegador + polling del MCP) |
| `MANUBANK_STEPUP_CLIENT_ID` | `mcp-cuentas` | Debe coincidir con el `client_id` que envía el MCP |
| `MANUBANK_STEPUP_PORT` | `9005` | Puerto HTTPS |
| `MANUBANK_STEPUP_DEMO_PASS` | `demo` | Clave del usuario demo (SEC-018) |

## TLS

Genera el cert self-signed antes de construir (ver `tls/README.md`). **SEC-018**: demo, no endurecido.
