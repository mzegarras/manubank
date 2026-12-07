# Quickstart — 021 Core de Cuentas

Guía de validación end-to-end. Prueba que el core funciona solo y como **reemplazo directo** del fake en
el MCP. (El código se implementa en `/speckit-implement`; aquí se documentan los escenarios runnable.)

## Prerrequisitos

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"   # FastAPI/uvicorn/pyjwt ya están; sin deps nuevas
```

## 1. Tests (offline, sin red ni Keycloak)

```bash
# Suite completa
.venv/bin/python -m pytest -q

# Solo el core
.venv/bin/python -m pytest tests/contract/test_core_cuentas_api.py \
                           tests/unit/test_core_servicio.py \
                           tests/contract/test_core_resource_server.py \
                           tests/integration/test_core_drop_in.py
```

Cubren: endpoints y estados (contract), fondos sin hold / captura con instrucción guardada / TTL /
idempotencia (unit), rechazo resource-server por aud/scope (Principio X), y el **drop-in** del MCP
(`CoreCuentasHttp`) contra el core real vía transporte `TestClient`.

## 2. Correr el core localmente (HTTP)

```bash
# BD efímera temporal para probar; modo prueba (sin exigir OBO)
MANUBANK_AUTH_FAKE=true \
MANUBANK_CORE_DB_PATH=/tmp/core_cuentas.db \
MANUBANK_CORE_SEED=true \
.venv/bin/python -m src.core_cuentas.server
# escucha en http://localhost:9004
```

### Escenarios manuales (con un JWT de prueba en Authorization)

| # | Acción | Esperado |
|---|--------|----------|
| E1 | `GET /cuentas` como `cli-001` | 200 con sus 2 cuentas (saldos sembrados). |
| E2 | `GET /cuentas` como `cli-002` | 200 `[]` (sin cuentas). |
| E3 | `GET /cuentas/movimientos?anio=2026&mes=11` como `cli-001` | 200 con los movimientos de noviembre. |
| E4 | `GET /cuentas/movimientos?anio=2026&mes=9` como `cli-001` | 200 `[]` (mes sin movimientos). |
| E5 | `POST /cuentas/pagos/reservas` (origen propio, importe ≤ saldo) | 200 `{reserva_ref}`; saldo **sin cambios**. |
| E6 | Repetir E5 con el mismo `payment_id` | 200 mismo `reserva_ref` (idempotente). |
| E7 | `POST .../{payment_id}/captura` con `X-Transaction-Token` | 200 `{folio}`; saldo del origen **debitado**. |
| E8 | Repetir E7 | 200 mismo `folio`; saldo **no** vuelve a bajar (idempotente). |
| E9 | `POST /cuentas/pagos/reservas` con importe > saldo | **409** (fondos insuficientes). |
| E10 | Capturar una reserva vencida (TTL agotado) | 4xx, no captura (expirada). |

## 3. Drop-in en el demo Docker (core real detrás del MCP)

El `docker-compose.yml` añade el servicio `core-cuentas` (red privada `manubank-core`, sin puerto de
host) y flipa el MCP a core real:

```yaml
# mcp-cuentas:
MANUBANK_CORE_FAKE: "false"
MANUBANK_CORE_CUENTAS_URL: http://core-cuentas:9004
```

```bash
docker compose build
docker compose up -d
docker compose run --rm agent "¿me muestras mis cuentas?"      # datos vienen del core real (SQLite)
docker compose run --rm agent "muéstrame mis movimientos de noviembre"
```

**Verificación de frontera (Principio X)**: el core **no** tiene puerto de host y **no** es alcanzable
desde el agente ni el gateway; solo `mcp-cuentas` lo alcanza por `manubank-core`.

```bash
docker compose ps core-cuentas        # sin columna de puertos publicados
docker compose exec agent sh -c 'wget -qO- http://core-cuentas:9004/cuentas; echo $?'  # debe fallar (sin ruta)
```

**Durabilidad (FR-021)**:

```bash
docker compose restart core-cuentas
docker compose run --rm agent "¿me muestras mis cuentas?"      # mismos datos tras el reinicio (volumen)
```

## 4. Nota de seguridad (demo)

En el demo, el canje OBO MCP→core puede correr en **modo relajado/fake** (como el canje MCP→vault de
[018]); el diseño OBO está cerrado y cubierto por los tests de contrato offline. El residual del demo se
registra en `WARNING.MD` como **SEC-017** (Aceptada, temporal; solo entorno de prueba).
