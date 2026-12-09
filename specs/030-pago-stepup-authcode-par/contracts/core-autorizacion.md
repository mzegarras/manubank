# Contrato — Core (banco) como cliente OAuth: autorización y estado de la reserva

El core es el **cliente OAuth** y la **fuente de verdad** del cobro. Tres endpoints nuevos/ajustados, todos
**resource-server** (verifican `aud`+scope del llamante antes de la lógica; el borde/MCP presentan su token).

## `POST /cuentas/pagos/reservas/{payment_id}/autorizacion` — iniciar (lo llama el borde)

- Verifica reserva: existe, del dueño, `registrada`, no vencida ⇒ si no, error (404/410) ⇒ borde: "no válido".
- Genera `state` + `code_verifier` + `code_challenge`; los **guarda con la reserva** (`state_usado=0`,
  `acr_exigido`, `auth_expira_en`).
- Hace **PAR (RFC 9126)** a Keycloak autenticándose con **private_key_jwt (RFC 7523)**:
  `response_type=code`, `redirect_uri` del borde, `code_challenge` (PKCE), `acr_values`, `state`.
- Respuesta: `{ authorize_url, importe, moneda, beneficiario_masked }` (para que el borde muestre la página).
  **Nunca** `code_verifier`/`state` al borde más allá de lo que va en la `authorize_url` opaca.

## `POST /cuentas/pagos/autorizacion/vuelta` — procesar la vuelta (lo llama el borde)

Entrada: `{ code, state, iss }`. El core, **fail-closed**, en orden:

1. Resuelve `state` → reserva; debe existir, estar **vigente** y **no usada**; marca `state_usado=1`.
2. Verifica **`iss`** (RFC 9207) == emisor esperado.
3. Canjea `code` en `/token` con `code_verifier` + private_key_jwt.
4. Verifica el **token offline** (JWKS, `iss`, `aud`, `exp`, RFC 9068).
5. Compara **binding**: la reserva ligada por `state` existe y no cambió (importe/moneda/beneficiario intactos).
6. Verifica **identidad**: `sub` del token == dueño de la reserva (`025`).
7. Verifica **`acr`** ≥ `acr_exigido`.
8. Si todo ✓: **autoriza + captura** en una transacción (revalida fondos, debita, genera folio, `capturada`).
9. **Descarta** el token y **borra** `state`/`code_verifier`.

Respuesta al borde: `{ resultado: aprobado | rechazado | expirado }` — **sin** folio ni datos del pago.
Cualquier fallo de 1–7 ⇒ no captura + reserva `cerrada` ⇒ `rechazado`.

## `GET /cuentas/pagos/reservas/{payment_id}` — estado (lo consulta el MCP)

- Devuelve `{ estado, folio? }` de la reserva del dueño: `registrada` | `capturada` (con `folio`) | `cerrada`
  | `expirada`. Ajena/inexistente ⇒ 404 (indistinguible). No expone importe/beneficiario/`state`.

## Invariantes

- **INV-030-10**: `autorizacion/vuelta` es el **único** camino que lleva una reserva a `capturada`; una captura
  directa sin vuelta verificada no existe (se retiró la de `029`).
- **INV-030-11**: la verificación (1–7) ocurre **antes** de tocar el saldo; es offline (JWKS) salvo el canje
  `/token`; fail-closed.
- **INV-030-12**: `GET estado` no filtra PII; es la vía por la que el MCP resuelve `confirmar_pago`.
