# Data Model — 029 Retiro del step-up de pago

Describe cómo quedan las entidades de pago **después** de retirar el Device Grant + node-oidc-provider. Solo se
listan los cambios respecto del estado actual (`019`/`020`); lo no mencionado se conserva.

## 1. `IntentPago` (almacén en memoria del MCP de cuentas)

Campos que **se eliminan** (existían solo por el step-up):

| Campo | Motivo de retiro |
|---|---|
| `device_code: str \| None` | handle del Device Grant (RFC 8628); sin device flow no aplica |
| `token_transaccion: str \| None` | access token del AS para verificar binding/identidad; sin step-up no aplica |
| `beneficiario_hash: str` | hash para el RAR/binding (`020`); sin binding no aplica |

Campos que **se conservan**: `payment_id` (opaco; gate + idempotencia), `origen` (resuelto por `id_ref`),
`beneficiario_masked`, `importe`, `moneda`, `concepto` (saneado), `reserva_ref` (liga a la reserva del core),
`estado`, `folio`, marca de tiempo/TTL.

## 2. `EstadoIntent` (máquina de estados)

| Estado | Acción |
|---|---|
| `pendiente` | **se conserva**: preparado, a la espera de confirmación (ahora captura directa) |
| `ejecutado` | **se conserva**: pago aplicado en el core (folio fijado); replay idempotente |
| `expirado` | **se conserva**: el intent/reserva venció por TTL antes de confirmarse |
| `autorizando` | **se elimina**: Device Grant iniciado |
| `aprobado` | **se elimina**: el AS aprobó; token obtenido |
| `rechazado` | **se elimina**: el AS rechazó |
| `no_autorizado` | **se elimina**: el binding del token no coincidió (`020`/SEC-015) |

Transición final: `pendiente` → (`confirmar_pago` captura en el core) → `ejecutado`; o `pendiente`/cualquiera →
`expirado` por TTL.

## 3. `ResumenPago` (vista al agente/LLM)

Sin cambios de forma: `payment_id`, `origen_masked`, `beneficiario_masked`, `importe`, `moneda`, `concepto`.
Nunca expone número de origen ni beneficiario en claro (se conserva el enmascarado/saneo).

## 4. Resultados y auditoría

- `src/shared/resultado.py` → `MENSAJES["pagos"]`: **se eliminan** las entradas `requiere_autorizacion`,
  `pago_pendiente`, `pago_rechazado`, `pago_no_autorizado`. Se conservan `pago_preparado`, `pago_realizado`,
  `pago_expirado` (reformulado: "el pago preparado expiró; vuelve a prepararlo"), `fondos_insuficientes`,
  `datos_invalidos`.
- `src/shared/auditoria.py` → `Resultado`: **se eliminan** `pago_rechazado` y `pago_no_autorizado` (ya no se
  producen). Se conservan `pago_preparado`, `pago_realizado`, `pago_expirado`, `reserva_registrada`,
  `fondos_insuficientes`, y los transversales (`no_pertenece`, `no_autenticado`, `error_origen`).

## 5. Configuración

Se eliminan de `src/shared/config.py` y `.env.example`: `pago_as_url` (`MANUBANK_PAGO_AS_URL`),
`pago_as_verify_tls` (`MANUBANK_PAGO_AS_VERIFY_TLS`), `MANUBANK_STEPUP_OIDC_*`, y la allowlist
(`MANUBANK_PAGO_DOMINIOS_PERMITIDOS`) si queda sin uso tras retirar la validación de URL.

## Invariantes (INV-029-*)

- **INV-029-1**: `confirmar_pago` captura en el core en la **primera** llamada de un intent `pendiente` válido;
  no existe estado intermedio `autorizando`/`pendiente`-de-autorización.
- **INV-029-2**: el replay de `confirmar_pago` sobre un intent `ejecutado` devuelve el **mismo folio** y no
  vuelve a debitar (idempotencia conservada).
- **INV-029-3**: `IntentPago` no tiene `device_code`, `token_transaccion` ni `beneficiario_hash`.
- **INV-029-4**: `EstadoIntent` no tiene `autorizando`/`aprobado`/`rechazado`/`no_autorizado`.
- **INV-029-5**: el beneficiario y el concepto siguen enmascarado/saneado en toda salida (no regresa SEC-004).
