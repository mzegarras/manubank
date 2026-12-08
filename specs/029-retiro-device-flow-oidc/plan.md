# Implementation Plan: Retiro del step-up de pago (Device Flow + node-oidc-provider), sin referencia

**Branch**: `029-retiro-device-flow-oidc` | **Date**: 2026-12-08 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/029-retiro-device-flow-oidc/spec.md`

## Summary

Retirar **por completo** el camino de autorización fuerte del pago basado en **Device Authorization Grant**
(RFC 8628) + **node-oidc-provider** (`pago-stepup-as`), sin dejar **ninguna referencia** en código,
configuración ni documentación activa (specs históricos `019`/`024`/`025` se conservan marcados *Retirado*).

El pago **sigue funcionando** con el patrón de dos pasos que ya existe (Principio VIII): `preparar_pago`
muestra el detalle enmascarado y emite el `payment_id` (gate + clave de idempotencia); `confirmar_pago`
**captura directo** por `payment_id` validando pertenencia y fondos en el core, idempotente (replay ⇒ mismo
folio). Lo que desaparece es la capa de **autorización out-of-band**: el AS node, el cliente de device-grant
(`AutorizacionStepUpHttp`/`Fake`), la interacción de enlace del agente, la verificación de **binding**
(`020`/SEC-015) y de **identidad del autorizador** (`025`), y los estados de pago que solo existían por el
step-up.

**Consecuencia deliberada y aceptada**: es una **regresión de seguridad**. El pago pierde la garantía fuerte
"qué se autoriza / quién lo autoriza". Coherente con el objetivo rector del proyecto, se **registra** en
`WARNING.MD` como `SEC-NNN` y se actualizan las fichas que el step-up cerraba o abría (SEC-013/015/016/018), en
vez de disimularla con un mecanismo a medias. **No** es una violación de la constitución: el Principio VIII
exige confirmación + idempotencia + auditoría (se conservan), no autenticación fuerte out-of-band (era un
endurecimiento por encima de la línea base).

## Technical Context

**Language/Version**: Python 3.11+ (MCP de cuentas, core, agente). Se **elimina** el único componente Node del
proyecto (`pago-stepup-as`, node-oidc-provider).

**Primary Dependencies**: ninguna nueva. Se **retiran** usos internos: `binding.py`, `AutorizacionStepUp*`,
`url_allowlist` (si queda sin uso), `derivar_hash_beneficiario` (si queda sin uso). No se tocan librerías del
`pyproject.toml` (ninguna era exclusiva del step-up en Python).

**Storage**: sin cambios de almacenamiento. El `IntentPago` (en memoria del MCP) pierde los campos
`device_code`, `token_transaccion` y `beneficiario_hash`. El core (SQLite durable, `021`/`023`) conserva la
reserva/captura; `confirmar_pago` captura por `payment_id` como hoy.

**Testing**: pytest **offline** con dobles (core fake, almacén de intents). Se **eliminan** las pruebas del
device flow / step-up / binding / allowlist y se **readaptan** las de pago para el camino sin step-up. La
suite queda verde sin red.

**Target Platform**: contenedores. Tras el cambio, `docker-compose.yml` **no** define `pago-stepup-as` ni lo
referencia; `mcp-cuentas` sigue **sin puerto de host**.

**Project Type**: microservicios (agente + MCPs + core + vault + keycloak + gateway). Feature de
**retiro/cleanup** transversal, mayormente **verificable offline**.

**Scale/Scope**: afecta `mcp-cuentas` (handlers de pago, cliente de autorización, modelos, almacén, config),
`src/agent/` (interacción de step-up y wrapper de `confirmar_pago`), `src/core_cuentas` (firma de `capturar`),
`keycloak/realms`, `docker-compose.yml`, `.env.example`, `README.md`, `CLAUDE.md`, `WARNING.MD`, y `tests/`.

## Constitution Check

*GATE: pasa antes de Phase 0. Re-chequeo tras Phase 1.*

- **I. System prompt mínimo** — ✅ no cambia; sigue sin nombrar tools/estados.
- **II. Tools autodescriptivas** — ✅ las dos tools de pago conservan su descripción/schema; se retiran de la
  descripción de `confirmar_pago` los estados/flujo del step-up (son del contrato, fuente de verdad en el MCP).
- **III. Resultados autodescriptivos** — ✅ `{estado, mensaje, datos}` intacto; el conjunto de estados se
  **reduce** de forma coherente (se eliminan `requiere_autorizacion`, `pago_pendiente`, `pago_rechazado`,
  `pago_no_autorizado`; se conservan `pago_preparado`, `pago_realizado`, `pago_expirado`,
  `fondos_insuficientes`, `datos_invalidos`, `no_pertenece`, `no_autenticado`, `error_origen`).
- **IV. Identidad desde la sesión** — ✅ el `payment_id` sigue sin ser identidad; la pertenencia se valida por
  `sub`. Se retira la verificación de identidad del autorizador (`025`) **junto con** el step-up (no aplica sin
  segundo factor).
- **V. Controles fuera del modelo** — ✅ el gate de confirmación (two-step + `payment_id`), la pertenencia y los
  fondos siguen **en código** (core). El modelo no decide nada.
- **VI/VII. Datos no confiables / normalización** — ✅ el beneficiario sigue **enmascarado** y el concepto
  **saneado** en el borde del MCP (`016`); no se toca.
- **VIII. Operaciones con efecto** — ✅ **se preserva la línea base**: `preparar_pago` muestra el detalle y
  obtiene confirmación (el cliente invoca `confirmar_pago`); idempotencia por `payment_id→folio`; auditoría de
  quién confirmó y qué se ejecutó (folio). Lo retirado (autorización fuerte out-of-band, binding, match de
  identidad) era **endurecimiento por encima** de VIII, no un requisito de VIII.
- **IX. Evals** — ✅ se actualizan: se retiran los casos del step-up; se conservan/readaptan los de pago
  (preparar→confirmar, datos ausentes, origen ajeno, fondos, enmascarado/saneo, falla de origen).
- **X. Frontera de confianza** — ✅ el MCP sigue **sin puerto**; `pago-stepup-as` era de **borde** (no target
  del gateway) y se **elimina**; no se toca el aislamiento borde/interna/vault/core ni el OBO.
- **XI. Auditoría sin PII** — ✅ se conserva; se retira `pago_no_autorizado` del enum de resultados (ya no se
  produce) de forma aditiva-inversa, sin introducir PII.

**Resultado: PASA.** Ningún principio se viola. La feature **retira endurecimientos de seguridad** (SEC-015/
016/018/025) → se documenta la regresión en `WARNING.MD` (ver *Complexity Tracking*). No requiere excepción a
la constitución.

## Project Structure

### Documentation (this feature)

```text
specs/029-retiro-device-flow-oidc/
├── plan.md · research.md · data-model.md · quickstart.md
├── contracts/
│   ├── pago-sin-stepup.md      # contrato de preparar/confirmar tras el retiro (estados; INV-029-*)
│   └── inventario-retiro.md    # inventario verificable de "cero referencia" (INV-029-*)
└── checklists/requirements.md
```

### Source Code (repository root)

```text
# [ELIMINAR] componente Node y su scaffold/config
pago-stepup-as/                       # (no está en el árbol; su referencia desaparece del compose)
docker-compose.yml                    # [MODIFICAR] quitar servicio pago-stepup-as, depends_on y env PAGO_AS/STEPUP_OIDC

# [ELIMINAR] device grant en el MCP de cuentas
src/mcp_cuentas/clients/autorizacion_stepup.py   # [ELIMINAR] Protocolo + Http + Fake del Device Grant
src/mcp_cuentas/binding.py                        # [ELIMINAR] verificación de binding (solo step-up)

# [MODIFICAR] MCP de cuentas
src/mcp_cuentas/server.py             # quitar wiring del AS (AutorizacionStepUpHttp/Fake) y su inyección
src/mcp_cuentas/handlers/confirmar_pago.py  # capturar directo por payment_id; quitar iniciar/sondear/binding/identidad/URL
src/mcp_cuentas/handlers/preparar_pago.py   # quitar beneficiario_hash (RAR); registrar reserva como hoy
src/mcp_cuentas/models_pago.py        # EstadoIntent: quitar autorizando/aprobado/rechazado/no_autorizado
src/mcp_cuentas/almacen_intents.py    # quitar device_code / token_transaccion / beneficiario_hash
src/mcp_cuentas/clients/core_cuentas.py     # capturar() sin token_transaccion (era material de verificación)

# [MODIFICAR] agente
src/agent/autorizacion/interaccion_stepup.py # [ELIMINAR] interacción de enlace/polling del cliente
src/agent/tools/confirmar_pago.py     # pasa a wrapper de routing puro (como el resto); sin conducir_autorizacion
src/agent/app.py (o donde se registre) # ajustar el registro de la tool si cambia su construcción

# [MODIFICAR] transversal/config
src/shared/config.py                  # quitar pago_as_url / pago_as_verify_tls (y dominios_* si queda sin uso)
src/shared/seguridad/url_allowlist.py # [ELIMINAR si queda sin uso] validar_url_autorizacion
src/shared/identificadores.py         # [ELIMINAR si queda sin uso] derivar_hash_beneficiario
src/shared/resultado.py               # MENSAJES["pagos"]: quitar estados del step-up
src/shared/auditoria.py               # Resultado: quitar pago_rechazado/pago_no_autorizado (ya no se producen)
.env.example                          # quitar bloques MANUBANK_PAGO_AS_* / MANUBANK_STEPUP_OIDC_*

# [MODIFICAR] Keycloak
keycloak/realms/manubank-realm.json   # quitar el cliente `stepup-as`

# [ELIMINAR/READAPTAR] pruebas
tests/integration/test_pago_stepup.py            # [ELIMINAR] (flujo device)
tests/integration/test_sec015_binding.py         # [ELIMINAR] (binding)
tests/integration/test_025_identidad_autorizador.py # [ELIMINAR] (match de identidad)
tests/contract/test_cliente_autorizacion.py      # [ELIMINAR] (interacción del cliente)
tests/unit/test_binding_pago.py                  # [ELIMINAR] (binding)
tests/unit/test_url_allowlist.py                 # [ELIMINAR si se quita la allowlist]
tests/integration/test_sec016_reserva.py         # [READAPTAR] reserva/captura sin gate de autorizado
tests/contract/test_mcp_pagos.py                 # [READAPTAR] preparar→confirmar sin step-up
tests/contract/test_agent_tool_pagos.py          # [READAPTAR] wrapper de confirmar_pago sin interacción
tests/contract/test_gateway_config.py            # [MODIFICAR] quitar aserción "pago-stepup-as no es target"
tests/contract/test_keycloak_realm.py            # [MODIFICAR] quitar aserciones del cliente stepup-as
tests/integration/test_sec004_pago_en_claro.py   # [CONSERVAR] enmascarado/saneo siguen
tests/evals/estructurales/test_principio_viii_pago.py # [READAPTAR] gate = payment_id (two-step), no step-up

# [MODIFICAR] documentación
README.md · CLAUDE.md · WARNING.MD · specs/README.md
```

**Structure Decision**: es un **retiro transversal**. El criterio rector del borrado: eliminar lo que existe
**solo** por el step-up (AS node, cliente device-grant, binding, interacción de enlace, estados y campos
derivados) y **conservar** lo que es independiente (patrón preparar/confirmar, reserva/captura en el core,
pertenencia, fondos, idempotencia, enmascarado/saneo). La verificación central de la feature es un **grep de
"cero referencia"** más una suite verde.

## Complexity Tracking

> No hay violación de la constitución que justificar. Lo que se registra es una **regresión de seguridad
> deliberada**, no una excepción a un principio.

| Decisión | Por qué | Registro |
|---|---|---|
| Retirar la autorización fuerte del pago (device grant + binding + match de identidad) | Decisión del usuario (Q1): el camino nunca cerró en vivo, era frágil y arrastraba scaffold muerto; un solo paso limpio pesa más que un mecanismo a medias | `WARNING.MD` `SEC-NNN` (nueva) + reapertura/regresión de SEC-013/015/016/018; specs `024`/`025` → *Retirado* |
| Conservar `preparar_pago`/`confirmar_pago` y reserva/captura del core | Mantiene Principio VIII (confirmación + idempotencia + auditoría) y el pago end-to-end sin el step-up | Contrato `pago-sin-stepup.md` |
| Conservar specs históricos `019`/`024`/`025` | Convención del repo: los specs son historia; se marcan *Retirado* | `specs/README.md` |

## Phases

### Phase 0: Research / decisiones de desmantelamiento (→ research.md) — hecho

D1 máquina de estados de `confirmar_pago` tras el retiro. D2 qué se elimina vs qué se conserva (binding,
allowlist, hash, AS client). D3 `core.capturar` sin token de step-up. D4 purga de compose/realm/config/env.
D5 pruebas/evals. D6 Principio VIII preservado + registro de la regresión de seguridad.

### Phase 1: Design & Contracts (→ data-model.md, contracts/, quickstart.md)

- `data-model.md`: `IntentPago`/`EstadoIntent`/`ResumenPago` tras el retiro (campos y estados que sobreviven);
  invariantes INV-029-*.
- `contracts/pago-sin-stepup.md`: estados de `preparar_pago`/`confirmar_pago` después del retiro y el gate VIII.
- `contracts/inventario-retiro.md`: inventario verificable de "cero referencia" (términos a grepear, servicios,
  cliente de realm, variables) con sus INV-029-*.
- `quickstart.md`: verificación offline (suite verde, grep vacío, arranque del stack sin el AS) + verificación
  viva mínima (preparar→confirmar→captura sin pantalla de aprobación).

### Phase final: Mantenimiento

- **`CLAUDE.md [029]`**: step-up de pago (Device Grant + node-oidc-provider `pago-stepup-as`) **retirado por
  completo**; el pago conserva el gate `preparar`/`confirmar` + `payment_id` (VIII) y la reserva/captura del
  core; se retiran binding/identidad/allowlist/AS; regresión de seguridad registrada; alcance solo
  `mcp-cuentas`.
- **`WARNING.MD`**: registrar `SEC-NNN` (pago sin autorización fuerte out-of-band); actualizar SEC-013/015/016/
  018 (reapertura/regresión); nota de que `pago-stepup-as` fue eliminado.
- **`specs/README.md`**: filas de `024`/`025` → estado *Retirado por 029*; fila nueva de `029`. `019`/`020`
  anotadas (su parte de step-up fue retirada por `029`).
