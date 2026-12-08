# Implementation Plan: El MCP de cuentas usa el core real (sin datos fake en ejecución)

**Branch**: `023-mcp-cuentas-core-real` | **Date**: 2026-12-08 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/023-mcp-cuentas-core-real/spec.md`

## Summary

El core bancario real ya existe (`src/core_cuentas/`, FastAPI + SQLite durable, `021`) y el
`docker-compose` ya cablea `mcp-cuentas` a él. Lo que queda es (a) hacer que el **valor por defecto del
producto** sea el core real —hoy el default de código es el fake— de modo que el doble en memoria quede
**confinado a las pruebas**, y (b) **verificar en vivo, de punta a punta**, que cuentas, movimientos y una
operación de pago provienen del core durable y no se sirven datos de demostración (el gap que `021` dejó:
validado solo offline).

Enfoque técnico: cambio **mínimo y de cableado**, sin tocar handlers, schemas de tools, system prompt ni
la configuración del gateway. Se invierte el valor por defecto de `MANUBANK_CORE_FAKE` (de `true` a
`false`), se alinea el puerto por defecto del core, se añade una prueba que fija el default como invariante
y se documenta un quickstart de verificación viva. El doble en memoria (`CoreCuentasFake`) se conserva
**solo** como instrumento de prueba (las pruebas lo inyectan directamente, sin depender del default).

## Technical Context

**Language/Version**: Python 3.11+, imports absolutos con prefijo `src.`

**Primary Dependencies**: sin dependencias nuevas (`CoreCuentasHttp` ya existe; `sqlite3`/FastAPI del core
son de `021`)

**Storage**: ninguna propia; el core es dueño del almacenamiento durable (SQLite, `021`)

**Testing**: pytest (suite offline con dobles) + quickstart de verificación viva con `docker compose`

**Target Platform**: Linux (contenedores); ejecución local soportada

**Project Type**: microservicios internos + agente (un módulo = una carpeta bajo `src/`)

**Performance Goals**: sin objetivos nuevos (el camino HTTP al core ya existe en `021`)

**Constraints**: la suite de pruebas DEBE seguir corriendo **sin red** (dobles inyectados); **fail-closed**
ante fallo del core (nunca fallback a fake); sin cambios de contrato hacia el LLM (Principio I/II)

**Scale/Scope**: cambio puntual de configuración + verificación; alcance limitado a `mcp-cuentas`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. System prompt mínimo** — ✅ no se toca el system prompt (cambio de cableado, no de interfaz).
- **II. Tools autodescriptivas** — ✅ no cambian descripciones ni schemas de tools.
- **III. Resultados autodescriptivos** — ✅ los handlers y la forma `{estado, mensaje, datos}` no cambian;
  un fallo del core sigue siendo `error_origen` genérico.
- **IV. Identidad desde la sesión** — ✅ la pertenencia la resuelve el core por la identidad del cliente;
  ninguna tool recibe identificador de cliente.
- **V. Controles fuera del modelo** — ✅ sin cambios.
- **VI / VII. Datos no confiables / normalización determinista** — ✅ el saneo de glosa y la
  normalización siguen en el borde del MCP; sin cambios.
- **VIII. Operaciones con efecto** — ✅ el flujo de pago (preparar/confirmar, gate + idempotencia) no
  cambia; la verificación viva lo ejercita contra el core real.
- **IX. Evals obligatorias** — ✅ se añade una prueba que fija "core real por defecto" como invariante; las
  evals estructurales existentes (que inyectan el fake) siguen verdes.
- **X. Frontera de confianza del Gateway** — ⚠️ **con excepción aceptada preexistente**. El core sigue
  siendo servicio interno (red privada `manubank-core`, sin puerto de host, **no** target del gateway). El
  tramo MCP→core corre en **modo relajado** (reenvía el JWT de usuario, que el core verifica por firma) en
  lugar del **token de usuario delegado** que exige el Principio X. Esto es **SEC-017** (abierta/aceptada,
  registrada por `021`); esta feature **no la introduce ni la cierra** — la mantiene por decisión de
  alcance. Ver Complexity Tracking.
- **XI. Auditoría sin PII** — ✅ la auditoría no cambia; sigue sin `sub` en claro, números, glosas ni
  montos.

**Resultado**: PASA, con una sola excepción documentada y preexistente (SEC-017), sin introducir
violaciones nuevas.

## Project Structure

### Documentation (this feature)

```text
specs/023-mcp-cuentas-core-real/
├── plan.md              # Este archivo
├── research.md          # Fase 0: decisiones (default, puerto, fail-closed, verificación viva)
├── data-model.md        # Fase 1: campos de configuración afectados + invariantes
├── quickstart.md        # Fase 1: verificación viva end-to-end
├── contracts/
│   └── core-modo-datos.md   # Invariantes verificables (INV-023-*)
├── checklists/
│   └── requirements.md  # Checklist de calidad de la spec (ya creado)
└── tasks.md             # Fase 2 (/speckit-tasks — NO lo crea /speckit-plan)
```

### Source Code (repository root)

```text
src/
├── shared/
│   └── config.py                      # [MODIFICAR] default MANUBANK_CORE_FAKE: true → false;
│                                       #             default core_cuentas_url: :9000 → :9004
├── mcp_cuentas/
│   ├── server.py                      # [SIN CAMBIOS esperados] _construir_core() ya es binario
│   │                                   #   fake XOR http; al invertir el default usa http por defecto
│   └── clients/
│       └── core_cuentas.py            # [SIN CAMBIOS] CoreCuentasFake se conserva como doble de prueba
└── core_cuentas/                      # [SIN CAMBIOS] el microservicio real de 021

tests/
├── unit/
│   └── test_config.py                 # [AÑADIR/AMPLIAR] invariante: cargar_config() sin env ⇒
│                                       #   core_fake is False (INV-023-1)
├── contract/ · evals/estructurales/   # [SIN CAMBIOS] inyectan CoreCuentasFake directamente → verdes
└── evals/comportamiento/              # [SIN CAMBIOS] también inyectan el fake; omitidas sin API key

docker-compose.yml                     # [SIN CAMBIOS] mcp-cuentas ya con CORE_FAKE=false + URL :9004 (021)
gateway/agentgateway/config.yaml       # [SIN CAMBIOS] el core no es target del gateway (Principio X)
```

**Structure Decision**: cambio puntual en `src/shared/config.py` (defaults) + una prueba de invariante en
`tests/unit/`. Todo lo demás (handlers, cliente HTTP, core, compose, gateway) permanece intacto: el core
real ya está implementado y cableado por `021`; esta feature solo consolida el default del producto y
verifica el resultado.

## Complexity Tracking

> Excepción al Principio X mantenida por decisión de alcance (no es complejidad nueva de esta feature).

| Violación | Por qué se mantiene | Alternativa más simple descartada porque |
|-----------|---------------------|------------------------------------------|
| Principio X: tramo MCP→core sin token de usuario delegado (modo relajado, **SEC-017**) | El canje OBO real MCP→core exige la cascada de cliente/audiencias por capacidad en Keycloak; está fuera del alcance acordado (el usuario pidió "que use el core, nada de fake", no cerrar SEC-017). El core igual **verifica el JWT por firma** (JWKS) y la pertenencia por `sub`: el tramo no está sin autenticar, solo sin audiencia/scope delegados. | Cerrar SEC-017 aquí: rechazado por alcance/tiempo; se registra como seguimiento con la misma postura que el canje MCP→vault del demo de `[018]`. La feature no empeora la brecha (idéntica a `021`). |

## Phases

### Phase 0: Research (→ research.md)

Decisiones de diseño a consolidar:

- **D1** Invertir el valor por defecto `MANUBANK_CORE_FAKE` de `true` a `false`.
- **D2** Alinear el puerto por defecto `core_cuentas_url` a `:9004` (puerto real del core de `021`).
- **D3** Confirmar la ausencia de fallback a fake y la postura fail-closed ante fallo del core.
- **D4** Definir la verificación viva end-to-end (qué se prueba y cómo se observa el efecto durable).
- **D5** No-regresión de la suite offline y confinamiento del doble a pruebas.

### Phase 1: Design & Contracts (→ data-model.md, contracts/, quickstart.md)

- `data-model.md`: campos de configuración afectados (modo de datos, URL del core) + invariantes.
- `contracts/core-modo-datos.md`: invariantes verificables por prueba (INV-023-*).
- `quickstart.md`: procedimiento repetible de verificación viva (stack arriba → consulta + pago →
  efecto durable → reinicio).

### Phase final: Mantenimiento

- **Actualizar `CLAUDE.md`** con las decisiones de diseño y convenciones nuevas de esta feature, una línea
  por decisión, con referencia a la spec (p. ej. `[023] El default del producto es el core real; el fake
  queda confinado a pruebas…`). Incluir solo información **transversal y relevante** para futuras features
  (no entradas por incluir).
