# Quickstart — Validar 010 Masked configurable por regex

Guía para comprobar la feature de punta a punta. Detalles de campos en `data-model.md`; invariantes en
`contracts/`.

## Prerrequisitos

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"   # trae pyyaml>=6 (nuevo)
```

Sin red ni Claude: los tests usan core fake y el `TokenizacionFake` en memoria
(`MANUBANK_CORE_FAKE`/`MANUBANK_TOKENIZACION_FAKE` por defecto `true`).

## 1. Suite completa (regresión)

```bash
.venv/bin/python -m pytest -q
```

Esperado: todo verde. Presta atención a:
- `tests/unit/test_enmascarado.py` — regex por tipo, `por_defecto`, guardrail, carga YAML (nuevo).
- `tests/unit/test_tokenizacion_vault.py::test_inv_t3_*` — formato de tarjeta `**** ***** ***** <ult4>`.
- `tests/evals/estructurales/test_tokenizacion_salida.py` — salida con campo `masked`.
- contract/integration de cuentas y tarjetas — clave `masked` (antes `mostrar`).

## 2. P1 — Formato configurable por tipo (INV-T3′, INV-T17)

Verifica el formato que produce cada regla con la config inicial:

```bash
.venv/bin/python -c "from src.tokenizacion.enmascarado import enmascarar; \
print(enmascarar('tarjeta','4111 1111 1111 1232')); \
print(enmascarar('cuenta','0011-2233-4455-8012')); \
print(enmascarar('prestamo','9999-0000-1111-4567'))"
```

Esperado:
```
**** ***** ***** 1232
*** 8012
*** 4567        # tipo sin regla → por_defecto
```

**Cambiar el formato sin tocar código** (SC-001): editar `src/tokenizacion/mascaras.yaml`
(p. ej. `reemplazo` de `cuenta` a `cuenta-\1`) y repetir el comando; el `masked` de `cuenta` cambia.

## 3. P1 — Guardrail de seguridad (INV-T16, SC-002)

Una regla que intentara revelar el valor entero debe degradar a máscara segura:

```bash
.venv/bin/python -c "import re; from src.tokenizacion.enmascarado import enmascarar, MASCARAS_POR_DEFECTO, ReglaMascara; \
reglas=dict(MASCARAS_POR_DEFECTO); reglas['cuenta']=ReglaMascara(re.compile(r'^(.*)$'), r'\1'); \
print(enmascarar('cuenta','0011223344551234', mascaras=reglas))"
```

Esperado: `***` (no revela nada; el valor completo NO aparece).

## 4. P1 — Carga fail-safe (INV-T18, SC-005)

```bash
.venv/bin/python -c "from pathlib import Path; from src.tokenizacion.enmascarado import cargar_mascaras, enmascarar; \
reglas=cargar_mascaras(Path('/no/existe.yaml')); \
print(enmascarar('cuenta','0011223344551234', mascaras=reglas))"
```

Esperado: `*** 1234` (cayó a defaults de código, sigue enmascarando).

## 5. P2 — Nomenclatura de punta a punta (INV-T15, INV-M3′, INV-A1′, SC-004)

Comprobar que no quedan nombres antiguos en el contrato efectivo ni en el campo del agente:

```bash
grep -rn "mostrar" src/tokenizacion/models.py src/tokenizacion/server.py \
  src/shared/tokenizacion_cliente.py src/mcp_cuentas/models.py src/mcp_tarjetas/models.py \
  src/agent/tools/ || echo "OK: sin 'mostrar' en contrato ni capa del agente"
```

Esperado: `OK: ...` (el OpenAPI `tokenizacion.yaml` queda fuera, por diseño).

Salida de tool desde el agente (con core fake):

```bash
.venv/bin/python -m pytest tests/evals/estructurales/test_tokenizacion_salida.py -q
```

Esperado: cada producto en `datos` expone `masked` (y nunca el número/PAN en claro).

## 6. Lint / formato

```bash
.venv/bin/ruff check src tests
.venv/bin/black --check src tests
```
