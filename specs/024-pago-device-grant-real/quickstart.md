# Quickstart — Verificación viva: step-up de pago con Device Grant + RAR reales (024)

Objetivo: demostrar que una transferencia se **autoriza de verdad** en el navegador contra el AS de step-up
real y que el banco **captura solo** tras una autorización **ligada a ese pago**. Cubre US1/US2/US3 y
SC-001/002/006.

## Prerrequisitos

- `docker compose`; `ANTHROPIC_API_KEY` en `.env` (el agente la usa vía el gateway).
- `MANUBANK_PAGO_AS_URL=https://auth.manubank.test:9005` y `MANUBANK_PAGO_DOMINIOS_PERMITIDOS=manubank.test` en `.env`.
- Resolución del host de verificación en tu máquina (para el navegador):
  ```bash
  # /etc/hosts
  127.0.0.1   auth.manubank.test
  ```
- El AS sirve TLS **self-signed** (SEC-018): el navegador mostrará advertencia de certificado — acéptala (demo).

## Parte A — Pruebas offline (sin red): el fake sigue y los invariantes de código pasan

```bash
.venv/bin/python -m pytest -q
# invariantes clave de binding/selección de AS:
.venv/bin/python -m pytest tests/unit/test_binding_pago.py tests/unit/test_config.py -q
```

Esperado: verde. Con `MANUBANK_PAGO_AS_URL` **vacía** (entorno de test) se usa el AS **fake** (INV-024-7).

## Parte B — Verificación viva end-to-end

```bash
docker compose build
docker compose up -d        # incluye el nuevo servicio pago-stepup-as (borde + TLS)
# Mina el JWT de usuario (como en el demo de 017/022):
export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
```

### B.1 Autorización real y captura (US1, SC-001/006)

```bash
docker compose run --rm --build -it agent -i
# en el REPL: pide una transferencia desde una cuenta propia (p. ej. 0011-2233-4455-1234) a 0022-2233-4455-5555.
# El agente prepara el pago, muestra importe + beneficiario ENMASCARADO y pide confirmación.
# Al confirmar: el cliente valida la URL (https + manubank.test) y la imprime/abre:
#   Abre este enlace para autorizar el pago: https://auth.manubank.test:9005/device?user_code=...
```

Abre esa URL en el navegador del host → inicia sesión (usuario demo del AS) → verás el **detalle de la
operación** (importe + beneficiario enmascarado) → **Aprobar**. El cliente, que está sondeando, recibe el
token y el banco **captura**. Verifica el folio/débito en el core:

```bash
docker compose exec core-cuentas sh -c "sqlite3 /data/core_cuentas.db 'SELECT payment_id,estado,folio FROM reservas;'"
```

Esperado: estado capturado + folio; el agente informa `pago_realizado`.

### B.2 Sin aprobar ⇒ no se cobra (US1, SC-001)

Repite B.1 pero **rechaza** en el navegador (o no apruebes hasta que expire). Esperado: `pago_rechazado` o
`pago_expirado`; **sin** débito en el core.

### B.3 Binding: una autorización no sirve para otro pago (US2, SC-002)

Prueba negativa (manual/con script de apoyo): obtén un token aprobado para el pago A e intenta capturar con
un intento cuyo importe/beneficiario difieran. Esperado: `pago_no_autorizado`, sin captura. *(En código, lo
cubre el test de contrato INV-024-3 con el fake parametrizado; aquí se observa el fail-closed del binding.)*

### B.4 AS caído ⇒ error_origen (edge)

```bash
docker compose stop pago-stepup-as
# repite una transferencia y confirma
```

Esperado: el banco no asume aprobación; el flujo termina en `error_origen` (o se cancela), sin capturar.
Rearranca: `docker compose start pago-stepup-as`.

### B.5 Aislamiento (INV-024-6)

```bash
grep -n "pago-stepup-as" gateway/agentgateway/config.yaml || echo "OK: el AS NO es target del gateway"
docker compose port mcp-cuentas 2>/dev/null || echo "OK: mcp-cuentas sin puerto de host"
```

## Limpieza

```bash
docker compose down        # conserva volúmenes
```

## Notas

- **SEC-018** (nueva): el AS de step-up del demo usa TLS self-signed y login/consentimiento mínimo; no
  endurecido. Solo prueba. Ver `WARNING.MD`.
- **SEC-013**: cerrada en su parte Device-Grant+RAR; la parte OBO-preview sigue abierta.
- Si el polling del MCP falla por TLS (cert self-signed), revisa la confianza del CA del demo en el cliente
  (riesgo D3/2 de `research.md`).
