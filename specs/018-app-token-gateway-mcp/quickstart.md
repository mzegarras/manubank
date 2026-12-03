# Quickstart — 018 Delegación OBO / token-exchange

Guía de validación. Prueba que la delegación funciona end-to-end y que los rechazos son fail-closed.
Detalles de campos en [data-model.md](./data-model.md); invariantes en
[contracts/delegacion-obo.md](./contracts/delegacion-obo.md).

## Prerrequisitos

- `docker compose` con la imagen de **Keycloak ≥ 26.8** y `--features=token-exchange-delegation,parameterized-scopes` (ver compose).
- Realm `manubank` importado con audiencias por MCP, scopes de capacidad y token-exchange habilitado (INV-R*).
- `ANTHROPIC_API_KEY` solo para los escenarios con el agente real (se omiten sin ella).

## Suite offline (sin red ni Keycloak) — puerta automática

```bash
.venv/bin/python -m pytest -q \
  tests/contract/test_realm_obo.py \
  tests/contract/test_gateway_config_obo.py \
  tests/unit/test_token_exchange_cliente.py \
  tests/unit/test_verificar_scope.py \
  tests/integration/test_sec002_datos_en_claro.py \
  tests/integration/test_sec005_scope_vault.py \
  tests/evals/estructurales/test_principio_iv_identidad.py
```

Esperado: todos en verde. SEC-002 y SEC-005 ahora **afirman el cierre** (ya no `xfail`).

## Escenario A — Delegación feliz (agente→gateway→MCP)

1. Mina el JWT de usuario en Keycloak (helper `scripts/token_usuario.py`) con `aud=manubank-gateway`.
2. Lanza la frontera + MCP + vault + Keycloak (ver README, bloque de 018).
3. Invoca "muéstrame mis cuentas".
4. **Esperado**: el gateway valida el JWT de usuario, hace token-exchange a `aud=manubank-mcp-cuentas`
   con `scope=cuentas:leer` y `act=gateway`; el MCP acepta; se devuelve `ResumenCuenta` (con
   `id_ref`+`masked`). En Jaeger, el span del tool muestra `aud`/`scope` correctos (sin PII).

## Escenario B — Mínimo privilegio por salto (anti passthrough)

- Toma el token delegado de cuentas (`aud=manubank-mcp-cuentas`) y preséntalo directamente al **MCP
  de tarjetas**.
- **Esperado**: rechazo por audiencia (INV-M3), sin tocar el core. Auditoría `token_invalido` sin PII.

## Escenario C — Scope insuficiente

- Fuerza un canje sin el scope de la capacidad (p. ej. token con `cuentas:leer` invocando
  `preparar_reclamo`).
- **Esperado**: el MCP de reclamos rechaza por scope (INV-M2). `presentar_reclamo` exige
  `reclamos:presentar` (operación con efecto, Principio VIII).

## Escenario D — Vault exige scope de tipo (SEC-005)

- Llama al vault (desde un MCP) con un token delegado `aud=manubank-vault` **sin**
  `tokens:cuenta:resolver`.
- **Esperado**: el vault rechaza (INV-V2); el MCP responde `error_origen` (INV-V3). Fin del modo
  relajado.

## Escenario E — Fail-closed (STS/JWKS caído)

- Detén Keycloak y repite el Escenario A.
- **Esperado**: la política route-level y/o el canje fallan → el call se rechaza **antes** del core;
  nunca se procede "anónimo" (INV-G1/INV-M4). El modelo (:4000) no se ve afectado (INV-G5).

## Escenario F — Aislamiento (Principio X)

- Verifica que el agente **no** alcanza el vault ni el core directamente, y que el vault **no** es
  target del gateway (INV-G6). La identidad va por `x-user-authorization` (por petición), no en el
  schema del LLM (INV-A1/INV-A3).

## Limpieza

```bash
docker compose down -v
```
