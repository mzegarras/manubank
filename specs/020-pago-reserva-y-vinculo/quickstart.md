# Quickstart — 020 Pago con autorización vinculada y reserva/captura

Guía de validación end-to-end. Todo corre **sin red** y sin `ANTHROPIC_API_KEY` con dobles en memoria
(`CoreCuentasFake`, `AutorizacionStepUpFake`), reloj y fábricas inyectables.

## Prerrequisitos

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

Datos semilla (de `_datos_demo()`): usuario `cli-001`, cuenta ahorros `0011-2233-4455-1234`
(1530.75 PEN). Beneficiario de prueba: `0099-8877-6655-4321` (ficticio).

## Correr las pruebas de la feature

```bash
# Suite completa (debe quedar verde)
.venv/bin/python -m pytest -q

# Solo pago/binding/reserva
.venv/bin/python -m pytest \
  tests/integration/test_pago_stepup.py \
  tests/integration/test_sec015_binding.py \
  tests/integration/test_sec016_reserva.py \
  tests/contract/test_mcp_pagos.py -v
```

## Escenarios de validación

| ID | Escenario | Pasos | Resultado esperado |
|----|-----------|-------|--------------------|
| **E1** | Feliz con reserva + binding | preparar (fondos ok) → registra reserva → iniciar step-up → aprobar en AS (token con binding correcto) → confirmar | `pago_preparado` → `requiere_autorizacion` → `pago_realizado` (+ folio); **1** ejecución real en el core; saldo refleja el cargo una vez |
| **E2** | Binding no coincide (SEC-015) | preparar pago A y pago B → aprobar A → confirmar **B** con el token de **A** | `pago_no_autorizado`; el core **no** se toca para B; reserva de B **cerrada** |
| **E3** | Fondos insuficientes (SEC-016) | preparar un pago cuyo importe supera `saldo_disponible` | `fondos_insuficientes` **en la preparación**; **no** se inicia step-up; no hay reserva capturable |
| **E4** | Rechazo en el AS cierra la reserva | preparar (ok) → iniciar → `rechazar(device_code)` → confirmar | `pago_rechazado`; reserva **cerrada**; no capturable después |
| **E5** | Expiración cierra la reserva | preparar (ok) → iniciar → avanzar el reloj > TTL → confirmar | `pago_expirado`; reserva **cerrada** |
| **E6** | Replay idempotente | E1 y luego confirmar **otra vez** con el mismo `payment_id` | mismo **folio**, `_pagos_ejecutados == 1` (sin segundo cargo) |
| **E7** | Retirada concurrente (sin hold) | preparar (ok, reserva) → aprobar → bajar el saldo del fake por debajo del importe → confirmar | la captura **falla por fondos** **sin** cargo; reserva cerrada; se audita (ver research D3) |

## Verificaciones transversales (deben seguir ciertas)

- **Principio X**: `mcp_cuentas` no abre puerto de host nuevo; la verificación del binding es **offline**
  (sin llamada nueva al AS); el step-up sigue por *polling* saliente.
- **Principio IV / SEC-004**: en ninguna respuesta al agente aparece el número de origen, el beneficiario
  en claro, el `beneficiario_hash`, el token ni la URL.
- **Auditoría sin PII (XI)**: los registros llevan a lo sumo `referencia` (reserva_ref/folio) y
  `capacidad`; nunca importe, beneficiario, hash, token o URL.
- **No se tocó** `gateway/agentgateway/config.yaml` ni la topología de red.

## Referencias

- Invariantes: [data-model.md](./data-model.md) (INV-020-*).
- Contratos: [contracts/core_reserva_captura.md](./contracts/core_reserva_captura.md),
  [contracts/verificacion_binding.md](./contracts/verificacion_binding.md).
- Decisiones: [research.md](./research.md).
