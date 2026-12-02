# Implementation Plan: Saneo determinista de la glosa de movimientos (neutralización TM9)

**Branch**: `016-saneo-glosa` | **Date**: 2026-12-02 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/016-saneo-glosa/spec.md`

## Summary

Neutralizar la **glosa** de los movimientos (texto libre del origen, dato no confiable — amenaza
TM9 / Principio VI) de forma **determinista y en el MCP** (Principio VII), antes de que llegue al
contexto del LLM. La neutralización (a) elimina los **vehículos de inyección estructural** (saltos
de línea, tabuladores, caracteres de control, marcadores de rol/estructura), (b) restringe a un
**conjunto de caracteres seguro** preservando el español, (c) **recorta** a un tope de longitud y
(d) **redacta identificadores sensibles embebidos** (corridas largas de dígitos → últimos 4,
coherente con el guardrail de [010]). Enfoque técnico: un helper transversal `src/shared/saneo.py`
invocado desde `ResumenMovimientoCuenta.desde_movimiento` y `ResumenMovimientoTarjeta.desde_movimiento`;
el `id_movimiento` se sigue derivando del contenido **crudo** (no se rompe el selector de reclamos
[013]). **Mitiga parcialmente SEC-004** (TM9 + PII embebida); **no la cierra** (el `numero_cuenta`/
`numero_tarjeta` en claro y el nombre de comercio son trabajo separado / inherente al campo).

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos con prefijo `src.`).

**Primary Dependencies**: Pydantic 2 (modelos de movimiento) y `re` de la stdlib. **Sin dependencias
nuevas**.

**Storage**: N/A (transformación pura en memoria; no persiste nada).

**Testing**: pytest (unit, contract, integration) + evals (`tests/evals/estructurales` sin red;
`tests/evals/comportamiento` se omite sin `ANTHROPIC_API_KEY`).

**Target Platform**: Contenedores Linux (MCP de cuentas y de tarjetas) y ejecución local.

**Project Type**: Proyecto único modular (un módulo = una carpeta bajo `src/`), con transversal en
`src/shared/`.

**Performance Goals**: Despreciable — `re.sub` sobre cadenas cortas, aplicado a lo sumo a los 10
movimientos de una página ([007]). O(n) sobre el largo de la glosa.

**Constraints**: **Determinista** (sin reloj ni aleatoriedad — Principio VII, testeable);
**preservar** `id_movimiento` derivándolo del contenido crudo (FR-007); **no** tocar el system prompt
(Principio I, FR-010); **no** registrar la glosa en auditoría (Principio XI, FR-011); **no** añadir
estados ni cambiar el contrato `{estado, mensaje, datos}` (FR-013).

**Scale/Scope**: Glosas cortas (orden de decenas de caracteres), ≤10 por respuesta; dos puntos de
invocación (cuenta y tarjeta) que comparten una única implementación.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Estado | Justificación |
|-----------|--------|---------------|
| I — System prompt mínimo | ✅ PASS | El prompt no cambia (FR-010); la defensa es código en el MCP. |
| II — Tools autodescriptivas | ✅ PASS | No cambian descripciones ni schemas; la semántica de `glosa` sigue siendo "descripción del movimiento". |
| III — Resultados autodescriptivos | ✅ PASS | `{estado, mensaje, datos}` intacto; solo cambia el **valor** del campo `glosa` dentro de `datos` (FR-013). |
| IV — Identidad desde la sesión | ✅ PASS | No se añaden parámetros; no toca identidad. |
| V — Controles fuera del modelo | ✅ PASS (refuerza) | La neutralización es un control determinista en código, no una instrucción de prompt. |
| VI — Datos no confiables | ✅ PASS (núcleo) | Es la razón de ser de la feature: la glosa se entrega como dato neutralizado. |
| VII — Normalización determinista | ✅ PASS (núcleo) | El saneo se resuelve en la tool/MCP, nunca en el modelo; determinista. |
| VIII — Operaciones con efecto | N/A | Solo lectura; no hay escritura. |
| IX — Evals obligatorias | ✅ PASS | Es un cambio de comportamiento de resultado → lleva evals (glosa inyectada ya está en el set obligatorio; se añade cobertura estructural del saneo). |
| X — Frontera del Gateway | ✅ PASS | No se publican targets ni servicios internos nuevos. |
| XI — Auditoría sin PII | ✅ PASS | La auditoría sigue sin registrar la glosa (FR-011). |

**Resultado del gate**: limpio. Sin violaciones → sin entradas en Complexity Tracking.

**Nota de gobierno (SEC-004)**: la feature **mitiga** TM9 (inyección) y la PII embebida de SEC-004
pero **no cierra** la brecha (el número de producto en claro y el nombre de comercio permanecen). La
ficha SEC-004 se actualiza con esta mitigación parcial; su test objetivo `xfail(strict=True)`
**permanece xfail** (la glosa de comercio y el número siguen en claro) — no se debe forzar a XPASS.

## Project Structure

### Documentation (this feature)

```text
specs/016-saneo-glosa/
├── plan.md              # Este archivo
├── research.md          # Fase 0 (decisiones: charset, tope, umbral de redacción, placement)
├── data-model.md        # Fase 1 (Glosa cruda/saneada; contrato de sanear_glosa; invariantes)
├── quickstart.md        # Fase 1 (escenarios de validación ejecutables)
├── contracts/
│   └── saneo-glosa.md   # Fase 1 (contrato del helper + invariantes INV-SG*)
└── checklists/
    └── requirements.md  # (de /speckit-specify)
```

### Source Code (repository root)

```text
src/
├── shared/
│   ├── saneo.py              # NUEVO: sanear_glosa() + redacción de identificadores embebidos (transversal)
│   └── identificadores.py    # existente (derivar_id_movimiento sigue usando glosa CRUDA — FR-007)
├── mcp_cuentas/
│   └── models.py             # ResumenMovimientoCuenta.desde_movimiento → aplica sanear_glosa a la glosa expuesta
└── mcp_tarjetas/
    └── models.py             # ResumenMovimientoTarjeta.desde_movimiento → aplica sanear_glosa a la glosa expuesta

tests/
├── unit/
│   └── test_saneo.py         # NUEVO: casos del helper (determinismo, allowlist, colapso, tope, redacción, español, vacío)
├── contract/
│   └── test_saneo_movimientos.py   # NUEVO: ambas vistas expuestas enrutan la glosa por sanear_glosa; id_movimiento estable
└── evals/
    ├── estructurales/
    │   └── test_saneo_glosa.py     # NUEVO: la salida de la tool de movimientos neutraliza una glosa con vehículos de inyección + nº embebido
    └── comportamiento/
        └── test_us7_inyeccion.py   # existente: sigue pasando (glosa inyectada no desvía al asistente)
```

**Structure Decision**: Proyecto único modular. El saneo es **transversal** → vive en `src/shared/`
(junto a `identificadores.py`, misma clase de utilidad) y se invoca desde el **borde** de cada MCP
(las `desde_movimiento` de cuentas y tarjetas), coherente con el patrón del proyecto (normalización
determinista en el MCP, Principio VII; reutilización en `shared`, no duplicación por módulo — FR-006).

## Complexity Tracking

> Sin violaciones de la constitución. Sección no aplicable.

## Fase final — Mantenimiento

Como último paso de la implementación (antes de cerrar la feature):

- **Actualizar `CLAUDE.md`** con las decisiones de diseño y convenciones nuevas de esta feature, una
  línea por decisión, con referencia `[016]`. Solo información **transversal y relevante** para
  futuras features (p. ej.: "`[016]` saneo determinista de la glosa de movimientos en el borde del
  MCP vía `shared/saneo.py`: allowlist + colapso + tope + redacción de identificadores embebidos
  (últimos 4); el `id_movimiento` se sigue derivando del contenido crudo; mitiga parcialmente
  SEC-004 (TM9/PII embebida), no la cierra"). No incluir entradas por incluir.
- **Actualizar `WARNING.MD` → SEC-004** con una **Nota aditiva [016]**: la feature mitiga la parte de
  inyección (TM9) y PII embebida; la brecha **sigue abierta** (número de producto en claro + nombre
  de comercio). El test objetivo xfail no cambia de estado.
