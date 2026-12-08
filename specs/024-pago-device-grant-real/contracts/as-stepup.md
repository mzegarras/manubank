# Contrato — AS de step-up (lo que el MCP consume) y verificación

El AS de step-up es **servicio externo** desde la óptica del MCP. El contrato efectivo es el conjunto de
endpoints que `AutorizacionStepUpHttp` ya consume y la **forma del token** que `binding.py` exige. Las
pruebas (offline con el fake) y la verificación viva (quickstart) comprueban los INV-024-*.

## Endpoints que el MCP consume (deben existir en el AS con estas rutas)

### Device Authorization — `POST {base}/protocol/openid-connect/auth/device`

Request (form) que envía el MCP:
- `client_id` (= id del cliente device-grant)
- `scope=openid`
- `authorization_details` = JSON array con un objeto `payment_initiation` (ver data-model §2)

Response 200 (esperada por el cliente):
- `verification_uri_complete` (o `verification_uri`) — **HTTPS + host en allowlist** (el navegador la abre)
- `device_code`
- (`user_code`, `expires_in`, `interval` — estándar RFC 8628)

### Token poll — `POST {base}/protocol/openid-connect/token`

Request (form):
- `client_id`
- `grant_type=urn:ietf:params:oauth:grant-type:device_code`
- `device_code`

Responses que el cliente mapea:
- 200 con `access_token` (**JWT** con el claim `authorization_details`) ⇒ `aprobado`
- `error=authorization_pending` | `slow_down` ⇒ `pendiente`
- `error=access_denied` ⇒ `rechazado`
- `error=expired_token` ⇒ `expirado`
- cualquier otro error / caída ⇒ el MCP lo trata como origen no disponible (`error_origen`)

## Forma del token aprobado (lo que el banco reverifica)

El `access_token` DEBE ser un **JWT** cuyo claim `authorization_details` contenga el objeto
`payment_initiation` de data-model §2. `binding.py` lo **decodifica sin verificar firma** y exige igualdad en
`paymentId` + `instructedAmount.amount` + `instructedAmount.currency` + `creditorAccountHash`.

## Invariantes verificables

- **INV-024-1** — `MANUBANK_PAGO_AS_URL` seteada ⇒ `_construir`… usa `AutorizacionStepUpHttp`. *(unit, sin red)*
- **INV-024-2** — Token con `authorization_details` que coincide ⇒ `binding_coincide` True; cualquier desajuste/ausencia ⇒ False. *(unit sobre `binding.py`, ya cubierto por tests de `020`; se añade un caso con token "estilo AS real")*
- **INV-024-3** — `confirmar_pago` con binding no coincidente ⇒ `pago_no_autorizado`, sin capturar. *(contract, con fake parametrizado)*
- **INV-024-4** — URL no-https o host fuera de allowlist ⇒ el cliente cancela sin abrir ni sondear. *(ya cubierto por tests de `019`/url_allowlist; se reafirma)*
- **INV-024-5** — Al AS solo se le envía `creditorAccount.masked` + `creditorAccountHash` (0 número en claro). *(inspección del request de `iniciar`)*
- **INV-024-6** — El AS no aparece como target en `gateway/agentgateway/config.yaml`; `mcp-cuentas` sin `ports`. *(structural / inspección del compose)*
- **INV-024-7** — Suite offline verde sin red (AS fake). *(pytest -q)*

## Verificación viva (quickstart)

El Device Grant real contra el AS (navegador + aprobación + captura) se valida en `quickstart.md`; requiere
stack vivo y `ANTHROPIC_API_KEY`, por lo que **no** es una eval automática.

## Fuera de alcance

- Verificación de **firma** del token de step-up (diseño `[020]`: verificación por contenido).
- Federación del login del AS al proveedor de identidad (SSO).
- Cierre de la parte **OBO-preview** de SEC-013.
