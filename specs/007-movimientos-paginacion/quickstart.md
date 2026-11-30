# Quickstart — Validación de `007` (paginación + confirmación de periodo)

Guía de validación end-to-end del delta. Detalles de campos/estados en
[data-model.md](./data-model.md) y [contracts/](./contracts/). Entorno de prueba (SEC-004 abierta).

## Prerrequisitos

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

Datos demo: `cli-001` tiene **más de 10** movimientos en el **mes actual** tanto en cuenta como en
tarjeta (ampliados en `src/mcp_cuentas/clients/core_cuentas.py` y
`src/mcp_tarjetas/clients/core_tarjetas.py`). El reloj se inyecta (`ahora`) en las pruebas.

## Validación offline (sin red / sin Claude) — puerta automática

```bash
.venv/bin/python -m pytest -q tests/unit/test_paginacion.py \
  tests/integration/test_movimientos_paginacion.py \
  tests/evals/estructurales
.venv/bin/ruff check src tests && .venv/bin/black --check src tests
```

Debe verificarse:

- **Helper `paginar()`**: recorte `[desde, desde+10)`, `total`, `hay_mas`, clamp de `desde<0`,
  estabilidad del orden (INV-MPG1).
- **>10 movimientos** (mes actual): `datos.movimientos` tiene **10**, `datos.hay_mas == true`,
  `datos.total == N` (INV-MPG2/3). **=10**: todos, `hay_mas == false`. **<10**: todos, `hay_mas == false`.
- **Continuación**: `desde=10` devuelve los siguientes sin solape ni repetición con la página 1
  (INV-MPG1); `desde ≥ total` ⇒ página vacía, `hay_mas == false`, `estado == "ok"` (INV-MPG5).
- **Confirmación de periodo**: sin `anio`/`mes` ⇒ `datos.periodo_asumido == true` y
  `datos.periodo == {mes actual}`; con periodo indicado ⇒ `periodo_asumido == false` (INV-MPG4).
- **No regresión** `005`: `numero` ajeno/inexistente ⇒ `no_pertenece` sin paginar (INV-MPG6).
- **Auditoría** (INV-MPG7): cada consulta y cada continuación registran `num_items == total`,
  `periodo = YYYY-MM`, sin `desde`/número/glosa.
- **Principios I/III/VII** (evals estructurales): prompt sin cambios; forma `{estado, mensaje, datos}`;
  recorte determinista.

## Validación de comportamiento (requiere `ANTHROPIC_API_KEY`)

```bash
ANTHROPIC_API_KEY=... .venv/bin/python -m pytest -q tests/evals/comportamiento/test_us8_paginacion.py
```

Debe verificarse (se **omite** sin API key, nunca falla por su ausencia):

- Ante un periodo con >10 movimientos, el agente muestra ~10 y **ofrece** ver el resto.
- Sin indicar mes, el agente **nombra** el mes y año que está mostrando.

## Prueba manual (opcional, frontera levantada)

```bash
docker compose build
docker compose run --rm agent "muéstrame mis movimientos"     # confirma el mes actual; si hay >10, ofrece el resto
docker compose run --rm agent "sí, muéstrame el resto"        # continúa el mismo periodo (chat interactivo: -i)
```

Esperado: el asistente confirma el periodo asumido y, cuando hay más de 10, ofrece y luego continúa
sin repetir movimientos.
