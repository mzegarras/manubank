# Quickstart — Validación de `014` (cliente singleton, JWT opaco, resiliencia)

Guía de validación end-to-end. Los detalles de invariantes/entidades viven en
[contracts/cliente-gateway.md](./contracts/cliente-gateway.md) y [data-model.md](./data-model.md).

## Prerrequisitos
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"   # sin dependencias nuevas respecto de main
```

## 1. Pruebas automáticas (sin red, sin Claude)
```bash
# Suite completa
.venv/bin/python -m pytest -q

# Pruebas específicas de esta feature
.venv/bin/python -m pytest -q \
  tests/integration/test_sesion_singleton.py \
  tests/integration/test_multi_mcp_una_init.py \
  tests/integration/test_idempotencia_reintento.py \
  tests/integration/test_jwt_no_cruza_sesion.py \
  tests/contract/test_cliente_reintentos.py \
  tests/contract/test_cliente_reconexion.py \
  tests/contract/test_agent_gateway.py

# Regresión de opacidad del JWT (debe seguir verde)
.venv/bin/python -m pytest -q tests/evals/estructurales/test_principio_iv_identidad.py
```

**Resultado esperado**:
- `test_sesion_singleton`: dos invocaciones ⇒ **1** apertura de sesión / handshake (SC-001, INV-A10).
- `test_multi_mcp_una_init`: las tools de las 3 capacidades disponibles tras una init (SC-004, INV-A15).
- `test_cliente_reintentos`: transitorio recuperado en ≤3 ⇒ éxito; 4xx / `isError` ⇒ **1** intento;
  persistente ⇒ `error_origen` (SC-003/SC-007, INV-A11/A12).
- `test_cliente_reconexion`: sesión caída ⇒ reapertura transparente ⇒ éxito (INV-A13).
- `test_idempotencia_reintento`: reintento de `presentar_reclamo` ⇒ **mismo folio** (SC-005, INV-A12).
- `test_jwt_no_cruza_sesion`: cada MCP recibe su propio JWT; no hay cruce (SC-002, FR-011, INV-A14).
- `test_principio_iv_identidad`: ninguna tool expone identidad (INV-A14, regresión).

## 2. Validación manual — una sola inicialización en el REPL
Con la frontera levantada (`docker compose up` del gateway + MCPs) y `ANTHROPIC_API_KEY`:
```bash
.venv/bin/python -m src.agent.main -i    # REPL
# Escribe dos consultas seguidas, p. ej.:
#   ¿me muestras mis cuentas?
#   ¿y mis tarjetas?
```
**Esperado**: el segundo turno **no** reabre la sesión MCP (no hay nuevo handshake/descubrimiento).
Verificable por logs del cliente o por el span de trazas (una sola apertura por proceso).

## 3. Validación manual — resiliencia ante reinicio del Gateway
```bash
docker compose up -d
docker compose run --rm -it agent -i
#   (consulta 1)  ¿me muestras mis cuentas?        → responde
# en otra terminal, simula el microcorte/reinicio:
docker compose restart agentgateway
#   (consulta 2)  ¿y mis movimientos de este mes?  → debe responder igual tras reconectar
```
**Esperado**: la consulta 2 se resuelve pese al reinicio (reconexión + reintentos, INV-A13/A11). Si
el Gateway queda caído, tras agotar los reintentos el agente responde con una indisponibilidad
cortés (`error_origen`), nunca con una traza técnica ni un cuelgue (INV-A12).

## 4. Validación manual — idempotencia de escritura bajo corte
En el flujo de reclamos (`preparar_reclamo` → confirmar → `presentar_reclamo`), si `presentar` sufre
un microcorte y reintenta con el **mismo** token de confirmación, el resultado es el **mismo folio**
(no se crea un reclamo duplicado). Cubierto automáticamente por `test_idempotencia_reintento.py`.

## Criterios de aceptación cubiertos
| Criterio | Dónde se valida |
|----------|-----------------|
| SC-001 (0 handshakes extra) | §1 `test_sesion_singleton`, §2 REPL |
| SC-002 (JWT 100% a Gateway, 0% al LLM) | §1 `test_jwt_no_cruza_sesion` + eval IV |
| SC-003 (recuperación transitoria) | §1 `test_cliente_reintentos`, §3 |
| SC-004 (3 MCP en una init) | §1 `test_multi_mcp_una_init` |
| SC-005 (reintento de escritura sin duplicar) | §1/§4 `test_idempotencia_reintento` |
| SC-006 (inicio más rápido por reuso) | §2 REPL (percepción) |
| SC-007 (fallo persistente ⇒ error controlado) | §1 `test_cliente_reintentos`, §3 |
