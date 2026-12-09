# Contrato — `confirmar_pago` pollable tras 030

El schema de las dos tools de pago **no cambia** (sigue `preparar_pago` + `confirmar_pago(payment_id)`,
`jwt_usuario`/`ctx` fuera del schema, Principio IV). Lo que cambia es el **conjunto de estados** de
`confirmar_pago`, que vuelve a ser *pollable* (reintroduce los estados retirados en `029`). El binding y la
identidad **ya no** se verifican en el MCP (los hace el core a la vuelta).

## `confirmar_pago(payment_id)` — máquina de estados (MCP)

| Situación (intent + estado de reserva en el core) | Estado devuelto | datos |
|---|---|---|
| JWT inválido | `no_autenticado` | — |
| `payment_id` ausente/ajeno en la terna | `no_pertenece` | — (indistinguible) |
| intent `pendiente` (1.ª llamada) | `requiere_autorizacion` | `url` (enlace del borde), `dominio`, `mensaje`, `payment_id` |
| intent `autorizando` + reserva `registrada` | `pago_pendiente` | `payment_id` |
| reserva `capturada` | `pago_realizado` | `folio` |
| reserva `cerrada` | `pago_rechazado` | `payment_id` |
| reserva `expirada` o intent vencido | `pago_expirado` | `payment_id` |
| core no disponible | `error_origen` | — |

- La `url` es `{MANUBANK_PAGO_BORDE_URL}/pagar/{payment_id}` (determinista; el MCP no necesita al core para
  construirla). El MCP **no** inicia la autorización (la inicia el borde cuando el usuario abre el enlace).
- El **cliente del agente** intercepta `requiere_autorizacion`: valida **HTTPS + allowlist**, imprime el
  enlace (el modelo **no** lo recibe), y hace *polling* de `confirmar_pago` hasta un estado terminal
  (`pago_realizado`/`pago_rechazado`/`pago_expirado`/`no_pertenece`/`no_autenticado`/`error_origen`).

## Invariantes

- **INV-030-13 (gate VIII)**: `confirmar_pago` **nunca** devuelve `pago_realizado` sin que la reserva esté
  `capturada` en el core (que solo ocurre tras la vuelta verificada, INV-030-10).
- **INV-030-14 (URL fuera del modelo)**: la `url` solo aparece en `requiere_autorizacion` y la consume el
  cliente; el resultado terminal que ve el LLM no la contiene (INV-030-5).
- **INV-030-15 (idempotencia)**: repetir `confirmar_pago` tras `capturada` devuelve el **mismo folio** sin
  efecto; es seguro sondear.
- **INV-030-16 (contrato aditivo)**: respecto de `029`, `confirmar_pago` **solo añade** estados
  (`requiere_autorizacion`, `pago_pendiente`, `pago_rechazado`); no cambia su firma ni la de `preparar_pago`.
