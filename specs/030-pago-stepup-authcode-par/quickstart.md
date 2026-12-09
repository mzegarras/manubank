# Quickstart — 030 Autorización fuerte del pago por enlace (verificación)

La verificación central es **offline** (suite con dobles: AS fake en el core, core fake pollable en el MCP,
interacción del agente inyectada). El flujo **vivo** (Keycloak + navegador) se verifica aparte.

## 0. Prerrequisitos

```bash
python3 -m venv .venv && .venv/bin/python -m pip install -e ".[dev]"
```

## 1. Suite offline verde (US1/US2/US4) — INV-030-1..16

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests && .venv/bin/black --check src tests
```

Casos clave (con dobles, sin red):

- **Core — vuelta OK** (`tests/unit/test_core_autorizacion.py`): `state` válido + token con `sub`==dueño +
  `acr`≥exigido + `iss` esperado ⇒ autoriza + captura (folio, débito); reserva `capturada`.
- **Core — negativas** (mismo archivo / `tests/integration/test_sec015_binding.py` readaptado): `state`
  reusado ⇒ no captura; `iss` ajeno ⇒ no captura; `sub` ajeno ⇒ `rechazado` (INV-030-1/2); `acr` bajo ⇒ no
  captura (SEC-021, con doble); importe/beneficiario de la reserva alterados ⇒ no coincide ⇒ cerrada.
- **MCP — confirmar_pago pollable** (`tests/contract/test_mcp_pagos.py`): `pendiente`⇒`requiere_autorizacion`
  con `url` del borde; `autorizando`+`registrada`⇒`pago_pendiente`; `capturada`⇒`pago_realizado` + folio;
  segundo `confirmar_pago`⇒mismo folio (INV-030-13/15).
- **Agente — enlace fuera del modelo** (`tests/contract/test_agent_tool_pagos.py`): el wrapper intercepta
  `requiere_autorizacion`, valida HTTPS+allowlist, el resultado terminal no lleva `url` (INV-030-14).
- **Auditoría sin PII** (`test_mcp_pagos.py`): ni enlace, ni importe, ni beneficiario, ni token/`state`; folio
  como referencia (Principio XI).

## 2. Frontera (US3) — INV-030-7/8/9

```bash
docker compose config >/dev/null && echo "compose OK"
docker compose config | grep -c 'ports' # mcp-cuentas NO debe listar ports (Principio X)
# El borde expone SOLO 2 rutas tras nginx; no es target del gateway:
.venv/bin/python -m pytest -q tests/contract/test_gateway_config.py tests/contract/test_borde_pagos.py
```

## 3. Cero regresión de la limpieza de `029` — SC-006

```bash
grep -rniI -e 'device_code' -e 'node-oidc-provider' -e 'pago-stepup-as' -e 'AutorizacionStepUp' \
  src/ docker-compose.yml keycloak/ && echo "HAY REGRESIÓN" || echo "sin device flow / node-oidc OK"
```

## 4. Flujo vivo (opcional; requiere stack + `ANTHROPIC_API_KEY` + navegador)

```bash
# Prerrequisitos del borde: cert TLS self-signed y /etc/hosts para el navegador
./pagos-borde/nginx/tls/gen-cert.sh
echo "127.0.0.1  pagos.manubank.test" | sudo tee -a /etc/hosts
echo "127.0.0.1  keycloak"            | sudo tee -a /etc/hosts   # frontchannel del login (split D4)

docker compose up -d --build keycloak core-cuentas mcp-cuentas mcp-tarjetas mcp-reclamos \
  tokenizacion redis agentgateway jaeger pagos-borde
export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
docker compose run --rm --build -it -e MANUBANK_DEMO_JWT agent -i
# Pide: "transfiere 500 soles a la cuenta 0099-8877-6655-4321, concepto alquiler"
# El agente prepara, pide confirmación; al confirmar, el CLIENTE imprime el enlace
# https://pagos.manubank.test/pagar/{payment_id}. Lo abres: ves importe + beneficiario enmascarado,
# inicias sesión fuerte en Keycloak, apruebas; el banco captura y el agente informa el folio.
docker compose down
```

**Esperado vivo (SC-001..SC-003)**: aprobación con el dueño ⇒ `pago_realizado` + folio + débito durable;
enlace reenviado/otra identidad, detalle alterado, `state` reusado o `iss` ajeno ⇒ no captura.

## 5. Brechas (SC-008)

```bash
grep -nE 'SEC-019|SEC-015|SEC-020|SEC-021' WARNING.MD
# SEC-019 Cerrada (vuelve el 2.º factor); SEC-015 re-cerrada (binding del lado del banco);
# SEC-020 (borde+nginx+TLS+clave del cliente) y SEC-021 (acr residual + AS no atestigua detalle) registradas.
```
