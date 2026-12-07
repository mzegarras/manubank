# Implementation Plan: Pago con autorización vinculada a la instancia y reserva/captura en el core

**Branch**: `020-pago-reserva-y-vinculo` | **Date**: 2026-12-07 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/020-pago-reserva-y-vinculo/spec.md`

## Summary

Endurecer la autorización fuerte del pago de `019` cerrando dos brechas sobre la misma pregunta
—*¿qué dato movemos y quién es su fuente de verdad?*—:

1. **Binding por instancia, verificado a la vuelta (SEC-015).** El step-up ya emite un `paymentId` en el
   `authorization_details` (RAR); falta **hacerlo cumplir**: al recibir el token aprobado, el MCP
   decodifica su `authorization_details` **offline** y exige `paymentId` == `IntentPago.payment_id`,
   `importe` igual y **hash del beneficiario** igual, **antes** de ejecutar. Fail-closed. El token del AS
   es material de **verificación**, nunca la instrucción.
2. **Registro en el core antes de autorizar + captura (SEC-016).** `preparar_pago` **registra** el pago
   en el core (valida cuenta origen + fondos, guarda la instrucción como fuente de verdad durable,
   **sin** retener fondos) y recibe una referencia; `confirmar_pago`, tras verificar el binding, ordena
   al core **capturar** por **solo `payment_id`** (el core ejecuta con lo que guardó). Idempotencia
   `payment_id → folio` preservada; las reservas no capturadas se **cierran** (sin fondos que devolver,
   impide captura tardía).

Enfoque técnico: ampliación aditiva del MCP ya publicado `mcp_cuentas` (opción (b)); **no** cambia
`gateway/agentgateway/config.yaml` ni la red. El `authorization_details` se verifica con el verificador
OIDC existente (claim del JWT, offline). El core (fake/http) gana una semántica
`registrar/capturar/cancelar`. Estados y auditoría crecen de forma aditiva.

## Technical Context

**Language/Version**: Python 3.11+, imports absolutos `src.`

**Primary Dependencies**: MCP `mcp` 2.x (`MCPServer`), `httpx` (core/AS HTTP), PyJWT (decodificar el
`authorization_details` del token, offline), Pydantic. Sin dependencias nuevas.

**Storage**: Estado interno del MCP en memoria (`AlmacenIntentsEnMemoria`, ampliado con la referencia de
reserva); el core fake mantiene su estado en memoria (ahora con registro/captura/cancelación de reservas
e idempotencia por `payment_id`). Vault/Redis sin cambios.

**Testing**: pytest (unit/contract/integration + evals estructurales), dobles en memoria, sin red ni
`ANTHROPIC_API_KEY`; reloj y fábricas inyectables.

**Target Platform**: Servicio MCP en contenedor (red `manubank-interna` + `manubank-vault`).

**Project Type**: Servicio MCP (operación nueva sobre un MCP publicado).

**Performance Goals**: N/A (latencia dominada por el *polling* del step-up, ya existente).

**Constraints**: Principio X (sin puerto de host; polling saliente, sin callback entrante; AS no es
target del gateway). Principio IV / SEC-004 (el LLM no ve número de origen, beneficiario en claro, token
ni URL). Auditoría sin PII (Principio XI). No tocar `agentgateway/config.yaml`.

**Scale/Scope**: Dos handlers ya existentes (`preparar_pago`, `confirmar_pago`), el cliente del core, el
cliente del step-up (ya recibe `payment_id`), el almacén de intents, la auditoría y los dobles de prueba.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. System prompt mínimo** — ✅ No se toca el system prompt; la política "confirmar antes de ejecutar"
  ya vive ahí sin nombrar tools. Agregar binding/reserva no lo altera.
- **II/III. Tools y resultados autodescriptivos** — ✅ Se mantiene `{estado, mensaje, datos}`; los
  estados nuevos son aditivos y se describen en la tool (fuente de verdad = `tools/list`).
- **IV. Identidad desde la sesión** — ✅ El JWT sigue fuera de banda; ningún parámetro de identidad en el
  schema; el `payment_id` es opaco y no es identidad.
- **V/VI/VII. Controles fuera del modelo / datos no confiables / normalización** — ✅ El binding, el hash
  del beneficiario, la validación de fondos y el saneo se resuelven en el **borde del MCP**, no en el LLM.
- **VIII. Operaciones con efecto** — ✅ Refuerza el principio: confirmación + **autorización verificada**
  como gate en código, idempotencia por `payment_id`, auditoría de qué se reservó/capturó/cerró.
- **IX. Evals obligatorias** — ✅ Se añaden casos (binding no coincidente, fondos insuficientes, reserva
  cerrada, replay idempotente); los obligatorios de la constitución siguen cubiertos.
- **X. Frontera de confianza del Gateway** — ✅ Sin puerto de host nuevo; el core y el AS no son targets
  del gateway; step-up por polling saliente. Sin cambios en `config.yaml`.
- **XI. Auditoría sin PII** — ✅ Campos nuevos no sensibles (referencia de reserva/folio, `capacidad`);
  nunca número, importe, beneficiario, token ni URL.

**Resultado del gate**: PASA. Sin violaciones que justificar (Complexity Tracking vacío).

## Project Structure

### Documentation (this feature)

```text
specs/020-pago-reserva-y-vinculo/
├── plan.md              # Este archivo
├── research.md          # Fase 0 (decisiones resueltas)
├── data-model.md        # Fase 1 (entidades, estados, invariantes)
├── quickstart.md        # Fase 1 (escenarios de validación E1–E7)
├── contracts/           # Fase 1 (contrato del core reserva/captura + binding)
│   ├── core_reserva_captura.md
│   └── verificacion_binding.md
└── checklists/requirements.md
```

### Source Code (repository root)

```text
src/mcp_cuentas/
├── clients/
│   ├── core_cuentas.py          # + registrar()/capturar()/cancelar() en Protocol, Http y Fake
│   └── autorizacion_stepup.py   # (ya) paymentId en el RAR; + exposición del authorization_details a la vuelta
├── handlers/
│   ├── preparar_pago.py         # + registrar la reserva en el core antes de responder
│   └── confirmar_pago.py        # + verificar binding del token; capturar por payment_id; cerrar reserva
├── almacen_intents.py           # IntentPago += referencia de reserva; EstadoIntent (aditivo)
├── models_pago.py               # + hash del beneficiario; vista sin cambios de exposición
└── server.py                    # inyección sin cambios estructurales

src/shared/
├── seguridad/verificacion.py    # reutilizar para decodificar/verificar el authorization_details (offline)
└── (helper de hash del beneficiario, p. ej. identificadores.py)

tests/
├── contract/test_mcp_pagos.py           # + binding, reserva/captura, cancelación
├── integration/test_pago_stepup.py      # + E-nuevos (binding no coincide, fondos, cierre)
├── integration/test_sec015_binding.py   # test objetivo SEC-015
├── integration/test_sec016_reserva.py   # test objetivo SEC-016
└── evals/estructurales/                 # Principio VIII/XI siguen verdes
```

**Structure Decision**: Ampliación de `src/mcp_cuentas/` (opción (b)). No se crean módulos nuevos ni se
toca el gateway/compose. El servicio real `ms_cuentas` se representa por `CoreCuentasHttp` (endpoints de
reserva/captura/cancelación); en el demo, `CoreCuentasFake` en memoria.

## Complexity Tracking

> Sin violaciones de la constitución. No aplica.

## Phase 0: Outline & Research

Ver [research.md](./research.md). Resuelve los puntos aplazados en clarify:

- **Cómo lee el MCP el binding del token** → claim `authorization_details` del JWT, verificado **offline**
  con el verificador OIDC ya existente (sin introspección, sin llamada extra; coherente con `[017]`).
- **Hash del beneficiario** → algoritmo y normalización (SHA-256 sobre el beneficiario normalizado;
  determinista y testeable; el doble del AS atestigua el mismo hash).
- **Semántica reserva sin hold** → registrar valida fondos y guarda la instrucción; captura por
  `payment_id`; cancelar cierra el registro. Idempotencia por `payment_id` en las tres.
- **TTL de la reserva** → se coordina con el del intent/step-up; gana el menor (reusa el TTL del intent).
- **Estados aditivos** → `datos_invalidos`/`fondos_insuficientes`/`pago_no_autorizado` según corresponda,
  sin romper los de `019`.

## Phase 1: Design & Contracts

- [data-model.md](./data-model.md): `IntentPago` ampliado (referencia de reserva, hash de beneficiario),
  entidad **Reserva de pago (core)** con estados registrada→capturada/cerrada, **Autorización vinculada**
  (verificación), y la **invariante de consenso** (INV nuevos).
- [contracts/core_reserva_captura.md](./contracts/core_reserva_captura.md): contrato de
  `registrar`/`capturar`/`cancelar` del core (Protocol + Http + Fake), idempotencia, validación de fondos.
- [contracts/verificacion_binding.md](./contracts/verificacion_binding.md): invariantes de la
  verificación del `authorization_details` a la vuelta (fail-closed), y qué se audita.
- [quickstart.md](./quickstart.md): escenarios E1–E7 (feliz; binding no coincide; fondos insuficientes;
  reserva cerrada por rechazo/expiración; replay idempotente; retirada concurrente).

### Re-evaluación del Constitution Check (post-diseño)

Tras el diseño, el gate **sigue PASANDO**: sin puerto nuevo, sin cambio de gateway, sin PII en auditoría,
binding/reserva resueltos en el borde del MCP. Sin entradas en Complexity Tracking.

### Paso de mantenimiento (último de la fase final)

Actualizar `CLAUDE.md` con las decisiones de diseño y convenciones nuevas de esta feature, una línea por
decisión, con referencia a la spec (`[020] ...`). Solo información **transversal y relevante** para
futuras features (binding por instancia verificado offline; patrón registro/captura/cancelación del core
con validación de fondos sin hold; invariante de consenso intent≡reserva≡token; hash del beneficiario
para binding). Además registrar en `WARNING.MD` las fichas **SEC-015** y **SEC-016** con remediación =
esta feature, y marcar su cierre al completar la implementación.
