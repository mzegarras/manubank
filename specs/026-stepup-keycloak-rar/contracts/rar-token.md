# Contrato — Token RAR de Keycloak (lo que el MCP consume) + invariantes

Keycloak es **servicio externo** desde la óptica del MCP. El contrato es: los endpoints que el MCP ya
consume (device-authorization + token poll) y la **forma del token** que `binding.py` exige. La extensión
Java es lo que hace que Keycloak **cumpla** este contrato.

## Endpoints que el MCP consume (de Keycloak)

### `POST {realm}/protocol/openid-connect/auth/device`
Request (form) del MCP: `client_id=stepup-device`, `scope=openid`, `authorization_details=<JSON>`.
- **La extensión DEBE capturar** `authorization_details` (Keycloak lo descarta de serie) y asociarlo al
  `device_code`.
- Response 200: `verification_uri_complete` (**HTTPS + `*.manubank.test`**, cumple la allowlist del cliente),
  `device_code`, `user_code`, `expires_in`.

### `POST {realm}/protocol/openid-connect/token`
Request (form): `client_id=stepup-device`, `grant_type=urn:ietf:params:oauth:grant-type:device_code`,
`device_code`.
- Responses estándar: `authorization_pending`/`slow_down` ⇒ pendiente; `access_denied` ⇒ rechazado;
  `expired_token` ⇒ expirado; 200 con `access_token` (**JWT**) ⇒ aprobado.
- **El `access_token` DEBE llevar el claim `authorization_details`** (forma de `data-model.md` §1), puesto por
  el `PaymentAuthorizationDetailsMapper`.

## Verificación en el MCP (sin cambios)

`confirmar_pago` → (1) `binding_coincide` (paymentId + importe + moneda + hash) y (2) match de identidad
(`sub` del token == dueño). Cualquiera que falle ⇒ `pago_no_autorizado`, sin capturar (fail-closed).

## Invariantes verificables

- **INV-026-2/3** (binding + identidad) — **ya cubiertos offline** por los tests de `020`/`024`/`025` con el
  **fake** (que emite el mismo claim + `sub`): no requieren Keycloak. Se reafirma que `binding.py`/el match no
  cambian.
- **INV-026-5** (retiro de node) — `grep`/inspección: no existe `pago-stepup-as/`, ni el servicio en compose,
  ni el cliente `stepup-as` en el realm.
- **INV-026-4/6** (iss intacto / aislamiento) — `KC_HOSTNAME`/issuer central sin cambios; Keycloak no es
  target del gateway; `mcp-cuentas` sin `ports`.
- **INV-026-1/7** (selección de AS / offline) — `MANUBANK_PAGO_AS_URL` seteada ⇒ cliente HTTP; suite offline
  verde con el fake.
- **El claim en el token real** (la extensión Java funciona) — **NO verificable offline**; se comprueba en el
  **quickstart** (build de la imagen custom + device grant real + inspección del token).

## Fuera de alcance / riesgo

- La **extensión Java** (captura + mapper) es la pieza de **riesgo**: no se compila/valida en este entorno y
  el combo device-grant+RAR no está soportado por Keycloak (research R1). Puede requerir iteración profunda.
- La parte **OBO-preview** de SEC-013 sigue abierta (ortogonal).
