# Contrato — Pago sin step-up (preparar / confirmar) tras el retiro

Define el contrato de las dos tools de pago **después** de retirar el Device Grant + node-oidc-provider. El
contrato `{estado, mensaje, datos}` y el gate del Principio VIII se conservan; desaparece la capa de
autorización out-of-band.

## `preparar_pago` (sin cambios de forma)

- Valida pertenencia del **origen por `id_ref`** (vault `009`), sanea el concepto (`016`), enmascara el
  beneficiario, **registra la reserva** en el core (`020`/`021`) y emite el `payment_id`.
- **Estados**: `pago_preparado` (ok, con `ResumenPago`), `datos_invalidos`, `no_pertenece`, `no_autenticado`,
  `error_origen`. (Sin cambios respecto de hoy.)

## `confirmar_pago` (reescrito: captura directa)

Entrada: `payment_id` (selector/gate; nunca identidad) + identidad fuera de banda (`jwt_usuario`, excluido del
schema, Principio IV). **Ya no** devuelve URL ni es *pollable* por autorización.

| Situación | Estado devuelto | Efecto |
|---|---|---|
| JWT inválido | `no_autenticado` | no toca el core |
| `payment_id` ausente/ajeno en la terna | `no_pertenece` | indistinguible (anti-enumeración) |
| intent ya `ejecutado` | `pago_realizado` | **mismo folio** (replay idempotente, INV-029-2) |
| intent/reserva vencido por TTL | `pago_expirado` | cierra la reserva |
| intent `pendiente` + fondos ok | `pago_realizado` | **captura por `payment_id`** en el core (débito durable) |
| fondos insuficientes | `fondos_insuficientes` | cierra la reserva |
| core caído | `error_origen` | genérico, sin dejar el pago a medias |

**Estados retirados** (ya no existen en el contrato): `requiere_autorizacion`, `pago_pendiente`,
`pago_rechazado`, `pago_no_autorizado`.

## Invariantes verificables

- **INV-029-6 (gate VIII)**: `confirmar_pago` **no** captura sin un `IntentPago` válido creado por
  `preparar_pago` en la misma terna; el `payment_id` es el gate de confirmación. (eval
  `test_principio_viii_pago` readaptado.)
- **INV-029-7 (sin URL al modelo)**: `confirmar_pago` **nunca** devuelve `url`/`dominio`; el modelo no recibe
  enlaces (ya no se generan).
- **INV-029-8 (contrato estable)**: `preparar_pago` conserva exactamente sus estados; `confirmar_pago` solo
  **reduce** su conjunto de estados (no añade ninguno nuevo).
- **INV-029-9 (idempotencia)**: dos `confirmar_pago` con el mismo `payment_id` producen **una** captura y el
  mismo folio.
