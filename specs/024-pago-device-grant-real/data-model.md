# Data Model — 024 Device Grant + RAR reales para el step-up

No hay entidades de negocio nuevas (el pago/reserva/captura son de `019`/`020`/`021`). El "modelo" es la
**configuración**, el **objeto RAR** que viaja en el token y el **registro de cliente** del AS.

## 1. Configuración afectada

| Campo | Env var | Hoy | Con 024 (demo) | Significado |
|---|---|---|---|---|
| `pago_as_url` | `MANUBANK_PAGO_AS_URL` | vacío ⇒ AS **fake** | `https://auth.manubank.test` ⇒ AS **real** | Base del AS de step-up. Seteada ⇒ `server.py` usa `AutorizacionStepUpHttp`. |
| `pago_dominios_permitidos` | `MANUBANK_PAGO_DOMINIOS_PERMITIDOS` | `manubank.test` | `manubank.test` (sin cambio) | Allowlist https del validador del cliente. |
| `pago_poll_seg` / `pago_poll_max_seg` | `MANUBANK_PAGO_POLL_SEG` / `_MAX_SEG` | 3 / 300 | igual | Cadencia/tope del polling del cliente. |

El AS real **no** se activa en pruebas: la suite offline sigue con el fake (`pago_as_url` vacío).

## 2. Objeto RAR `payment_initiation` (en el access token)

Lo que el AS DEBE reflejar en el claim `authorization_details` del token (forma que `binding.py` ya lee):

```json
{
  "type": "payment_initiation",
  "paymentId": "<id del intent>",
  "instructedAmount": { "amount": "<importe>", "currency": "<moneda>" },
  "creditorAccount": { "masked": "<beneficiario enmascarado>" },
  "creditorAccountHash": "<SHA-256 normalizado del beneficiario>"
}
```

Reglas (de `binding.py`, no cambian):
- `binding_coincide` exige `type == "payment_initiation"` y **igualdad** de `paymentId`, `instructedAmount.amount`
  (Decimal), `instructedAmount.currency` y `creditorAccountHash` con el `IntentPago`.
- Ausencia del claim, token ilegible o cualquier desajuste ⇒ **False** ⇒ no se captura (fail-closed).
- El AS recibe **solo** `masked` + `creditorAccountHash`; **nunca** el número en claro (FR-006).

## 3. Registro de cliente en el AS (node-oidc-provider)

- **Cliente device-grant** (público) cuyo `client_id` coincide con el que envía `AutorizacionStepUpHttp`
  (= `MANUBANK_OIDC_CLIENT_ID` del MCP, hoy `mcp-cuentas`, o un id dedicado configurable).
- Grant habilitado: `urn:ietf:params:oauth:grant-type:device_code`.
- Tipo RAR permitido: `payment_initiation`.
- Access token: **JWT**; rutas `device_authorization`/`token` **estilo Keycloak** (ver contrato).

## 4. Interacción de usuario (demo)

- Usuario local mínimo en el AS.
- Pantalla de **consentimiento** que muestra `instructedAmount` + `creditorAccount.masked` del
  `authorization_details` antes de aprobar (FR-003). Aprobar/denegar transiciona el device_code
  (→ `access_token` con el claim / `access_denied` / expiración).

## 5. Invariantes (ver `contracts/as-stepup.md`)

- **INV-024-1** — Con `MANUBANK_PAGO_AS_URL` seteada, `server.py` construye `AutorizacionStepUpHttp` (no el fake).
- **INV-024-2** — El token aprobado porta `authorization_details` con la forma de §2; `binding_coincide` da True solo si coincide con el intento.
- **INV-024-3** — Una autorización de un pago A no captura un pago B / importe / beneficiario distintos ⇒ `pago_no_autorizado`.
- **INV-024-4** — La URL de verificación es `https` + host en allowlist; si no, el cliente cancela (fail-closed) sin abrir nada.
- **INV-024-5** — El AS recibe solo hash + masked del beneficiario (0 en claro).
- **INV-024-6** — El AS no es target del gateway; el MCP sigue sin puerto de host.
- **INV-024-7** — La suite offline pasa sin red usando el AS fake.
