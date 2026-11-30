# Implementation Plan: Asistente base de ManuBank (system prompt mínimo y evals)

**Branch**: `006-asistente-base` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/006-asistente-base/spec.md`

## Summary

006 alinea el asistente con la constitución re-ratificada (v1.1.0). Hoy el system prompt
(`src/agent/prompts/system_prompt.py`) **incumple el Principio I**: nombra las cuatro tools, sus
parámetros (`numero`, `anio`, `mes`) y los siete códigos de estado, y creció capacidad a capacidad
(001→003→004→005). Esta feature lo reescribe a **mínimo y transversal** (identidad, tono, alcance y
políticas de los escenarios) y, como esos principios están **acoplados**, traslada el detalle
por-capacidad a las herramientas y sus resultados:

- **Resultados → `{estado, mensaje, datos}`** (Principio III): los cuatro handlers migran de
  `RespuestaConsulta{resultado, <lista>}` a un resultado con `estado` (el código actual), `mensaje`
  en **lenguaje natural** (que describe el hecho sin dictar la respuesta ni filtrar detalles
  técnicos) y `datos` (la carga por-capacidad). Así el asistente relata cada situación desde el
  `mensaje`, sin que el prompt enumere códigos.
- **Normalización determinista en la tool** (Principio VII): los flags tri-estado de tarjeta se
  presentan al LLM ya resueltos como `"habilitada" | "deshabilitada" | "no disponible"`; un ausente
  es ausente explícito.
- **Descripciones autodescriptivas** (Principio II): cada tool documenta qué devuelve y de quién,
  cuándo usarla, cada parámetro con tipo/rango/default (p. ej. `anio`/`mes`, `numero` selector) y
  los estados que puede devolver.
- **Evals obligatorias** (Principio IX): se crea el harness de regresión con casos estructurales
  (offline) y de comportamiento (LLM, condicionados a `ANTHROPIC_API_KEY`), incluyendo los casos
  que la constitución exige siempre.
- **Verificación automática**: tests estructurales para los Principios I, III, VII, X y XI.

Enfoque técnico: cambio **transversal** sobre la cadena existente (prompt + 4 tools del agente + 4
handlers MCP + sus modelos de respuesta + clientes HTTP). **No** se añaden tools, targets, ni se
tocan `gateway/agentgateway/config.yaml` ni `docker-compose.yml`. No se integra tokenización: las
brechas **SEC-001/003/004** (datos en claro) y **SEC-002** (tramo gateway→MCP) siguen abiertas y
**heredadas**; 006 no las amplía ni las cierra.

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos `src.`, raíz en `PYTHONPATH`).

**Primary Dependencies**: LangChain 1.x (`create_agent`), `langchain-anthropic` (`ChatAnthropic`,
`claude-opus-4-8`), `mcp` 2.x (`MCPServer`, `streamable_http_client` + `ClientSession`), `pydantic`,
`pyjwt`, `httpx`. Sin dependencias nuevas.

**Storage**: N/A (core en memoria `*Fake` en prueba; `*Http` por red privada en real).

**Testing**: `pytest` con dobles (`CoreCuentasFake`/`CoreTarjetasFake`, `McpClientFake`) y emisor de
JWT de prueba en `tests/conftest.py`; sin red. Las evals estructurales corren offline; las de
comportamiento requieren `ANTHROPIC_API_KEY` y se marcan/condicionan (no bloquean `pytest -q`).

**Target Platform**: Servicios Python en Docker Compose (agente + MCPs + agentgateway).

**Project Type**: Agente conversacional multi-servicio (single repo, módulo = carpeta bajo `src/`).

**Performance Goals**: N/A (interacción conversacional; sin SLA numérico en esta iteración).

**Constraints**: Entorno y datos **de prueba** (coherente con SEC-001/003/004 abiertas). Sin
regresión observable en las capacidades 001–005. El `mensaje` NO dicta la respuesta ni expone
detalles técnicos del origen.

**Scale/Scope**: 1 system prompt reescrito, 4 tools del agente (descripción + shape de salida), 4
handlers MCP (migración a `{estado, mensaje, datos}` + `mensaje`), 4 modelos de respuesta, 2
clientes HTTP, normalización de flags (VII), 1 harness de evals, 5 tests estructurales (I/III/VII/
X/XI).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. System prompt mínimo** — **PASS (esta feature lo cierra)**. El prompt queda con identidad,
  tono, alcance y políticas transversales; **0 nombres de tool, 0 parámetros, 0 códigos de estado**.
  Test estructural lo fija. Cierra la desviación vigente en `main`.
- **II. Tools autodescriptivas** — **PASS (reforzado)**. Las descripciones absorben qué devuelve y
  de quién, cuándo usarla, parámetros con tipo/rango/default y estados posibles.
- **III. Resultados autodescriptivos** — **PASS en forma; gap de contenido heredado**. Se adopta la
  forma `{estado, mensaje, datos}`, `mensaje` natural y sin detalles técnicos del origen (nuevo en
  006). El sub-requisito "`datos` solo mostrable/minimizado" **sigue** con el gap heredado
  **SEC-001/003/004** (identificadores en claro, sin tokenización): 006 no lo cierra. Ver Complexity
  Tracking.
- **IV. Identidad desde la sesión** — **PASS**. Sin cambios: la identidad (JWT) viene del contexto
  seguro; ninguna tool recibe identidad de cliente como argumento.
- **V. Controles fuera del modelo** — **PASS (reforzado)**. Al mover lógica del prompt a tools y
  resultados, los controles quedan aún más en código; el prompt solo explica límites con cortesía.
- **VI. Datos no confiables** — **PASS**. La glosa (y todo texto del origen/mensaje) se trata como
  dato; política transversal en el prompt + **eval de inyección** obligatoria.
- **VII. Normalización determinista** — **PASS (esta feature lo cierra)**. La tool entrega los flags
  ya resueltos (`habilitada|deshabilitada|no disponible`); el ausente es ausente explícito.
- **VIII. Operaciones con efecto** — **PASS (N/A)**. Todo es solo lectura; el prompt reafirma el
  límite (operaciones fuera de alcance). No hay tools de escritura.
- **IX. Evals obligatorias** — **PASS (esta feature lo establece)**. Harness con los casos
  obligatorios (periodos relativos, datos ausentes, glosa inyectada, datos de tercero, falla de
  origen) + un caso por escenario de aceptación.
- **X. Frontera de confianza del Gateway** — **PASS; SEC-002 heredada**. 006 no cambia gateway,
  targets ni compose; el core/tokenización no se exponen. Hereda SEC-002 (tramo gateway→MCP por
  aislamiento de red, ya aceptada). Test estructural fija "servicios internos no publicados".
- **XI. Auditoría sin PII** — **PASS**. La auditoría ya es neutra y hashea el `sub`; 006 añade un
  test estructural que lo fija y no cambia los campos.

**Veredicto del gate**: **procede**. No se abre ninguna brecha nueva. Los únicos puntos abiertos son
**heredados y ya aceptados**: el contenido en claro de `datos` (SEC-001/003/004, dentro del
Principio III) y el tramo gateway→MCP (SEC-002, dentro del Principio X). Ver Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/006-asistente-base/
├── plan.md              # Este archivo
├── research.md          # Fase 0: decisiones + threat model (inyección, regresión, fuga técnica)
├── data-model.md        # Fase 1: forma {estado, mensaje, datos}, catálogo de políticas, caso de eval
├── quickstart.md        # Fase 1: guía de validación (tests estructurales + evals + REPL manual)
├── contracts/           # Fase 1: invariantes verificables
│   ├── system-prompt.md             # INV-SP*: prompt mínimo y transversal
│   ├── resultados-y-tools.md        # INV-R*/INV-D*: {estado, mensaje, datos}, descripciones, flags (II/III/VII)
│   └── evals.md                     # INV-EV*: harness, casos obligatorios, puerta de integración (IX)
└── tasks.md             # (lo genera /speckit-tasks)
```

### Source Code (repository root)

Cambios **transversales** sobre archivos existentes; el único artefacto nuevo relevante es el harness
de evals:

```text
src/
├── agent/
│   ├── prompts/
│   │   ├── system_prompt.md          # NUEVO: texto del prompt como artefacto versionado (ver research D1)
│   │   └── system_prompt.py          # carga el .md; el SYSTEM_PROMPT queda mínimo (I)
│   └── tools/
│       ├── consultar_cuentas.py          # descripción enriquecida (II); salida {estado, mensaje, datos}
│       ├── consultar_tarjetas.py         # + normalización de flags (VII); descripción (II)
│       ├── consultar_movimientos_cuenta.py   # descripción (II: numero/anio/mes); salida (III)
│       └── consultar_movimientos_tarjeta.py  # espejo
├── shared/
│   └── resultado.py                  # NUEVO (opcional): helper de forma {estado, mensaje, datos} reutilizable
├── mcp_cuentas/
│   └── handlers/
│       ├── consultar_cuentas.py      # RespuestaConsulta → {estado, mensaje, datos}; mensaje natural
│       └── consultar_movimientos.py  # idem
└── mcp_tarjetas/
    └── handlers/
        ├── consultar_tarjetas.py     # idem + flags normalizados (VII)
        └── consultar_movimientos.py  # idem

tests/
├── contract/        # actualizar asserts al nuevo shape {estado, mensaje, datos}
├── integration/     # actualizar asserts; sin regresión 001–005
└── evals/           # NUEVO
    ├── estructurales/    # offline: principio_i, principio_iii, principio_vii, principio_x, principio_xi
    └── comportamiento/   # LLM (skip si no hay ANTHROPIC_API_KEY): 7 escenarios + casos obligatorios
```

**Structure Decision**: se mantiene "un módulo = una carpeta bajo `src/`". El prompt pasa a ser un
**artefacto de texto versionado** (`system_prompt.md`) cargado por el módulo (Principio I y "el
system prompt es un artefacto versionado, no un string dentro del código"). La forma
`{estado, mensaje, datos}` se centraliza en un helper transversal reutilizable (`shared/resultado.py`)
para no duplicarla por capacidad. Las evals viven bajo `tests/evals/` para que las estructurales las
recoja `pytest -q`; las de comportamiento se condicionan a la credencial.

## Complexity Tracking

| Violación / punto abierto | Por qué (heredado, no nuevo) | Alternativa más simple y por qué se rechaza |
|---------------------------|------------------------------|---------------------------------------------|
| Principio III, sub-requisito "`datos` minimizado" en FAIL | Heredado de **SEC-001/003/004**: identificadores en claro, sin tokenización. 006 adopta la *forma* y el `mensaje` pero no integra tokenización (fuera de alcance acordado) | Integrar tokenización ahora — fuera del alcance del incremento; se difiere al módulo que cierre SEC-001/003/004 |
| Principio X parcial (SEC-002) | Heredado: el tramo gateway→MCP se apoya en aislamiento de red, sin token de aplicación | Añadir mTLS/token entre gateway y MCP ahora — fuera de alcance de 006 (no toca el gateway); se difiere |
| Migración transversal del shape de resultado (4 capacidades a la vez) | Los Principios I/III/VII están **acoplados**: un prompt mínimo exige resultados con `mensaje` natural y flags normalizados, o el comportamiento regresa | Recortar solo el prompt dejando los resultados como están — regresa el comportamiento (el asistente no sabría relatar situaciones); rechazada en la decisión de alcance |

## Fase final — mantenimiento

Como **último paso** de la implementación, actualizar `CLAUDE.md` con las decisiones y convenciones
transversales nuevas de esta feature (una línea por decisión, con referencia `[006]`), incluyendo
solo lo relevante para futuras features. Candidatas (confirmar al implementar): (a) **forma única de
resultado `{estado, mensaje, datos}`** con `mensaje` natural y sin detalles técnicos, centralizada en
`shared/resultado.py` y reutilizable por todo MCP/tool nuevo; (b) **system prompt mínimo y
transversal** como artefacto de texto versionado (`system_prompt.md`) que NO nombra tools, parámetros
ni códigos — agregar capacidades no lo modifica; (c) la **normalización determinista** vive en la
tool (flags `habilitada|deshabilitada|no disponible`); (d) **harness de evals** en `tests/evals/`
(estructurales offline + comportamiento condicionado a credencial) como puerta de integración ante
cambios de prompt/descripción/resultado. Actualizar también `WARNING.MD`: el nuevo mapeo de SEC a los
Principios III (SEC-001/003/004) y X (SEC-002), y la referencia de versión a v1.1.0.
