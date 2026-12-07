# Data Model — 020 Pago con autorización vinculada y reserva/captura

Fuente canónica de restricciones de campos. Amplía el data-model de `019` de forma **aditiva**.

## 1. Entidades

### 1.1 IntentPago (ampliado) — estado interno del MCP

Campos de `019` (sin cambios de exposición): `payment_id` (opaco, `pay_…`, CSPRNG), `terna`,
`origen_numero` (uso interno), `origen_masked`, `beneficiario` (uso interno), `beneficiario_masked`,
`importe` (Decimal), `moneda`, `concepto` (saneado), `creado_en`, `estado`, `device_code`,
`token_transaccion`, `folio`.

**Nuevos (aditivos):**

| Campo | Tipo | Restricción |
|-------|------|-------------|
| `reserva_ref` | `str \| None` | Referencia de la reserva en el core; se fija al **registrar** en `preparar_pago`. `None` antes de registrar. |
| `beneficiario_hash` | `str` | SHA-256 del beneficiario **normalizado** (research D2). Se usa para el binding; **no** es PII mostrable. |

- `beneficiario_hash` se deriva en el borde del MCP del beneficiario completo (uso interno), nunca se
  expone al agente ni se audita.
- `reserva_ref` es un identificador de negocio no sensible (puede auditarse como `referencia`).

### 1.2 Reserva de pago (core / `ms_cuentas`)

Registro durable de la instrucción, **fuente de verdad**. Identificado de forma **idempotente** por
`payment_id`. **No retiene fondos** (research D3).

| Campo | Tipo | Nota |
|-------|------|------|
| `payment_id` | `str` | Clave idempotente (= gate del MCP). |
| `origen` | `str` | Número de cuenta origen (interno del core). |
| `beneficiario` | `str` | Cuenta beneficiaria (interno del core). |
| `importe` | `Decimal` | > 0. |
| `moneda` | `str` | Coherente con la cuenta origen. |
| `concepto` | `str` | Saneado. |
| `estado` | enum | `registrada` → `capturada` \| `cerrada`. |
| `folio` | `str \| None` | Se fija al **capturar**. |

**Estados**: `registrada` (creada en `preparar`, fondos validados) → `capturada` (ejecutada, `folio`
fijado) **o** `cerrada` (cancelada/expirada; terminal, no capturable).

### 1.3 Autorización vinculada (token del AS) — material de verificación

Derivada del `authorization_details` (RAR) del `token_transaccion` aprobado. **No** es instrucción.

| Campo | Fuente | Uso |
|-------|--------|-----|
| `paymentId` | claim `authorization_details[].paymentId` | igualar a `IntentPago.payment_id` |
| `instructedAmount.amount`/`currency` | claim | igualar a `importe`/`moneda` del intento |
| `creditorAccountHash` | claim | igualar a `IntentPago.beneficiario_hash` |

## 2. Resultados de tool (aditivos sobre `019`)

| Estado | Cuándo | Toca el core |
|--------|--------|--------------|
| `pago_preparado` | reserva registrada ok (`019`, ahora implica registro en core) | sí (registrar) |
| `datos_invalidos` | importe/moneda/beneficiario inválidos (`019`) | no |
| `fondos_insuficientes` | la cuenta origen no cubre el importe **en la preparación** | sí (registrar falla) |
| `requiere_autorizacion` | se inicia el step-up (`019`) | no |
| `pago_pendiente` | *polling*, aún sin aprobar (`019`) | no |
| `pago_no_autorizado` | **binding no coincide** a la vuelta (SEC-015) | no (se cierra la reserva) |
| `pago_rechazado` | el usuario rechazó en el AS (`019`) | no (se cierra la reserva) |
| `pago_expirado` | autorización/intent expiró (`019`) | no (se cierra la reserva) |
| `pago_realizado` | binding verificado + captura ok (`019`) | sí (capturar) |
| `error_origen` | caída del core/AS (`019`) | — |

> `pago_no_autorizado` es **distinto** de `pago_rechazado`: el primero señala que el AS aprobó algo que
> no cuadra con el intento (posible ataque); el segundo, un "no" explícito del cliente.

## 3. Invariantes verificables (INV, para contratos/tests)

- **INV-020-1 (binding verificado)**: antes de capturar, el `authorization_details` del token debe
  cumplir `paymentId == IntentPago.payment_id` **y** `amount == importe` **y** `currency == moneda` **y**
  `creditorAccountHash == IntentPago.beneficiario_hash`. Si falla ⇒ `pago_no_autorizado`, **sin** tocar
  el core, y se cierra la reserva.
- **INV-020-2 (fail-closed)**: token sin `authorization_details` legible, firma inválida o expirado ⇒ no
  se ejecuta (tratado como no autorizado/`error_origen` según la causa).
- **INV-020-3 (fuente de verdad)**: la captura usa **solo** `payment_id`; el core ejecuta con la
  instrucción que guardó. El MCP **no** reenvía importe/beneficiario en la captura. Ningún dato del
  `authorization_details` del AS se usa como instrucción de ejecución.
- **INV-020-4 (registro previo)**: `preparar_pago` **no** responde `pago_preparado` ni inicia step-up si
  el core no registró la reserva (incluye validación de fondos). Fondos insuficientes ⇒
  `fondos_insuficientes`, sin iniciar autorización.
- **INV-020-5 (idempotencia extremo a extremo)**: `registrar` dos veces el mismo `payment_id` ⇒ misma
  `reserva_ref`; `capturar` dos veces ⇒ mismo `folio`, un solo cargo (hereda INV-MP4 de `019`).
- **INV-020-6 (cierre de reserva)**: ante `pago_no_autorizado`/`pago_rechazado`/`pago_expirado` o TTL
  vencido, la reserva pasa a `cerrada` y no es capturable después.
- **INV-020-7 (sin PII en auditoría)**: la auditoría registra a lo sumo `referencia` (reserva_ref/folio) y
  `capacidad` (scope); nunca número, importe, beneficiario, `beneficiario_hash`, token ni URL.
- **INV-020-8 (Principio X)**: no se abre puerto de host; el binding se verifica **offline**; no hay
  llamada nueva al AS ni callback entrante.
