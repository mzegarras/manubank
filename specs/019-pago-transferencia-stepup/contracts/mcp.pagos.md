# Contrato MCP — Capacidad de pago (`mcp_cuentas`)

**Feature**: 019 | Invariantes `INV-MP*` verificables por pruebas de contrato
(`tests/contract/test_mcp_pagos.py`).

Ámbito: los handlers `preparar_pago` y `confirmar_pago` del MCP de Cuentas (formato **interno** del
MCP; la tool del agente lo envuelve en `{estado,mensaje,datos}`).

## Orden y gate (Principio VIII)

- **INV-MP1** — `preparar_pago` sigue el orden fijo: OBO resource-server → JWT/terna → resolver `id_ref`
  (vault) → pertenencia del origen aguas arriba → validar datos → enmascarar+sanear → crear intent →
  auditar → devolver. (Ver data-model §4.)
- **INV-MP2** — `confirmar_pago` sigue el orden fijo: OBO → JWT/terna → cargar intent por `payment_id` en
  la terna → máquina de estados (iniciar device-grant / poll / canjear+pagar / replay) → auditar
  terminal → devolver.
- **INV-MP3** — **El core (`pagar`) se invoca ÚNICAMENTE** tras una autorización **aprobada** (token de
  transacción válido). No existe ruta de código que ejecute el pago sin pasar por `aprobado`. *(gate del
  Principio VIII, verificable en código).*
- **INV-MP4** — **Idempotencia**: `payment_id`→folio. Repetir `confirmar_pago` con un `payment_id` ya
  `ejecutado` devuelve el **mismo folio** y **no** produce una segunda ejecución en el core (clave de
  ejecución derivada del `payment_id`).

## Pertenencia y anti-enumeración

- **INV-MP5** — La pertenencia del **origen** se valida **aguas arriba** con el `sub` del JWT (patrón
  `[009]`). Un `id_ref` ajeno, inexistente, de otro tipo o expirado ⇒ `no_pertenece` **indistinguible**,
  **sin** tocar el core.
- **INV-MP6** — Un `payment_id` ausente, ajeno (otra terna), inexistente o expirado en `confirmar_pago`
  ⇒ `no_pertenece` **indistinguible** (no revela cuál de los casos), sin tocar el core.

## No exposición de datos sensibles (Principio X / SEC-004)

- **INV-MP7** — El **número real de la cuenta origen** y el **beneficiario completo** **nunca** aparecen
  en la salida del MCP; solo sus formas **enmascaradas** (`[010]`).
- **INV-MP8** — El **concepto** se devuelve **saneado** (`shared/saneo`, `[016]`) y delimitado como dato;
  nunca se interpreta como instrucción (Principio VI).
- **INV-MP9** — La **URL** de autorización emitida es **HTTPS** y de un host en la **allowlist**; el MCP
  no emite URLs de otro esquema/host.

## Autorización step-up (Device Grant)

- **INV-MP10** — `confirmar_pago` inicia el Device Authorization Grant con `authorization_details` (RAR)
  que liga **monto+beneficiario**; el MCP obtiene la aprobación por **polling saliente** al AS (sin
  callback entrante). Mientras el AS responde `authorization_pending` ⇒ `pago_pendiente`.
- **INV-MP11** — `access_denied` del AS ⇒ `pago_rechazado`; `expired_token`/TTL del intent ⇒
  `pago_expirado`. Ninguno ejecuta el pago.

## Verificación OBO (Principio X, `[018]`)

- **INV-MP12** — Ambos handlers verifican como **resource server** (`aud`=`manubank-mcp-cuentas` + scope
  `cuentas:pagos:preparar` / `cuentas:pagos:confirmar`) **antes** de la lógica, **fail-closed** (gated por
  `MANUBANK_APP_TOKEN_AUDIENCE`; sin ella, modo prueba sin OBO). La identidad del usuario va fuera de
  banda (no en argumento visible del LLM).

## Auditoría (Principio XI)

- **INV-MP13** — Cada resultado audita con identidad **hasheada** y campos neutros: `operacion`,
  `resultado` ∈ {`pago_preparado`,`pago_realizado`,`pago_rechazado`,`pago_expirado`,`no_pertenece`,
  `no_autenticado`,`error_origen`,`datos_invalidos`}, `num_items`, `referencia`=folio (solo al ejecutar),
  `capacidad`=scope. **Nunca** registra URL, `payment_id`, beneficiario, importe ni `sub` en claro.

## Resiliencia

- **INV-MP14** — Fallo del vault al resolver `id_ref` ⇒ `error_origen` (nunca número en claro). Fallo del
  AS o del core ⇒ `error_origen` genérico, sin dejar el pago ejecutado a medias (solo cuenta si el core
  devolvió folio). El `isError` de protocolo se señala para que el gateway marque el span (patrón
  `[011]`).
