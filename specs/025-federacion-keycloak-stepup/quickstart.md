# Quickstart — Verificación viva: federación del step-up a Keycloak (025)

Objetivo: el cliente autoriza el pago con su **identidad real de Keycloak** (SSO) y el banco captura **solo**
si quien autoriza es el **dueño** del pago. Cubre US1/US2/US3 y SC-001/002/003/005.

## Prerrequisitos

- Lo de `024`: cert del AS (`./pago-stepup-as/tls/gen-cert.sh`) y `/etc/hosts` → `127.0.0.1 auth.manubank.test`.
- `MANUBANK_PAGO_AS_URL=https://auth.manubank.test:9005` en `.env`; `ANTHROPIC_API_KEY` para el agente.
- Keycloak alcanzable por el navegador en `http://localhost:8081` (frontchannel, D3).
- Cliente `stepup-as` importado en el realm (viene en `manubank-realm.json`).

## Parte A — Offline (sin red): match de `sub` e `iss` intacto

```bash
.venv/bin/python -m pytest -q
# match identidad↔dueño (INV-025-4) y no-regresión del binding:
.venv/bin/python -m pytest tests/contract/test_mcp_pagos.py tests/unit/test_binding_pago.py -q
# iss central sin cambios (INV-025-6):
grep -n "KC_HOSTNAME: http://keycloak:8080" docker-compose.yml
```

Esperado: verde. Un token de step-up con `sub` ≠ dueño ⇒ `pago_no_autorizado`; `iss` central intacto.

## Parte B — Verificación viva end-to-end

```bash
docker compose up -d --build keycloak pago-stepup-as core-cuentas mcp-cuentas mcp-tarjetas mcp-reclamos tokenizacion redis agentgateway jaeger
export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
docker compose run --rm --build -it -e MANUBANK_DEMO_JWT agent -i
# pide una transferencia desde tu cuenta y confirma
```

### B.1 SSO real (US1, SC-001/002)

Al confirmar, abre el enlace de autorización (`https://auth.manubank.test:9005/...`). Esperado: el AS te
**redirige a Keycloak** (`localhost:8081`) para iniciar sesión como `cli-001`; tras autenticarte vuelves al
consentimiento del pago. Si repites con sesión de Keycloak activa, **no** pide login otra vez (SSO).

### B.2 Identidad ligada al dueño (US2, SC-003)

Autoriza con `cli-001` (dueño) ⇒ **captura** (`pago_realizado`). Para la prueba negativa, autentícate en
Keycloak como un usuario **distinto** del dueño del pago ⇒ el MCP responde **`pago_no_autorizado`**, sin
capturar.

### B.3 Sin usuario local (US3, SC-004)

```bash
grep -niE "USUARIO_DEMO|password" pago-stepup-as/server.js || echo "OK: sin usuario/credencial local"
```

### B.4 Fail-closed (SC-005)

```bash
docker compose stop keycloak
# intenta autorizar un pago → el AS no puede autenticar → no se captura
docker compose start keycloak
```

## Notas

- **SEC-018 reducida**: sin login local; residuos = TLS self-signed del AS + secreto de prueba del cliente
  `stepup-as` (clase SEC-012). Ver `WARNING.MD`.
- **Riesgo D3** (research): si el redirect del navegador falla, revisa el override del authorization_endpoint
  al host browser-reachable (`localhost:8081`) manteniendo el backchannel interno (`keycloak:8080`).
- El servicio Node sigue siendo **scaffold no validado en vivo** (`024`): espera ajustes en la 1ª corrida.
