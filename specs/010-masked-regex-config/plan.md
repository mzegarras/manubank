# Implementation Plan: Masked configurable por regex y contrato en inglés

**Branch**: `010-masked-regex-config` | **Date**: 2026-11-30 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/010-masked-regex-config/spec.md`

## Summary

Dos cambios acoplados sobre el servicio de tokenización `[008]` y sus consumidores:

1. **`masked` configurable por regex** (P1): mover la generación del valor enmascarado de código
   fijo a una **configuración declarativa** (`mascaras.yaml`) con **una regla por tipo** más una
   `por_defecto`. Cada regla es una **sustitución regex** (`patrón` que captura lo revelado +
   `reemplazo` que compone la salida), capaz de reproducir `**** ***** ***** 1232`. Un **guardrail
   duro en código** garantiza que nunca se revelen más de los últimos 4 caracteres, pase lo que
   pase en la config (fail-closed a máscara segura).
2. **Nomenclatura `type`/`value`/`masked` de punta a punta** (P2): renombrar los campos del
   contrato efectivo del vault (`tipo→type`, `valor→value`, `mostrar→masked`) **y** el campo que la
   capa del agente expone al LLM (`mostrar→masked` en `ResumenCuenta`/`ResumenTarjeta`, descripciones
   de tools y evals).

Enfoque técnico: reescribir `src/tokenizacion/enmascarado.py` como motor de reglas regex + carga
fail-safe de YAML; inyectar las reglas en `VaultTokenizacion`; renombrar los campos pydantic/JSON del
contrato y propagar `masked` hasta la capa del agente. Sin estados nuevos, sin cambios en el system
prompt, sin tocar la frontera (Gateway) ni la red privada del vault.

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos `src.`, ejecutado con raíz en PYTHONPATH)

**Primary Dependencies**: FastAPI + uvicorn (servicio del vault), pydantic 2 (modelos del contrato),
**PyYAML** (nuevo: cargar `mascaras.yaml`), httpx (cliente transversal). LangChain 1.x / MCP en los
consumidores (sin cambios estructurales).

**Storage**: Redis (almacén del vault) — sin cambios. La config de máscaras es un archivo YAML
local al servicio, cargado al arrancar (no persistido en Redis).

**Testing**: pytest — `tests/unit` (motor de enmascarado + vault), `tests/contract` (INV-M*/INV-A*),
`tests/integration` (cuentas/tarjetas, SEC-001/003), `tests/evals/estructurales` (Principios I/III/
VII/X).

**Target Platform**: Contenedores Linux (docker-compose); el vault vive en la red privada
`manubank-vault`.

**Project Type**: Monorepo módulo-a-módulo (servicios internos + agente), un módulo por carpeta en `src/`.

**Performance Goals**: N/A. El enmascarado es O(n) sobre valores ≤64 caracteres; el guardrail es una
búsqueda de subcadena acotada. Carga de YAML una sola vez al arrancar.

**Constraints**: El `masked` NUNCA revela más de los últimos 4 caracteres del valor (tope duro,
Principio VII + invariante de seguridad). El vault NO se publica en el Gateway (Principio X). La
auditoría no registra valores ni config con PII (Principio XI).

**Scale/Scope**: Pequeño. 3 tipos actuales (`cuenta`/`tarjeta`/`cliente`) + `por_defecto`; dos
consumidores (MCP de cuentas y de tarjetas). ~8 archivos de `src/` + tests.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Estado | Nota |
|-----------|--------|------|
| I. System prompt mínimo | ✅ PASS | El renombrado toca descripciones de tool y la forma del resultado, **no** el system prompt. El prompt no nombra campos; sigue intacto. |
| II. Tools autodescriptivas | ✅ PASS | Se actualizan las descripciones de `consultar_cuentas`/`consultar_tarjetas` para nombrar `masked` (antes `mostrar`). |
| III. Resultados autodescriptivos | ✅ PASS | La forma `{estado, mensaje, datos}` no cambia; dentro de `datos`, el campo pasa de `mostrar` a `masked`. Sin estados nuevos. |
| VI. Datos no confiables | ✅ N/A | `masked` es derivado determinista, no texto libre del origen. |
| VII. Normalización determinista | ✅ PASS (reforzado) | El enmascarado se resuelve en el servicio con una regla determinista; nunca en el modelo. |
| VIII. Operaciones con efecto | ✅ N/A | Todo sigue siendo de solo lectura. |
| IX. Evals obligatorias | ⚠️ GATE | Hay cambio en descripción de tool y en la forma del resultado ⇒ **se DEBE** actualizar/pasar el set de evals estructurales (campo `masked`, formato por tipo). Cubierto en tareas. |
| X. Frontera de confianza | ✅ PASS | El vault sigue sin publicarse; `mascaras.yaml` es config local del servicio interno. Sin nuevos targets ni cambios de red. |
| XI. Auditoría sin PII | ✅ PASS | FR-011: ni la config ni el `masked` se registran con PII; el warning del guardrail no incluye el valor. |

**Resultado del gate**: PASS. Ningún principio se suspende ⇒ **no** se abre entrada nueva en
`WARNING.MD`. SEC-001/SEC-003 (cerradas) se **refuerzan** (guardrail explícito); SEC-004 (movimientos)
queda fuera de alcance (ver spec). La invariante `INV-T3` de `[008]` se **revisa** (de prefijo fijo a
regla configurable) — se documenta en `contracts/`, no es una brecha.

## Project Structure

### Documentation (this feature)

```text
specs/010-masked-regex-config/
├── plan.md              # Este archivo
├── research.md          # Fase 0: decisiones de diseño
├── data-model.md        # Fase 1: ReglaMascara, contrato, schema de mascaras.yaml
├── quickstart.md        # Fase 1: cómo validar de punta a punta
├── contracts/           # Fase 1: invariantes verificables (INV-T*/INV-M*/INV-A*)
└── checklists/requirements.md
```

### Source Code (repository root)

```text
src/tokenizacion/
├── mascaras.yaml            # NUEVO: reglas de enmascarado por tipo (patrón+reemplazo) + por_defecto
├── enmascarado.py           # REESCRITO: ReglaMascara, MASCARAS_POR_DEFECTO, cargar_mascaras(), enmascarar(... mascaras)
├── models.py                # RENOMBRADO: ItemEmitir.type/value, ItemEmitido.masked, SolicitudResolver.type, ItemResuelto.value
├── server.py                # Lee type/value, construye {id_ref, masked}/{token, value}; carga mascaras → vault
├── vault.py                 # VaultTokenizacion(mascaras=...); emitir usa enmascarar(..., mascaras)
└── __init__.py              # docstring: "masked"

src/shared/
├── config.py                # NUEVO campo: mascaras_path (MANUBANK_MASCARAS_PATH)
└── tokenizacion_cliente.py  # JSON del contrato usa type/value/masked/value (DTO interno sin cambio obligatorio)

src/mcp_cuentas/
├── models.py                # ResumenCuenta.mostrar → masked
└── handlers/consultar_cuentas.py  # mapea masked

src/mcp_tarjetas/
├── models.py                # ResumenTarjeta.mostrar → masked
└── handlers/consultar_tarjetas.py # mapea masked

src/agent/tools/
├── consultar_cuentas.py     # descripción: "masked"
└── consultar_tarjetas.py    # descripción: "masked"

pyproject.toml               # + pyyaml>=6

tests/
├── unit/test_enmascarado.py            # NUEVO: regex por tipo, por_defecto, guardrail, carga YAML
├── unit/test_tokenizacion_vault.py     # INV-T3 revisado (formato de tarjeta)
├── contract/*                          # masked (antes mostrar)
├── integration/*                       # masked (antes mostrar)
└── evals/estructurales/test_tokenizacion_salida.py  # campo masked + formato
```

**Structure Decision**: Capacidad (b) — operación/campo sobre MCPs y servicio ya publicados; **no**
cambian `gateway/agentgateway/config.yaml` ni `docker-compose.yml`. Un archivo de config nuevo
(`mascaras.yaml`) dentro del módulo del vault; el resto son ediciones in-place.

## Complexity Tracking

> Sin violaciones de la constitución que justificar. El guardrail y la carga fail-safe son medidas de
> seguridad alineadas con los Principios VII y XI, no complejidad añadida injustificada.

## Fase final — Mantenimiento

Como último paso de la implementación:

- **Actualizar `CLAUDE.md`** con las decisiones de diseño y convenciones nuevas de esta feature, una
  línea por decisión, con referencia `[010]`. Candidatas (solo si son transversales y útiles a
  features futuras):
  - `[010]` El contrato del vault usa `type`/`value`/`masked` (antes `tipo`/`valor`/`mostrar`); el
    renombrado es de punta a punta e incluye el campo `masked` que la capa del agente expone al LLM
    (`ResumenCuenta`/`ResumenTarjeta`) — excepción deliberada a la disciplina de español para nombres
    de campo.
  - `[010]` El `masked` se genera por **regla regex configurable por tipo** en `src/tokenizacion/mascaras.yaml`
    (`patrón`+`reemplazo`, con `por_defecto`); añadir/ajustar formato NO requiere código. Carga
    fail-safe a defaults si falta/está mal el YAML.
  - `[010]` Guardrail duro en `enmascarado.py`: el `masked` nunca revela más de los últimos 4
    caracteres del valor aunque la config lo pida (fail-closed a máscara segura); refuerza SEC-001/003.
- **Actualizar `specs/010-masked-regex-config/spec.md`** → **Status**: `Implementando` (al iniciar la
  implementación, según convención del proyecto).
