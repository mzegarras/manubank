# Quickstart — Validación de selección de producto y pertenencia en movimientos

**Feature**: 005-movimientos-pertenencia | **Date**: 2026-11-29

Guía de validación end-to-end. Verifica que las tools de movimientos aceptan un `numero` de
producto y que la **pertenencia** se valida contra el `sub` del JWT. Detalle de campos e invariantes
en [data-model.md](./data-model.md) y [contracts/](./contracts/).

## Prerrequisitos

- Entorno de prueba: `MANUBANK_CORE_FAKE=true` (por defecto). Sin datos reales (SEC-004 abierta).
- Dependencias instaladas: `.venv/bin/python -m pip install -e ".[dev]"`.
- Las pruebas usan dobles (`CoreCuentasFake`/`CoreTarjetasFake`, `McpClientFake`) y JWT de prueba;
  **no** requieren Claude ni red.

## Datos de prueba (ampliación del core fake)

Para poder validar la pertenencia cruzada, el core fake incluye **al menos dos titulares distintos**:

- `cli-001`: dueño de la cuenta `0011-2233-4455-1234` (con movimientos en el mes actual) y de la
  tarjeta `4111-1111-1111-1234`.
- `cli-003` (nuevo): dueño de una cuenta y una tarjeta **distintas** (p. ej. `0022-...-5555` y
  `4222-...-5555`), para el caso "cuenta/tarjeta ajena".

(Un número que no pertenece a nadie en el fake sirve para el caso "inexistente".)

## Escenarios de validación

| # | Escenario | Entrada (como `cli-001`) | Resultado esperado |
|---|-----------|--------------------------|--------------------|
| **E1** | Cuenta propia por número | `numero` = cuenta de `cli-001`, mes actual | `ok`; solo movimientos de esa cuenta, con fecha/hora/glosa/moneda/importe(signo)/saldo |
| **E2** | Cuenta **ajena** | `numero` = cuenta de `cli-003` | `no_pertenece`; `movimientos = []`; sin atributos del recurso |
| **E3** | Cuenta **inexistente** | `numero` = número que no existe | `no_pertenece`; **respuesta idéntica a E2** (indistinguible) |
| **E4** | Propia sin actividad | `numero` = cuenta de `cli-001`, mes sin movimientos (p. ej. 2026-09) | `sin_movimientos` (≠ `no_pertenece`) |
| **E5** | Sin número (compat `004`) | sin `numero`, mes actual | Movimientos de **todos** los productos propios (comportamiento `004`) |
| **E6** | Formato con espacios/guiones | `numero` = cuenta propia con espacios/guiones | `ok` (normalización; misma salida que E1) |
| **E7** | Tarjeta (espejo) | `numero` = tarjeta propia / ajena / inexistente | `ok` / `no_pertenece` / `no_pertenece` |
| **E8** | Auditoría del intento denegado | repetir E2/E3 y revisar el log | `RegistroAuditoria` con `resultado=no_pertenece`, `num_items=0`, `periodo`; **sin** el número ni PII |
| **E9** | Sin autenticar | E1 con JWT inválido/ausente | `no_autenticado`; no se consulta el core |

**Clave de seguridad**: E2 ≡ E3 (misma respuesta observable, TP2) y E2 ≠ E4 (pertenencia denegada es
distinta de "sin actividad"). E8 confirma que el intento se audita sin filtrar el número.

## Comandos

```bash
# Suite completa
.venv/bin/python -m pytest -q

# Pruebas de esta feature (pertenencia en movimientos)
.venv/bin/python -m pytest tests/unit -k "pertenencia or movimientos"
.venv/bin/python -m pytest tests/integration -k "pertenencia"

# Lint / formato
.venv/bin/ruff check src tests
.venv/bin/black src tests
```

### Prueba manual con el agente (opcional; requiere ANTHROPIC_API_KEY y la frontera levantada)

```bash
# Chat interactivo (REPL [004]); pide, p. ej.:
#   "muéstrame los movimientos de mi cuenta 0011-2233-4455-1234 de este mes"   → ok
#   "y los de la cuenta 0022-...-5555"  (ajena)                                → no encuentra esa cuenta
.venv/bin/python -m src.agent.main -i
```

## Verificación de SEC-004 (sin cambios de estado)

SEC-004 sigue **abierta/aceptada**: en `E1`/`E6`/`E7(ok)` la referencia del producto y la glosa
viajan **en claro**. Novedad de `005`: el `numero` entra además como **entrada** del LLM (mismo dato;
nota aditiva en `WARNING.MD`). No se valida aquí el cierre de SEC-004; se hará al integrar la
tokenización.

## Criterios de aceptación (resumen)

- E1–E9 pasan como se indica.
- Ningún camino devuelve movimientos de un producto que no pertenezca al `sub` (INV-MP1/INV-MP2).
- `no_pertenece` es indistinguible entre ajeno e inexistente (SC-002/SC-003) y distinto de
  `sin_movimientos` (FR-006).
- El intento denegado se audita sin PII ni número (INV-MP5, SC-004).
