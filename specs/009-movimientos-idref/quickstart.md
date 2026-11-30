# Quickstart / Validación — Selector de movimientos por `id_ref` `[009]`

Guía de validación. No incluye código de implementación; referencia `contracts/*`, `data-model.md` y
`research.md`.

## Prerrequisitos

- Entorno del repo instalado (`.venv`); no hace falta Claude, red ni Redis para la puerta offline
  (vault en memoria con reloj inyectado).

## A. Validación offline (puerta automática)

```bash
.venv/bin/python -m pytest -q
```

Debe verificarse:

1. **Flujo con selector** (`tests/integration/test_movimientos_idref.py`):
   - emitir un `id_ref` para una cuenta del cliente (vía la consulta de cuentas, misma conversación),
     pedir movimientos con ese `id_ref` ⇒ `ok` con solo los movimientos de esa cuenta; el número real
     **no** aparece en `datos` (INV-M6/INV-A2).
   - lo mismo para tarjetas.
2. **No-resolución indistinguible** (INV-M3 / SC-002): `id_ref` inventado, de otra conversación y
   "expirado" (reloj inyectado > 15 min) ⇒ los tres dan **la misma** respuesta `no_pertenece`, sin
   consultar el core.
3. **Caída ≠ no válida** (INV-M4): con un tokenizador que simula caída ⇒ `error_origen` (distinto de
   `no_pertenece`).
4. **Pertenencia defensiva** (INV-M5): un `id_ref` que resuelve a un número que no está entre los
   productos del `sub` ⇒ `no_pertenece`.
5. **Sin selector** (SC-005): sin `id_ref`, resultados idénticos a `007` (ninguna regresión;
   `tests/integration/test_movimientos_paginacion.py` y `test_pertenencia_movimientos.py` ajustados).
6. **Auditoría sin PII** (INV-M7 / SC-003): ningún registro contiene el `id_ref` ni el número resuelto.
7. **Evals estructurales** (Principio IX): la tool de movimientos acepta `id_ref` (no `numero`) en su
   schema; `system_prompt.md` intacto; caso "referencia no resoluble → `no_pertenece`".

Expectativa de conteo: el set actual (166 passed, 12 skipped, 1 xfailed) se mantiene en verde con los
tests de `009` ajustados/añadidos (el total de "passed" sube con los casos nuevos).

## B. Validación Docker (resolución MCP→vault por red privada)

Con la frontera + vault + Redis levantados (ver quickstart de `008`):

```bash
docker compose up -d --build mcp-cuentas mcp-tarjetas tokenizacion redis agentgateway
docker compose run --rm --build agent -i
#   tú> ¿qué cuentas tengo?                 → el agente ve id_ref + '*** 1234'
#   tú> ¿y los movimientos de esa cuenta?   → el agente pasa el id_ref; el MCP lo resuelve y responde
```

Debe verificarse:
- El agente **solo** envía el `id_ref` al MCP (vía Gateway); la resolución ocurre MCP→vault por
  `manubank-vault` (el agente no alcanza el vault, Principio X).
- Una referencia caducada (tras 15 min) produce un `no_pertenece` accionable (el agente propone volver
  a consultar) sin afirmar que el producto no exista.

## C. Lint / formato

```bash
.venv/bin/ruff check src tests
.venv/bin/black --check src tests
```

## Definition of Done de la validación

- `pytest -q` en verde con los casos de `009`.
- Selector por `id_ref` funciona (cierra el gap de `008`); no-resolución ⇒ `no_pertenece`
  indistinguible; caída ⇒ `error_origen`; número real nunca en la salida ni en auditoría.
- `WARNING.MD`: nota aditiva `[009]` en SEC-004 y extensión de SEC-005 a la resolución.
