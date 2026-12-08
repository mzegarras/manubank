# Data Model — 026 Step-up con RAR nativo en Keycloak

No hay entidades de negocio nuevas. El "modelo" es: la **forma del claim** que la extensión de Keycloak debe
emitir, la **config del cliente device**, el **cableado del MCP** y los invariantes.

## 1. Claim `authorization_details` que la extensión DEBE emitir (= lo que `binding.py` lee)

```json
{
  "type": "payment_initiation",
  "paymentId": "<id del intent>",
  "instructedAmount": { "amount": "<importe>", "currency": "<moneda>" },
  "creditorAccount": { "masked": "<beneficiario enmascarado>" },
  "creditorAccountHash": "<SHA-256 normalizado del beneficiario>"
}
```

Reglas (de `binding.py`, **no cambian**): `binding_coincide` exige `type == "payment_initiation"` e igualdad
de `paymentId` + `instructedAmount.amount` (Decimal) + `instructedAmount.currency` + `creditorAccountHash`.
El token se decodifica **sin verificar firma** (`claims_de_token`), así que la extensión solo debe **colocar
el claim**; no hace falta cablear JWKS para este token. El valor **viene** del `authorization_details` que el
MCP envía en la petición device (la extensión lo **captura** y lo **re-emite**, idéntico).

## 2. Cliente device en el realm (`keycloak/realms/manubank-realm.json`)

| Campo | Valor (demo) | Para qué |
|---|---|---|
| `clientId` | `stepup-device` | Cliente del Device Grant que usa el MCP |
| `publicClient` | `true` | El MCP envía solo `client_id` (sin secreto) al device/token |
| `attributes.oauth2.device.authorization.grant.enabled` | `"true"` | Habilita el Device Authorization Grant |
| protocolMapper | `payment-authorization-details` (de la extensión) | Emite el claim `authorization_details` en el token |

- Se **elimina** el cliente `stepup-as` (era del AS node).
- El `sub` del usuario `cli-001` ya es `cli-001` → el match de identidad de `025` funciona.

## 3. Config del MCP (`src/shared/config.py`)

| Campo | Env var | Valor (demo) | Significado |
|---|---|---|---|
| `pago_as_url` | `MANUBANK_PAGO_AS_URL` | `https://sso.manubank.test:8443/realms/manubank` | Base del AS = Keycloak (HTTPS para el navegador) |
| `pago_as_client_id` | `MANUBANK_PAGO_AS_CLIENT_ID` | `stepup-device` | Cliente device de Keycloak (nuevo; antes se usaba `oidc_client_id`) |
| `pago_as_verify_tls` | `MANUBANK_PAGO_AS_VERIFY_TLS` | `false` | Keycloak con TLS self-signed (demo) — reutilizado de la depuración en vivo |

`server.py` pasa `client_id=_config.pago_as_client_id` a `AutorizacionStepUpHttp` (antes `oidc_client_id`).
Es cableado, no lógica.

## 4. Extensión Java (`keycloak-rar-extension/`)

- **`PaymentAuthorizationDetailsMapper`** (ProtocolMapper OIDC): añade el claim `authorization_details` al
  access token, tomándolo de donde se preservó el valor del device request.
- **`DeviceRarCapture`** (el punto de **RIESGO**): captura/preserva el `authorization_details` que el device
  endpoint de Keycloak **descarta**, asociándolo al device code / sesión para que el mapper lo lea.
- Registro vía `META-INF/services`. Empaquetado como JAR, horneado en la imagen custom (`kc.sh build`).

## 5. Invariantes (ver `contracts/rar-token.md`)

- **INV-026-1** — Con `MANUBANK_PAGO_AS_URL` apuntando a Keycloak, `_construir`… usa `AutorizacionStepUpHttp`
  (no el fake).
- **INV-026-2** — El token aprobado por Keycloak lleva `authorization_details` con la forma de §1;
  `binding_coincide` da True solo si coincide con el intento (cubierto por tests de `020`/`024` con el fake).
- **INV-026-3** — `confirmar_pago` captura solo si binding **y** `sub` coinciden (identidad `025`); si no ⇒
  `pago_no_autorizado`.
- **INV-026-4** — El `iss` central (`http://keycloak:8080/realms/manubank`) **no** cambia.
- **INV-026-5** — `pago-stepup-as` **no existe** (servicio, código, cliente `stepup-as`); el step-up usa solo
  Keycloak.
- **INV-026-6** — Keycloak sigue **sin** ser target del gateway; el MCP sin puerto de host.
- **INV-026-7** — Suite offline verde con el fake (sin red).
