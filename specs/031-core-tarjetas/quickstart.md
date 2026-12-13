# Quickstart — Core de Tarjetas [031]

Guía de **validación** (no de implementación) de que `mcp-tarjetas` consume el **core real** y que el
doble en memoria quedó fuera del camino del producto. Referencias: `contracts/core-tarjetas.http.md`,
`data-model.md`.

## Prerrequisitos

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

## 1. Suite offline (US3 / SC-008) — sin red ni servicios

```bash
.venv/bin/python -m pytest -q
```

**Esperado**: verde. En particular:
- `tests/contract/test_core_tarjetas_api.py` — contrato HTTP del core vía `TestClient`.
- `tests/integration/test_core_tarjetas_drop_in.py` — handlers del MCP ↔ core real por `TestClient`
  inyectado, con `ProveedorTokenDelegadoFake`.
- Las pruebas existentes de tarjetas inyectan `CoreTarjetasFake` directamente (independiente del
  arranque del producto).

### 1b. FR-018 verificable (SC-003) — el arranque del MCP no instancia el fake

```bash
.venv/bin/python -m pytest -q tests/unit/test_mcp_tarjetas_arranque.py
```

**Esperado**: afirma que `src/mcp_tarjetas/server.py` no referencia `CoreTarjetasFake` y que
`_construir_core()` devuelve `CoreTarjetasHttp`.

## 2. Core de tarjetas aislado (US1/US2) — `TestClient`

Arrancar el core contra una BD temporal y consultar como `cli-001` (modo relajado, sin exigir OBO):

```bash
MANUBANK_CORE_DB_PATH=:memory: MANUBANK_AUTH_FAKE=true \
  .venv/bin/python - <<'PY'
from fastapi.testclient import TestClient
from src.core_tarjetas import server
server.reiniciar()
c = TestClient(server.app)
tok = "Bearer <JWT de cli-001>"   # p. ej. de scripts/token_usuario.py, o un JWT de prueba
print(c.get("/tarjetas", headers={"Authorization": tok}).json())
print(c.get("/tarjetas/movimientos",
            params={"anio":2026,"mes":11}, headers={"Authorization": tok}).json())
PY
```

**Esperado**: dos tarjetas de `cli-001` (una con `compras_extranjero: null`), y los movimientos de
2026-11 con importe con signo. Un `cli` sin tarjetas ⇒ `[]`. Un `numero` ajeno en movimientos ⇒ `[]`.

## 3. Resource server OBO (US1, Principio X) — 401/403

```bash
MANUBANK_CORE_DB_PATH=:memory: MANUBANK_APP_TOKEN_AUDIENCE=manubank-core-tarjetas \
MANUBANK_OIDC_ISSUER=<issuer> ...  # modo real
```

**Esperado**: token con `aud` ajena ⇒ **401**; token sin `core:tarjetas:leer` ⇒ **403**; token válido
delegado ⇒ **200**. (Cubierto por `test_core_tarjetas_api.py`.)

## 4. Verificación viva end-to-end (US4 / SC-002, SC-004, SC-007)

```bash
docker compose build
docker compose up -d keycloak core-tarjetas core-cuentas tokenizacion agentgateway \
  mcp-cuentas mcp-tarjetas mcp-reclamos
# Token de usuario (cli-001) desde Keycloak:
export JWT=$(.venv/bin/python scripts/token_usuario.py cli-001)
MANUBANK_DEMO_JWT=$JWT docker compose run --rm agent "¿me muestras mis tarjetas y sus consumos de este mes?"
```

**Esperado**:
- Las tarjetas/movimientos provienen del **core real** (`core-tarjetas`, SQLite durable), no de datos de
  demo en memoria (SC-002).
- **SC-004 (core caído)**: `docker compose stop core-tarjetas` y repetir ⇒ el agente responde
  `error_origen`, **nunca** datos fabricados.
- **SC-007 (durabilidad)**: modificar un dato directamente en el volumen `core-tarjetas-datos`,
  `docker compose restart core-tarjetas`, reconsultar ⇒ el cambio persiste y se refleja; la siembra no se
  repite (BD no vacía).

## 5. Evals (Principio IX)

```bash
.venv/bin/python -m pytest -q tests/evals/estructurales
```

**Esperado**: verde, incluido el caso que afirma que `core-tarjetas` **no** es target del Gateway
(Principio X) y que el MCP no expone datos sensibles nuevos (FR-020).

## Criterios de aceptación cubiertos

| Escenario | Dónde |
|-----------|-------|
| US1 tarjetas reales + tri-estado + sin_tarjetas + tipo | §2, `test_core_tarjetas_api.py` |
| US1 credencial inválida / core caído | §3, §4 (SC-004) |
| US2 movimientos periodo/duplicados/`numero` ajeno | §2, `test_core_tarjetas_api.py` |
| US3 suite offline con doble | §1 |
| US3 FR-018 sin fake en arranque | §1b |
| US4 verificación viva + durabilidad | §4 |
