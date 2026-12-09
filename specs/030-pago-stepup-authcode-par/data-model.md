# Data Model — 030 Autorización fuerte del pago (Keycloak + binding del lado del banco)

Cambios respecto del estado actual (`020`/`021`/`029`). Lo no mencionado se conserva.

## 1. `reservas` (core, SQLite durable) — columnas nuevas de correlación OAuth

| Columna | Tipo | Regla |
|---|---|---|
| `state` | TEXT NULL | marca de correlación de un solo uso (CSPRNG); se fija al iniciar la autorización; única |
| `code_verifier` | TEXT NULL | secreto PKCE del canje; **solo uso interno del core**, nunca sale; se borra tras verificar |
| `state_usado` | INTEGER NOT NULL DEFAULT 0 | 1 cuando la vuelta consumió el `state` (anti-replay) |
| `acr_exigido` | TEXT NULL | nivel de autenticación exigido al autorizador (p. ej. `strong`) |
| `autorizador_sub` | TEXT NULL | `sub` del token de step-up que autorizó (debe == `sub` dueño); auditable, no PII |
| `auth_expira_en` | TEXT NULL | vigencia de la solicitud de autorización (≤ `expira_en` de la reserva) |

Reglas: `state`/`code_verifier` se **borran** tras capturar o cerrar; `state` es único mientras viva; el
detalle del pago (importe/moneda/beneficiario) **ya existe** en la reserva — no se duplica ni se envía al AS.

## 2. Estado de la reserva (core)

`registrada` → (`procesar_vuelta` verifica y, en una transacción, autoriza + captura) → `capturada`.
Cierres: `cerrada` (rechazo/binding no coincide/`state` inválido/`acr` insuficiente/`iss` ajeno) o `expirada`
(TTL). La "autorización" es un paso **dentro** de la transacción de captura (no un estado persistente
intermedio); su rastro queda en `autorizador_sub`/`state_usado`.

## 3. `IntentPago` / `EstadoIntent` (almacén del MCP)

- `EstadoIntent` **recupera** `autorizando` (retirado en `029`): `pendiente` → (1.ª `confirmar_pago`) →
  `autorizando` → (poll ve `capturada`) → `ejecutado`; o → `expirado`.
- `IntentPago` **no** recupera `device_code`/`token_transaccion`/`beneficiario_hash` (siguen fuera, `029`): el
  MCP no toca el AS ni el token; solo sondea el estado de la reserva.

## 4. Resultados y auditoría

- `resultado.MENSAJES["pagos"]` **recupera** `requiere_autorizacion`, `pago_pendiente`, `pago_rechazado`
  (retirados en `029`); conserva `pago_preparado`, `pago_realizado`, `pago_expirado`, `fondos_insuficientes`,
  `datos_invalidos`.
- `auditoria.Resultado` **recupera** `pago_rechazado`; conserva el resto. (No reaparece `pago_no_autorizado`:
  el binding ahora lo hace el core y un fallo de binding/identidad/acr/iss/state ⇒ `pago_rechazado`, cerrando
  la reserva.) Nunca PII: ni enlace, ni importe, ni beneficiario, ni `code`/token/`state`.

## 5. Configuración

- Core: URL de Keycloak (backchannel), `client_id` del cliente del core, **clave privada** del
  `private_key_jwt`, `redirect_uri` del borde, `acr` exigido, TTL de la solicitud.
- MCP: `MANUBANK_PAGO_BORDE_URL` (base del enlace, p. ej. `https://pagos.manubank.test`).
- Agente: `MANUBANK_PAGO_DOMINIOS_PERMITIDOS` (allowlist del enlace), `MANUBANK_PAGO_POLL_SEG`,
  `MANUBANK_PAGO_POLL_MAX_SEG` (revividos de `019`, retirados en `029`).

## Invariantes (INV-030-*)

- **INV-030-1**: el core captura **solo** tras verificar, en la vuelta: `state` válido+no usado, `iss`
  esperado, token (firma/`iss`/`aud`/`exp`), `acr`≥exigido, `sub`==dueño, y la reserva ligada por `state`
  intacta. Cualquier fallo ⇒ no captura + reserva `cerrada` (fail-closed).
- **INV-030-2**: `state` es de **un solo uso**: una segunda vuelta con el mismo `state` no vuelve a autorizar.
- **INV-030-3**: autorizar + capturar es **atómico** e idempotente por `payment_id` (replay ⇒ mismo folio, sin
  re-debitar).
- **INV-030-4**: el **importe/beneficiario nunca** se envían al AS; el `code_verifier`, el token y el `state`
  **nunca** salen del core y se **borran** tras verificar.
- **INV-030-5**: el **enlace** no entra al contexto del modelo; el MCP lo devuelve en `requiere_autorizacion` y
  el cliente del agente lo intercepta (HTTPS + allowlist).
- **INV-030-6**: el MCP resuelve `confirmar_pago` **consultando el estado de la reserva** en el core; no inicia
  la autorización ni ve el token.
