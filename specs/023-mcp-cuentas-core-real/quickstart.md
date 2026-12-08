# Quickstart — Verificación viva: el MCP de cuentas usa el core real (023)

Objetivo: demostrar, de punta a punta, que cuentas, movimientos y una operación de pago provienen del
**core real durable** (SQLite) y que **no** se sirven datos de demostración. Cubre US1/US3 y
SC-001/004/006.

## Prerrequisitos

- `docker compose` disponible; `ANTHROPIC_API_KEY` exportada (el agente la necesita).
- Entorno local para las pruebas offline:
  ```bash
  python3 -m venv .venv && .venv/bin/python -m pip install -e ".[dev]"
  ```

## Parte A — Pruebas offline (sin red): el default es el core real y la suite sigue verde

```bash
# Toda la suite pasa sin servicios levantados (los dobles se inyectan en las pruebas).
.venv/bin/python -m pytest -q

# Invariante de esta feature: core real por defecto (INV-023-1).
.venv/bin/python -m pytest tests/unit/test_config.py -q
```

Esperado: suite en verde; `cargar_config()` sin entorno ⇒ `core_fake is False` y URL del core en `:9004`.

## Parte B — Verificación viva end-to-end (stack con el core real)

```bash
docker compose build
docker compose up -d        # levanta core-cuentas (SQLite durable) + MCPs + gateway + keycloak + …
```

El servicio `mcp-cuentas` corre con `MANUBANK_CORE_FAKE=false` y `MANUBANK_CORE_CUENTAS_URL=http://core-cuentas:9004`
(ya cableado por `021`). El core siembra su SQLite si está vacío.

### B.1 Consulta de cuentas y movimientos (SC-001)

```bash
docker compose run --rm agent "¿me muestras mis cuentas y mis movimientos de este mes?"
```

Esperado: el agente devuelve las cuentas/movimientos **del core** (resumen enmascarado, sin número en
claro). Para confirmar que la fuente es el core y no memoria, inspeccionar el SQLite durable:

```bash
# El volumen core-cuentas-datos monta /data en el contenedor del core.
docker compose exec core-cuentas sh -c "ls -l /data && sqlite3 /data/core_cuentas.db '.tables'"
```

### B.2 La fuente es el core (no memoria)

Modificar un saldo directamente en el SQLite del core y repetir la consulta: el cambio DEBE reflejarse.

```bash
docker compose exec core-cuentas sh -c \
  "sqlite3 /data/core_cuentas.db \"UPDATE cuentas SET saldo = saldo + 1 WHERE 1 LIMIT 1;\""
docker compose run --rm agent "¿cuál es el saldo de mis cuentas?"
```

Esperado: el saldo mostrado incluye el ajuste (prueba de que se lee del core, no del conjunto demo).

### B.3 Operación de pago contra el core (SC-006, Principio VIII)

```bash
docker compose run --rm -it agent -i
# en el REPL: pedir una transferencia a una cuenta propia con fondos; confirmar cuando el agente lo pida.
```

Esperado: `preparar_pago → pago_preparado` (reserva registrada en el core) y, tras la confirmación
explícita, la captura queda en el SQLite. Verificar la reserva/folio:

```bash
docker compose exec core-cuentas sh -c "sqlite3 /data/core_cuentas.db 'SELECT * FROM reservas;'"
```

### B.4 Durabilidad (SC-006)

```bash
docker compose restart core-cuentas mcp-cuentas
docker compose run --rm agent "¿cuáles fueron mis últimos movimientos?"
```

Esperado: el efecto del pago persiste tras el reinicio (volumen durable).

### B.5 Fail-closed: core caído ⇒ error_origen, nunca datos fake (SC-004)

```bash
docker compose stop core-cuentas
docker compose run --rm agent "¿me muestras mis cuentas?"
```

Esperado: el agente responde con un error de origen genérico (sin datos de demostración, sin detalles
técnicos). Rearrancar: `docker compose start core-cuentas`.

## Limpieza

```bash
docker compose down            # conserva el volumen core-cuentas-datos
docker compose down -v         # elimina también el volumen (BD del core)
```

## Notas

- **SEC-017** (abierta/aceptada): el tramo MCP→core corre relajado (el core verifica el JWT por firma y la
  pertenencia por `sub`); esta feature no lo cierra. Ver `WARNING.MD`.
- Alcance: solo `mcp-cuentas`. Los MCP de tarjetas/reclamos siguen con su core en memoria.
