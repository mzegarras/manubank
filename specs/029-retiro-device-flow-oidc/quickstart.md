# Quickstart — 029 Retiro del step-up de pago (verificación)

Valida que el mecanismo quedó retirado **sin romper** el pago. La verificación central es **offline**; la viva
es un smoke test mínimo.

## 0. Prerrequisitos

```bash
python3 -m venv .venv && .venv/bin/python -m pip install -e ".[dev]"
```

## 1. Cero referencia (US1 / FR-003 / SC-001) — INV-029-10

El ámbito es **código y configuración viva** (`src/`, `tests/`, `docker-compose.yml`, `keycloak/`,
`.env.example`): ahí una coincidencia sería wiring vivo o muerto. La **documentación** (`WARNING.MD`,
`CLAUDE.md`, `README.md`, `specs/`) **sí** nombra lo retirado, en **pasado**, por diseño (Q2: "marcando lo
retirado") — es el registro de la brecha/decisión, no una referencia viva.

Debe devolver **vacío** sobre el ámbito de código/config:

```bash
grep -rniI \
  -e 'device_code' -e 'node-oidc-provider' -e 'oidc-provider' -e 'pago-stepup-as' \
  -e 'stepup-as' -e 'AutorizacionStepUp' -e 'autorizacion_stepup' -e 'binding_coincide' \
  -e 'token_transaccion' -e 'beneficiario_hash' -e 'derivar_hash_beneficiario' \
  -e 'validar_url_autorizacion' -e 'url_allowlist' -e 'PAGO_AS' -e 'STEPUP_OIDC' \
  -e 'requiere_autorizacion' -e 'pago_no_autorizado' -e 'pago_pendiente' -e 'pago_rechazado' \
  src/ tests/ docker-compose.yml keycloak/ .env.example
# Esperado: sin salida (exit 1 de grep). Cualquier coincidencia = pendiente de retirar.
```

Archivos eliminados (no deben existir):

```bash
ls src/mcp_cuentas/clients/autorizacion_stepup.py src/mcp_cuentas/binding.py \
   src/agent/autorizacion/interaccion_stepup.py 2>&1   # Esperado: No such file
```

## 2. Compose y realm limpios (US1) — INV-029-11/12

```bash
docker compose config >/dev/null && echo "compose OK"      # sin referencias colgantes
docker compose config | grep -c 'pago-stepup-as'           # Esperado: 0
grep -c '"stepup-as"' keycloak/realms/manubank-realm.json  # Esperado: 0
```

## 3. Suite verde sin red (US1/US2 / FR-007) — INV-029-13

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests          # sin imports colgantes
```

Esperado: 100% verde; sin aserciones sobre `device_code`/token/step-up; evals estructurales de pago
(Principio VIII = gate `payment_id`) pasan.

## 4. Pago end-to-end sin pantalla de aprobación (US2 / SC-003)

Offline (dobles), el camino feliz:

```bash
.venv/bin/python -m pytest -q tests/contract/test_mcp_pagos.py
```

Comprobar en el test readaptado que: `preparar_pago` ⇒ `pago_preparado` (con `payment_id` + resumen
enmascarado); `confirmar_pago(payment_id)` ⇒ `pago_realizado` con folio en la **primera** llamada (sin
`requiere_autorizacion`, sin URL); un segundo `confirmar_pago` ⇒ **mismo folio** (idempotente).

Vivo (opcional, requiere stack + `ANTHROPIC_API_KEY`):

```bash
docker compose build && docker compose up -d
docker compose run --rm agent "transfiere 100 soles a la cuenta 0099-8877-6655-4321, concepto alquiler"
# Esperado: el agente prepara, pide confirmación en el chat, y al confirmar informa pago_realizado.
# NO se abre ningún navegador ni enlace de aprobación (ya no se genera).
docker compose down
```

## 5. Regresión registrada (US3 / SC-006)

```bash
grep -n 'SEC-0' WARNING.MD | tail       # existe la nueva SEC-NNN del pago sin autorización fuerte
grep -n 'Retirado' specs/024-*/spec.md specs/025-*/spec.md   # Status: Retirado
```

Esperado: `WARNING.MD` tiene la entrada nueva y SEC-015/016/018/013 actualizadas; specs `024`/`025` en estado
*Retirado*.
