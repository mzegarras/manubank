# Research — 029 Retiro del step-up de pago (Device Flow + node-oidc-provider)

> No es un research de tecnología nueva, sino de **decisiones de desmantelamiento**: qué se elimina, qué se
> conserva, y cómo queda el pago sin el step-up. Las incógnitas se resolvieron leyendo el código actual
> (`confirmar_pago.py`, `preparar_pago.py`, `server.py`, `config.py`, `models_pago.py`, `almacen_intents.py`,
> `docker-compose.yml`, `keycloak/realms`) y los usos cruzados de los helpers.

## D1 — Máquina de estados de `confirmar_pago` tras el retiro

**Decisión**: `confirmar_pago` deja de orquestar autorización y pasa a **capturar directo** por `payment_id`:

1. validar JWT (terna) → `no_autenticado` si falla.
2. cargar el `IntentPago` en la terna; ausente/ajeno ⇒ `no_pertenece` (indistinguible, anti-enumeración).
3. `ejecutado` ⇒ replay idempotente: `pago_realizado` con el **mismo folio** (INV-MP4).
4. `expirado` o vencido por TTL ⇒ cerrar la reserva + `pago_expirado`.
5. en otro caso (`pendiente`) ⇒ `core.capturar(payment_id)` →
   - ok ⇒ `pago_realizado` (folio, auditado con `referencia=folio`).
   - fondos insuficientes ⇒ cerrar reserva + `fondos_insuficientes`.
   - core caído ⇒ `error_origen` (genérico, sin dejar el pago a medias).

**Rationale**: el único motivo por el que `confirmar_pago` era *pollable* (estados `autorizando`/`pendiente`) y
devolvía `requiere_autorizacion` con URL era el Device Grant. Sin él, la confirmación es de **un solo paso**:
el `payment_id` emitido por `preparar_pago` es el gate (Principio VIII), y el core ejecuta la instrucción ya
reservada. Se eliminan los estados `requiere_autorizacion`, `pago_pendiente`, `pago_rechazado` y
`pago_no_autorizado`. Se **conserva** `pago_expirado` porque el `IntentPago`/reserva siguen teniendo TTL
propio (no es un concepto del step-up).

**Alternativas descartadas**: mantener `confirmar_pago` *pollable* con auto-aprobación interna (sería el "gate
en código sin AS" que el usuario descartó en Q1); dejar un estado `requiere_autorizacion` inerte (dejaría
referencia y lógica muerta, contra FR-003).

## D2 — Qué se elimina vs qué se conserva

**Decisión (eliminar)** — existen **solo** por el step-up, sin otro uso en el árbol:
- `src/mcp_cuentas/clients/autorizacion_stepup.py` (Protocolo + `AutorizacionStepUpHttp` + `AutorizacionStepUpFake`).
- `src/mcp_cuentas/binding.py` (`binding_coincide`): su único consumidor es `confirmar_pago._ejecutar`.
- `identidad_autorizador_coincide` en `confirmar_pago.py` (match `025`): sin token de step-up no aplica.
- `src/shared/seguridad/url_allowlist.py` (`validar_url_autorizacion`): sus únicos usos son `confirmar_pago`
  (emisión de URL) y la interacción del agente; ambos se retiran ⇒ se elimina (y su unit test).
- `derivar_hash_beneficiario` en `src/shared/identificadores.py`: su único uso productivo es
  `preparar_pago` (hash para el RAR/binding); al quitar el binding queda sin uso ⇒ se elimina (y su unit test).
- Campos `device_code`, `token_transaccion`, `beneficiario_hash` del `IntentPago`.
- Estados `autorizando`, `aprobado`, `rechazado`, `no_autorizado` de `EstadoIntent`.

**Decisión (conservar)** — independientes del step-up:
- Patrón `preparar_pago`/`confirmar_pago` y el `payment_id` como gate + idempotencia.
- Reserva/captura/cancelación en el core (`021`/`023`): validan fondos y dan idempotencia y débito durable.
- Pertenencia del origen por `id_ref` (vault `009`) y por `sub`.
- Enmascarado del beneficiario (`models_pago`) y saneo del concepto (`016`).
- `pago_expirado`, `fondos_insuficientes`, `datos_invalidos`, `no_pertenece`, `pago_preparado`,
  `pago_realizado`, `reserva_registrada`.

**Rationale**: el criterio es "borrar lo exclusivo del step-up, no tocar lo transversal". Se verificó con
grep que `binding`/`url_allowlist`/`derivar_hash_beneficiario` no tienen otros consumidores productivos (solo
sus propios tests).

## D3 — `core.capturar` sin token de step-up

**Decisión**: `CoreCuentasClient.capturar(...)` deja de recibir `token_transaccion`. El core **ya** ejecuta la
instrucción **guardada en la reserva** por `payment_id` (`020`/`021`), no la reenviada; el token solo era
**material de verificación** del binding en el MCP, nunca la instrucción. Al quitar el binding, el parámetro
queda sin sentido y se elimina de la firma (fake + http) para no dejar referencia colgante.

**Rationale**: evita arrastrar un argumento muerto y mantiene el core como fuente de verdad de la instrucción
(no se reenvía importe/beneficiario en la captura). No cambia el contrato HTTP del core de forma incompatible:
el cuerpo de captura deja de llevar un token opcional que el core ya no necesitaba.

**Alternativas descartadas**: pasar `token=""` siempre (dejaría el parámetro y la referencia al step-up en la
firma).

## D4 — Purga de compose / realm / config / env

**Decisión**:
- `docker-compose.yml`: eliminar el servicio **`pago-stepup-as`** completo (build, env `MANUBANK_STEPUP_*`,
  `ports: 9005`, alias de red `auth.manubank.test`); en `mcp-cuentas` quitar `depends_on: pago-stepup-as` y el
  bloque de env `MANUBANK_PAGO_AS_URL`/`MANUBANK_PAGO_AS_VERIFY_TLS` (y el comentario del alias). `mcp-cuentas`
  sigue sin `ports`. `MANUBANK_PAGO_DOMINIOS_PERMITIDOS` se elimina si la allowlist se retira (D2).
- `keycloak/realms/manubank-realm.json`: eliminar el cliente **`stepup-as`** (y su secret/redirect). El resto
  del realm (identidad, OBO, audiencias por MCP) **no** se toca.
- `src/shared/config.py`: eliminar `pago_as_url`, `pago_as_verify_tls` (y `dominios_pago`/allowlist si se
  retira). `.env.example`: eliminar los bloques `MANUBANK_PAGO_AS_*` y `MANUBANK_STEPUP_OIDC_*`.

**Rationale**: FR-002/FR-003 exigen cero referencia. El AS era de **borde** (no target del gateway, Principio
X intacto) y su eliminación no altera el aislamiento de redes del resto.

**Riesgo**: dejar un `depends_on`, env o alias colgante haría fallar `docker compose config`. Mitigación: la
tarea de verificación corre `docker compose config` + grep.

## D5 — Pruebas y evals

**Decisión**:
- **Eliminar**: `test_pago_stepup.py`, `test_sec015_binding.py`, `test_025_identidad_autorizador.py`,
  `test_cliente_autorizacion.py`, `test_binding_pago.py`, `test_url_allowlist.py`.
- **Readaptar**: `test_mcp_pagos.py` y `test_agent_tool_pagos.py` (preparar→confirmar captura directo, sin
  URL ni polling); `test_sec016_reserva.py` (reserva/captura siguen, sin gate de "autorizado");
  `test_gateway_config.py` (quitar la aserción de `pago-stepup-as`); `test_keycloak_realm.py` (quitar
  aserciones del cliente `stepup-as`); `test_principio_viii_pago.py` (el gate ahora es el `payment_id` del
  two-step, no la aprobación del AS).
- **Conservar**: `test_sec004_pago_en_claro.py` (enmascarado/saneo).

**Rationale**: la suite debe quedar **verde sin red** (FR-007) y sin aserciones sobre `device_code`/token.

## D6 — Principio VIII preservado + registro de la regresión

**Decisión**: tras el retiro, el Principio VIII se sostiene con el patrón de dos pasos:
`preparar_pago` (muestra el detalle enmascarado + emite `payment_id`) → `confirmar_pago` (ejecuta solo con un
`payment_id` válido de la terna) + idempotencia `payment_id→folio` + auditoría (`referencia=folio`,
`capacidad=cuentas:pagos:confirmar`). El eval `test_principio_viii_pago` verifica ese gate.

Lo que se **pierde** (autorización fuerte out-of-band, binding "qué se paga", match de identidad "quién paga")
era endurecimiento por encima de VIII y se **registra** como regresión en `WARNING.MD`: nueva `SEC-NNN`
(severidad **Alta**: el pago ya no exige segundo factor ni verifica binding/identidad del autorizador) con
remediación "re-introducir un step-up sin device-grant/node-oidc-provider en una feature futura"; y se
actualizan **SEC-015/016** (reabiertas/regresadas), **SEC-018** (desaparece con el AS) y la parte Device-Grant
de **SEC-013** (ya no aplica el AS retirado). Los specs `024`/`025` quedan *Retirado*.

**Rationale**: el objetivo rector del proyecto es **registrar** las brechas, no ocultarlas. La feature es
honesta sobre su costo de seguridad.
