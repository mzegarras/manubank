# Quickstart — Verificación viva: step-up con RAR nativo en Keycloak (026)

Objetivo: demostrar que **Keycloak** (con la extensión) emite un token de Device Grant que **lleva el detalle
del pago**, el banco **reverifica el binding** (SEC-015) y la **identidad** (`025`), y captura — **sin** el AS
node. Cubre US1/US2/US3.

> ⚠️ La **extensión Java es un scaffold NO validado** en el entorno de desarrollo del asistente. La primera
> corrida real casi seguro requiere iterar `keycloak-rar-extension/` (research R1: device-grant+RAR no es
> soportado por Keycloak de serie).

## Parte A — Offline (sin red): binding/identidad e `iss` intacto

```bash
.venv/bin/python -m pytest -q
# binding + identidad (ya cubiertos por el fake, 020/024/025):
.venv/bin/python -m pytest tests/unit/test_binding_pago.py tests/integration/test_025_identidad_autorizador.py -q
# iss central sin cambios (INV-026-4) y node eliminado (INV-026-5):
grep -n "KC_HOSTNAME: http://keycloak:8080" docker-compose.yml
test ! -d pago-stepup-as && echo "OK: pago-stepup-as eliminado" || echo "FALTA quitar pago-stepup-as"
grep -q "stepup-as" keycloak/realms/manubank-realm.json && echo "FALTA quitar cliente stepup-as" || echo "OK: sin stepup-as"
```

## Parte B — Build de la imagen custom de Keycloak + verificación viva

### B.0 Prerrequisitos
- Cert TLS self-signed de Keycloak para `*.manubank.test` (`keycloak/tls/`).
- `/etc/hosts`: `127.0.0.1  sso.manubank.test` (y `keycloak` si aplica al backchannel).
- `MANUBANK_PAGO_AS_URL=https://sso.manubank.test:8443/realms/manubank`, `MANUBANK_PAGO_AS_CLIENT_ID=stepup-device`,
  `MANUBANK_PAGO_AS_VERIFY_TLS=false` en `.env`.

### B.1 Construir e iniciar
```bash
docker compose build keycloak        # [026] imagen custom: hornea keycloak-rar-extension (kc.sh build)
docker compose up -d keycloak core-cuentas mcp-cuentas mcp-tarjetas mcp-reclamos tokenizacion redis agentgateway jaeger
# (NO hay pago-stepup-as)
export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
```

### B.2 La pieza clave — ¿el token lleva el `authorization_details`?
Antes del flujo completo, verifica el muro de R1 con un device grant directo:
```bash
RAR='[{"type":"payment_initiation","paymentId":"pt","instructedAmount":{"amount":"50.00","currency":"PEN"},"creditorAccount":{"masked":"x"},"creditorAccountHash":"h"}]'
curl -sk -X POST "https://sso.manubank.test:8443/realms/manubank/protocol/openid-connect/auth/device" \
  --data-urlencode "client_id=stepup-device" --data-urlencode "scope=openid" \
  --data-urlencode "authorization_details=$RAR"
# Esperado: 200 con device_code (NO "unsupported"/descarte). Si falla aquí, la extensión aún no captura el param (iterar).
```
Tras aprobar en el navegador y sondear el token, **decodifica el access_token** y confirma que incluye el
claim `authorization_details` con la forma esperada (`data-model.md` §1).

### B.3 Transferencia end-to-end (US1/US2)
```bash
docker compose run --rm --build -it -e MANUBANK_DEMO_JWT agent -i
# pide la transferencia; autoriza en Keycloak (sso.manubank.test); al aprobar, el banco captura.
docker compose exec core-cuentas sh -c "sqlite3 /data/core_cuentas.db 'SELECT payment_id,estado,folio FROM reservas;'"
```
Prueba negativa de identidad: autoriza con un usuario distinto del dueño ⇒ `pago_no_autorizado`.

### B.4 Retiro de node (US3)
```bash
docker compose config | grep -q "pago-stepup-as" && echo "FALTA quitarlo del compose" || echo "OK: sin pago-stepup-as en compose"
```

## Notas

- **SEC-018 eliminada** (se fue el AS node). **SEC-013**: cerrada la parte Device-Grant+RAR con la extensión;
  la OBO-preview sigue. Residuo: Keycloak TLS self-signed del demo (clase SEC-006/SEC-012).
- Si B.2 falla, el trabajo está en `keycloak-rar-extension/` (captura del `authorization_details` en el device
  endpoint) — ver su README y research R1.
