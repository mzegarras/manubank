# Contrato — Core: registro / captura / cancelación de pago

Amplía `CoreCuentasClient` (Protocol) y sus dos implementaciones (`CoreCuentasHttp`, `CoreCuentasFake`)
de forma **aditiva**. Reemplaza el single-shot `pagar()` de `019` por un flujo de dos fases; `pagar()`
puede quedar como atajo interno de `capturar()` o retirarse (decisión del implementador, sin cambiar la
tool). Idempotencia por `payment_id` en las tres operaciones.

## Operaciones

### `registrar(...) -> str` (referencia de reserva)

```
registrar(*, jwt_usuario, payment_id, origen, beneficiario, importe, moneda, concepto) -> reserva_ref
```

**Invariantes del contrato (INV-M*):**
- **INV-M-R1**: valida que `origen` **pertenece** al `sub` del JWT (aguas arriba, patrón `[005]`); si no,
  error de pertenencia (el handler lo mapea a `no_pertenece`, indistinguible).
- **INV-M-R2**: valida **fondos** (`saldo_disponible >= importe`) y **moneda** coherente; si no cubre ⇒
  señal de fondos insuficientes (handler ⇒ `fondos_insuficientes`). **No** retiene fondos.
- **INV-M-R3**: guarda la instrucción (origen, beneficiario, importe, moneda, concepto) como fuente de
  verdad y devuelve `reserva_ref`. Estado `registrada`.
- **INV-M-R4 (idempotente)**: registrar de nuevo el mismo `payment_id` devuelve la **misma**
  `reserva_ref` sin duplicar el registro.
- **INV-M-R5**: nunca mueve dinero.

### `capturar(...) -> str` (folio)

```
capturar(*, jwt_usuario, payment_id, token_transaccion) -> folio
```

**Invariantes:**
- **INV-M-C1**: ejecuta con la **instrucción guardada** en la reserva de `payment_id` (NO recibe
  importe/beneficiario del llamador — INV-020-3). Requiere `token_transaccion` no vacío.
- **INV-M-C2**: la reserva debe estar `registrada`; si está `cerrada` ⇒ error terminal (no captura); si
  ya está `capturada` ⇒ devuelve el **mismo folio** (idempotente, hereda INV-MP4 de `019`).
- **INV-M-C3**: si los fondos ya no alcanzan (retirada concurrente, research D3) ⇒ falla por fondos
  **sin** cargo; el handler lo maneja (p. ej. `error_origen`/`fondos_insuficientes` según el diseño) y la
  reserva se cierra.
- **INV-M-C4**: fija `folio`, estado `capturada`, cuenta **una** ejecución real (para afirmar en tests).

### `cancelar(...) -> None`

```
cancelar(*, jwt_usuario, payment_id) -> None
```

**Invariantes:**
- **INV-M-X1**: cierra el registro (`cerrada`), terminal y no capturable. Idempotente (cancelar dos veces
  no falla). Sin fondos que devolver (no hay hold).
- **INV-M-X2**: cancelar algo ya `capturada` es no-op seguro (no revierte el folio; la reversión de un
  pago aplicado está fuera de alcance de esta feature).

## Mapa a resultados de tool

| Situación en el core | Resultado de tool |
|----------------------|-------------------|
| registrar ok | `pago_preparado` |
| pertenencia falla | `no_pertenece` |
| fondos insuficientes al registrar | `fondos_insuficientes` |
| capturar ok | `pago_realizado` (+ folio) |
| capturar sobre reserva cerrada | estado terminal previo (no re-ejecuta) |
| caída del core | `error_origen` (sin número en claro) |

## Fake (demo/pruebas)

`CoreCuentasFake` implementa las tres en memoria: `dict[payment_id → Reserva]`, validación de fondos
contra `saldo_disponible` de `_datos_demo()`, contador `_pagos_ejecutados` para afirmar "una sola
ejecución", e idempotencia. Debe permitir simular **retirada concurrente** (bajar el saldo entre
`registrar` y `capturar`) para el escenario E7.
