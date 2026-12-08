# Contrato — Federación del step-up a Keycloak + match de identidad

## Brokering OIDC (el AS como RP contra Keycloak)

- El AS inicia un **authorization code** contra Keycloak cuando el usuario debe autenticarse para aprobar
  un pago:
  - **Authorization endpoint** (navegador): host browser-reachable de Keycloak (frontchannel, D3).
  - **Token/userinfo/jwks** (servidor): `iss` interno `http://keycloak:8080/realms/manubank` (backchannel).
  - **redirect_uri**: callback del AS (`/federacion/callback`), registrado en el cliente `stepup-as`.
- El AS extrae el `sub` del `id_token` y finaliza la interacción con `accountId = sub`. **No** hay usuario
  local.

## Token de step-up (lo que el MCP reverifica)

El access token JWT sigue portando el `authorization_details` (`024`, binding de importe/beneficiario) y,
**además**, un `sub` = identidad real del autorizador (Keycloak). El MCP:
1. verifica el **binding** (`binding.py`, sin cambios): paymentId + importe + moneda + hash beneficiario;
2. verifica el **match de identidad** (nuevo, en `confirmar_pago`): `sub(token) == IntentPago.sub`.
Si cualquiera falla ⇒ **`pago_no_autorizado`**, sin capturar (fail-closed).

## Invariantes verificables

- **INV-025-4** (identidad↔dueño) — token con `sub` distinto del `IntentPago.sub` ⇒ `pago_no_autorizado`;
  con `sub` igual (y binding OK) ⇒ captura. *(unit/contract con doble que emite `sub` controlado)*
- **INV-025-1/3** — el AS no autentica con usuario local; el `sub` del token proviene de Keycloak.
  *(inspección del AS; verificación viva del brokering en quickstart)*
- **INV-025-2** — SSO: con sesión activa en Keycloak no se pide re-login. *(quickstart)*
- **INV-025-5** — Keycloak caído / login cancelado ⇒ no captura. *(quickstart + el fail-closed del match en unit)*
- **INV-025-6** — `iss` central sin cambios: los tests de verificación OIDC existentes (MCP/core/vault)
  siguen verdes; `grep` confirma `KC_HOSTNAME: http://keycloak:8080` intacto. *(structural + suite)*
- **INV-025-7** — AS no es target del gateway (reafirma INV-024-6); suite offline verde con el fake.

## Fuera de alcance

- Cambiar el `iss` central o la identidad de los demás tramos (OBO, resource-server).
- Endurecer el TLS del AS o el secreto del cliente `stepup-as` (residuos de demo: SEC-018 / clase SEC-012).
- Logout federado / gestión de sesión avanzada.
