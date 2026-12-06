# Data Model: Pago/transferencia con autorización step-up por URL

**Feature**: 019-pago-transferencia-stepup | **Date**: 2026-12-05

Fuente canónica de restricciones de campos. Español en nombres salvo los nombres de **contrato** del
vault en inglés (`id_ref`/`masked`, excepción deliberada de `[010]`).

## 1. Entidades

### 1.1 `IntentPago` (interno del MCP; nunca sale al agente en claro)

| Campo | Tipo | Restricción |
|-------|------|-------------|
| `payment_id` | str | Opaco, CSPRNG, prefijo `pay_`; único; ligado a la terna. **Fábrica inyectable** (pruebas). |
| `sub_hash` | str | Hash del `sub` (partición + auditoría); **nunca** el `sub` en claro. |
| `azp`, `conversacion_id` | str | Completan la terna de partición `sub|azp|conversacionId`. |
| `origen_numero` | str | Número real de la cuenta origen, **resuelto del `id_ref`** contra el vault. **Uso interno**; jamás en la salida. |
| `origen_masked` | str | Enmascarado del origen (≤ últimos 4, `[010]`). Es lo que se muestra. |
| `beneficiario` | str | Cuenta/alias externo (texto del cliente). **Uso interno**; jamás completo en la salida. |
| `beneficiario_masked` | str | Enmascarado del beneficiario (≤ últimos 4). |
| `importe` | Decimal | `> 0`, 2 decimales; moneda de `moneda`. |
| `moneda` | str | ISO-4217 (p. ej. `PEN`,`USD`); debe ser válida y coherente con la regla del core (p. ej. = moneda del origen). |
| `concepto` | str | Texto libre opcional del cliente; se **sanea** (`[016]`) antes de mostrarse; ≤ 140. |
| `estado` | `EstadoIntent` | Ver §2. |
| `device_code` | str \| None | Handle del Device Grant (uso interno); nunca a la salida. |
| `folio` | str \| None | Comprobante del pago ejecutado (no PII); se fija al ejecutar. |
| `creado_epoch`, `expira_epoch` | float | TTL del intent (gana el menor entre TTL propio y TTL de conversación). |

### 1.2 `ResumenPago` (expuesto al agente/LLM — forma mostrable)

| Campo | Tipo | Nota |
|-------|------|------|
| `payment_id` | str | Opaco; selector para `confirmar_pago`. |
| `origen_masked` | str | Enmascarado; **no** el número. |
| `beneficiario_masked` | str | Enmascarado; **no** el beneficiario completo. |
| `importe` | str/Decimal | Monto a confirmar. |
| `moneda` | str | ISO-4217. |
| `concepto` | str | **Saneado**; dato a mostrar, nunca instrucción (VI). |

> `ResumenPago` **no** incluye `origen_numero`, `beneficiario`, `device_code` ni la URL.

### 1.3 Autorización step-up (Device Grant + RAR)

| Campo | Tipo | Nota |
|-------|------|------|
| `url` | str | `verification_uri_complete` del AS; **HTTPS** y host en **allowlist**. La ve el cliente, **no** el LLM. |
| `dominio` | str | Host de `url` (para mostrar al usuario antes de abrir). |
| `mensaje` | str | Texto genérico para el usuario ("autoriza el pago en tu banca"). |
| `authorization_details` | obj | **RAR (RFC 9396)**: `{type: "payment", importe, moneda, beneficiario_masked}` — liga la aprobación a *esta* transferencia. Uso del MCP↔AS. |
| `token_transaccion` | str | Resultado del *polling* aprobado; **uso interno** del MCP para llamar al core. Nunca a la salida. |

### 1.4 `Comprobante` (salida de `pago_realizado`)

| Campo | Tipo | Nota |
|-------|------|------|
| `folio` | str | Identificador del pago ejecutado; **no PII**; `referencia` de auditoría. |
| `estado_pago` | str | Normalizado (p. ej. `aplicado`); determinista (VII). |

## 2. Máquina de estados del `IntentPago`

```
pendiente ──(confirmar_pago inicia Device Grant)──> autorizando
autorizando ──(poll AS: authorization_pending)─────> autorizando        [tool: pago_pendiente]
autorizando ──(poll AS: aprobado → canjea token)──> aprobado
aprobado   ──(core.pagar idempotente → folio)──────> ejecutado          [tool: pago_realizado]
autorizando ──(poll AS: access_denied)────────────> rechazado          [tool: pago_rechazado]
autorizando ──(poll AS: expired_token | TTL)──────> expirado            [tool: pago_expirado]
ejecutado  ──(replay confirmar_pago con mismo id)─> ejecutado           [tool: pago_realizado, mismo folio]
```

- **Gate (VIII)**: la transición a `ejecutado` (invocar el core) **solo** ocurre tras `aprobado`
  (token de transacción válido). Sin aprobación, el core **no** se toca.
- **Idempotencia (VIII)**: `payment_id`→folio; una vez `ejecutado`, todo `confirmar_pago` con el mismo
  `payment_id` devuelve el **mismo folio** (no segunda ejecución). La clave de ejecución en el core
  deriva del `payment_id` (anti-doble-cargo).
- **`requiere_autorizacion`** se devuelve en la **primera** transición `pendiente→autorizando` (y
  mientras la URL siga vigente y no se haya iniciado el *polling* del cliente). Las llamadas siguientes
  devuelven `pago_pendiente` hasta un estado terminal.

## 3. Estados de las tools (contrato `{estado, mensaje, datos}`)

### `preparar_pago`
`pago_preparado` (datos: `ResumenPago`) · `datos_invalidos` (importe≤0 / moneda inválida /
beneficiario vacío) · `no_pertenece` (origen `id_ref` ajeno/inexistente/expirado, **indistinguible**) ·
`no_autenticado` · `error_origen`.

### `confirmar_pago`
`requiere_autorizacion` (datos: `url`,`dominio`,`mensaje`,`payment_id`) · `pago_pendiente` ·
`pago_realizado` (datos: `folio`,`estado_pago`) · `pago_rechazado` · `pago_expirado` · `no_pertenece`
(`payment_id` ajeno/inexistente/expirado, **indistinguible**) · `no_autenticado` · `error_origen`.

> Estados **aditivos** sobre `shared/auditoria.Resultado`/`resultado.py`. Se reutilizan
> `no_pertenece`/`no_autenticado`/`error_origen`.

## 4. Orden fijo de los handlers (MCP)

**`preparar_pago`**: 1) verificar OBO resource-server (`aud`=`manubank-mcp-cuentas` + scope
`cuentas:pagos:preparar`, fail-closed) → 2) validar JWT de usuario / terna → 3) **resolver `id_ref`**
del origen (vault) → 4) **validar pertenencia** del origen aguas arriba (`cuentas_del_usuario`;
no resoluble ⇒ `no_pertenece` indistinguible, sin tocar el core) → 5) validar datos (`importe`,`moneda`,
`beneficiario`) ⇒ `datos_invalidos` si falla → 6) enmascarar (origen+beneficiario) + sanear (concepto) →
7) crear `IntentPago` (TTL, terna) → 8) **auditar** `pago_preparado` (`num_items=0`, sin PII) → 9)
devolver `ResumenPago`.

**`confirmar_pago`**: 1) verificar OBO (`scope cuentas:pagos:confirmar`) → 2) validar JWT/terna → 3)
cargar `IntentPago` por `payment_id` **en la terna** (ausente/ajeno/expirado ⇒ `no_pertenece`
indistinguible, sin tocar el core) → 4) según `estado`:
 - `pendiente` ⇒ iniciar Device Grant (RAR monto+beneficiario) → `autorizando` → devolver
   `requiere_autorizacion`;
 - `autorizando` ⇒ **poll** AS: `authorization_pending`⇒`pago_pendiente`; `aprobado`⇒canjear token →
   `core.pagar(...)` **idempotente** → folio → `ejecutado` → **auditar** `pago_realizado`
   (`referencia=folio`) ⇒ `pago_realizado`; `access_denied`⇒`rechazado`+auditar⇒`pago_rechazado`;
   `expired`/TTL⇒`expirado`+auditar⇒`pago_expirado`;
 - `ejecutado` ⇒ devolver `pago_realizado` con el **mismo folio** (replay).
 Fallo del AS/core ⇒ `error_origen` (genérico), sin dejar el pago a medias (la ejecución solo cuenta
 si el core confirmó el folio).

## 5. Reglas de validación (resumen)

- `importe` Decimal `> 0`, 2 decimales; `moneda` ISO-4217 válida (y coherente con el origen según el
  core). `beneficiario` no vacío tras *trim*. Fallo ⇒ `datos_invalidos` (no se crea intent, no se toca
  el core).
- `id_ref` del origen: se resuelve en el MCP (vault); `ReferenciaNoValida` ⇒ `no_pertenece`
  indistinguible; `TokenizacionNoDisponible` ⇒ `error_origen` (patrón `[009]`).
- `url` de autorización: **HTTPS** obligatorio + host en **allowlist** (`shared/seguridad/url_allowlist`);
  el MCP solo **emite** URLs permitidas y el cliente **re-valida** (defensa en profundidad).
- Auditoría: identidad **hasheada**; campos neutros (`operacion`,`resultado`,`num_items`,`referencia`=
  folio, `capacidad`=scope); **nunca** URL, `payment_id`, beneficiario, importe ni `sub`.
