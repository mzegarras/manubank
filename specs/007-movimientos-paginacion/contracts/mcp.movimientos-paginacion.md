# Contrato MCP — Paginación y confirmación de periodo (`007`)

Invariantes verificables del **lado MCP** (handlers de cuentas y tarjetas). Amplían de forma
**aditiva** `mcp.movimientos.md` ([004]) y `mcp.movimientos-pertenencia.md` ([005]); no los sustituyen.
Las pruebas de contrato comprueban estos `INV-MPG*`.

## Operaciones afectadas

- `consultar_movimientos_cuenta` (MCP de Cuentas) — `src/mcp_cuentas/handlers/consultar_movimientos.py`
- `consultar_movimientos_tarjeta` (MCP de Tarjetas) — `src/mcp_tarjetas/handlers/consultar_movimientos.py`

Ambas ganan el parámetro `desde: int = 0` (reenviado desde la tool vía Gateway).

## Invariantes

- **INV-MPG1 (orden determinista)**: antes de paginar, los movimientos del periodo se ordenan por
  `fecha_hora` **descendente** con orden **estable** (empate ⇒ orden del origen). Para el mismo
  periodo y producto, la página devuelta es **idéntica** entre llamadas con el mismo `desde`.
- **INV-MPG2 (tamaño de página)**: `len(movimientos devueltos) ≤ TAMANO_PAGINA` (10). Con `total ≤ 10`
  y `desde = 0`, se devuelven **todos** (`len == total`).
- **INV-MPG3 (campos de paginación)**: la respuesta incluye `total` (int ≥0) y `hay_mas` (bool), con
  `hay_mas == (desde + len(pagina) < total)`.
- **INV-MPG4 (periodo asumido)**: `periodo_asumido == True` **si y solo si** la llamada no indicó
  `anio` ni `mes`; `False` cuando el cliente indicó el periodo.
- **INV-MPG5 (robustez de `desde`)**: `desde < 0` se trata como `0`; `desde ≥ total` ⇒ `movimientos`
  vacío con `hay_mas == False` y `resultado == "ok"` cuando `total > 0`. Con `total == 0` ⇒
  `resultado == "sin_movimientos"` (como en `004`).
- **INV-MPG6 (no interfiere con pertenencia/periodo)**: si se indica un `numero` ajeno/inexistente ⇒
  `no_pertenece` **sin paginar** (no se consultan ni ordenan movimientos); `periodo_invalido` y
  `no_autenticado` se comportan igual que en `004`/`005`. `desde` nunca cambia el producto consultado.
- **INV-MPG7 (auditoría sin PII)**: toda llamada —incluida la continuación (`desde > 0`)— emite un
  registro con `num_items == total` del periodo y `periodo = YYYY-MM`, sin `desde`, número ni glosa
  (Principio XI).
- **INV-MPG8 (sin estado nuevo)**: no se añade ningún valor al `Literal Resultado` de
  `auditoria.py`; `ok`/`sin_movimientos` cubren la paginación.

## Ejemplo (no normativo)

`consultar_movimientos_cuenta(anio=None, mes=None, desde=0)` sobre un periodo con 25 movimientos:

```jsonc
{ "resultado": "ok", "periodo": {"anio": 2026, "mes": 11},
  "movimientos": [ /* 10 más recientes */ ], "total": 25, "hay_mas": true, "periodo_asumido": true }
```

Continuación `... desde=10`: `movimientos` = siguientes 10, `hay_mas: true`. `... desde=20`:
`movimientos` = últimos 5, `hay_mas: false`. `... desde=25`: `movimientos` = `[]`, `hay_mas: false`,
`resultado: "ok"`.
