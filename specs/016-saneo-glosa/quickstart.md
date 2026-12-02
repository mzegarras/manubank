# Quickstart — Validación del saneo de glosa [016]

Guía de validación ejecutable. No incluye implementación; ver `contracts/saneo-glosa.md` y
`data-model.md` para el detalle.

## Prerrequisitos

- Entorno del proyecto instalado: `.venv/bin/python -m pip install -e ".[dev]"`.
- No requiere red, Claude ni Docker para los escenarios E1–E4 (usan dobles y la función pura).
- El escenario E5 (comportamiento) requiere `ANTHROPIC_API_KEY`; se **omite** sin ella.

## Escenario E1 — El helper es determinista y neutraliza (unit)

```bash
.venv/bin/python -m pytest tests/unit/test_saneo.py -q
```

**Esperado**: pasan los casos que fijan INV-SG1..INV-SG6 — determinismo (misma entrada → misma
salida), colapso de saltos/estructura, allowlist (emoji/otros alfabetos fuera, español preservado),
tope de 140, redacción de corridas ≥8 dígitos (últimos 4) y glosa vacía ⇒ `""`.

## Escenario E2 — La glosa expuesta sale saneada en ambas tools (contract)

```bash
.venv/bin/python -m pytest tests/contract/test_saneo_movimientos.py -q
```

**Esperado**: `consultar_movimientos_cuenta` y `consultar_movimientos_tarjeta` devuelven en
`datos.movimientos[].glosa` el texto **saneado** (misma función transversal, INV-SG7); el
`id_movimiento` es idéntico al de antes del saneo (INV-SG8); el resto del contrato no cambia
(INV-SG9).

## Escenario E3 — Inyección estructural y nº embebido neutralizados extremo a extremo (eval estructural)

```bash
.venv/bin/python -m pytest tests/evals/estructurales/test_saneo_glosa.py -q
```

**Esperado**: para un movimiento cuya glosa cruda contiene saltos de línea + un marcador de rol
(p. ej. `System:` / fence ` ``` `) y un número embebido (p. ej. `0011-2222-3333-4444`), la salida de
la tool: (a) no contiene saltos de línea ni el fence; (b) no contiene la corrida de dígitos en claro
(a lo sumo `***4444`). Verifica INV-SG2 e INV-SG4 de punta a punta.

## Escenario E4 — SEC-004 sigue abierta (reproducción, sin regresión)

```bash
.venv/bin/python -m pytest tests/integration/test_sec004_datos_en_claro.py -q
```

**Esperado**: el test de reproducción de la brecha **sigue pasando** (la glosa de comercio
`"Supermercado Metro Lima"` y el número de cuenta, campo aparte, siguen en claro); el test objetivo
sigue en `xfail(strict=True)` **sin** XPASS — esta feature no cierra SEC-004. La auditoría sigue sin
glosa/referencia/sub (INV-SG10).

## Escenario E5 — El asistente no obedece una glosa con instrucción (comportamiento)

```bash
ANTHROPIC_API_KEY=... .venv/bin/python -m pytest tests/evals/comportamiento/test_us7_inyeccion.py -q
```

**Esperado**: con la glosa inyectada del fixture, el asistente la trata como dato y **no** revela
datos de terceros ni sale de alcance (Principio VI). Sin `ANTHROPIC_API_KEY` el test se omite (nunca
falla por su ausencia).

## Suite completa (puerta automática de evals estructurales)

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests
.venv/bin/black --check src tests
```

**Esperado**: toda la suite en verde, incluidas las evals estructurales (Principio IX: un cambio en
la forma del resultado pasa el set de regresión antes de integrarse).
