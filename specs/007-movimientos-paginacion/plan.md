# Implementation Plan: Paginación (10 más recientes) y confirmación de periodo en movimientos

**Branch**: `007-movimientos-paginacion` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/007-movimientos-paginacion/spec.md`

## Summary

Delta **aditivo** sobre la consulta de movimientos ya publicada (`004`/`005`). Dos comportamientos
nuevos, ambos de usabilidad (no de autorización):

1. **Paginación determinista**: ante un periodo con **más de 10** movimientos, se devuelven los **10
   más recientes** y se señala que **hay más**; el cliente puede pedir **el resto** y la consulta
   continúa en el mismo periodo/producto mediante un desplazamiento (`desde`).
2. **Confirmación de periodo**: cuando el cliente no indica mes y se asume el **mes actual**, el
   resultado marca el periodo como **asumido** para que el agente lo confirme explícitamente.

Enfoque técnico: la **selección y el orden de "los 10 más recientes" se resuelven en el MCP**
(determinista, Principio VII), no en el modelo (FR-003). El handler ordena por fecha/hora
descendente (orden estable), calcula el **total** del periodo y recorta la **página** `[desde,
desde+10)` con un helper transversal nuevo `src/shared/paginacion.py`. Las tools ganan un parámetro
**`desde`** (selector de continuación, nunca identidad) y exponen en `datos` los campos no sensibles
`total`, `hay_mas`, `periodo` y `periodo_asumido`. La forma `{estado, mensaje, datos}` (Principio
III) y la cadena existente (tool → cliente HTTP por-MCP → gateway → MCP → handler → core) se
conservan: **no** se añaden targets ni se tocan `gateway/agentgateway/config.yaml` ni
`docker-compose.yml` (patrón "capacidad = operación en un MCP ya publicado", [004]).

Toda la guía de comportamiento nuevo (ofrecer el resto, confirmar el mes) vive en la **descripción
de las tools** (Principio II); el **system prompt no cambia** (Principio I).

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos `src.`, raíz en `PYTHONPATH`).

**Primary Dependencies**: LangChain 1.x (`create_agent`, `StructuredTool`), `langchain-anthropic`
(`ChatAnthropic`, `claude-opus-4-8`), `mcp` 2.x (`MCPServer`, `streamable_http_client` +
`ClientSession`), `pydantic`, `pyjwt`, `httpx`. **Sin dependencias nuevas.**

**Storage**: N/A (core en memoria `*Fake` en prueba; `*Http` por red privada en real).

**Testing**: `pytest` con dobles (`CoreCuentasFake`/`CoreTarjetasFake`, `McpClientFake`) y emisor de
JWT de prueba en `tests/conftest.py`; reloj inyectado (`ahora`). Evals estructurales offline +
comportamiento condicionado a `ANTHROPIC_API_KEY`. `MANUBANK_CORE_FAKE=true`.

**Target Platform**: Servicios Python en Docker Compose (agente + MCPs + agentgateway).

**Project Type**: Agente conversacional multi-servicio (single repo, módulo = carpeta bajo `src/`).

**Performance Goals**: N/A (interacción conversacional; no hay SLA numérico en esta iteración).

**Constraints**: Entorno y datos **de prueba** (SEC-004 abierta/heredada). El límite de 10 y el orden
por recencia son **deterministas en código**, nunca a criterio del modelo (Principio VII / FR-003).
`desde` NO es identidad ni prueba de pertenencia; la pertenencia (`005`) se revalida en cada llamada.

**Scale/Scope**: 2 tools modificadas, 2 clientes HTTP, 2 servidores MCP, 2 handlers, 1 helper
compartido nuevo, datos demo ampliados en 2 core fakes. Sin estado персistente de paginación.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.* (Constitución v1.1.0.)

- **I. System prompt mínimo** — **PASS**. No se toca el prompt; la guía de "ofrecer el resto" y
  "confirmar el mes" va en la descripción de cada tool. El eval del Principio I sigue verde.
- **II. Tools autodescriptivas** — **PASS (reforzado)**. Se documenta el nuevo parámetro `desde` y el
  comportamiento de paginación/confirmación en la descripción y el schema de ambas tools.
- **III. Resultados autodescriptivos** — **PASS**. Se mantiene `{estado, mensaje, datos}`; los campos
  nuevos (`total`, `hay_mas`, `periodo_asumido`) son **mostrables** y no sensibles; no se añade ningún
  `estado` nuevo (`ok`/`sin_movimientos` bastan).
- **IV. Identidad desde la sesión** — **PASS**. `desde` es un entero de continuación, no identidad; el
  JWT sigue viniendo del contexto seguro. El schema no declara parámetros de identidad de cliente.
- **V. Controles fuera del modelo** — **PASS**. El recorte a 10 y el orden por recencia se garantizan
  en código (handler + helper), no en el prompt (FR-003 / Principio VII).
- **VI. Datos no confiables** — **PASS**. La glosa de los movimientos de "más" sigue siendo dato
  delimitado, nunca instrucción (TM9/SEC-004).
- **VII. Normalización determinista** — **PASS (eje de la feature)**. "Los 10 más recientes" es un
  mapeo determinista resuelto en la tool/MCP; el modelo no decide qué se omite.
- **VIII. Operaciones con efecto** — **PASS**. Solo lectura; sin cambios de estado.
- **IX. Evals obligatorias** — **PASS (se activa)**. Cambian descripciones de tools ⇒ debe pasar el
  set de regresión y añadir casos (>10 con oferta, continuación, confirmación de periodo), manteniendo
  los obligatorios (periodos relativos, datos ausentes, glosa inyectada, tercero, falla de origen).
- **X. Frontera de confianza del Gateway** — **PASS**. Cambio aditivo sobre operaciones ya publicadas;
  sin nuevos targets ni cambios en gateway/compose; core y tokenización no se exponen. SEC-002
  heredada.
- **XI. Auditoría sin PII** — **PASS**. Se audita cada consulta y cada **continuación** (`desde>0`) de
  forma neutra (hash del `sub`, `num_items`, `periodo`); sin número de producto ni glosa.

**Veredicto del gate**: procede. Único caveat: **SEC-004 sigue abierta y heredada** (datos de
movimientos en claro hacia el LLM); esta feature **no** la cierra —su alcance es usabilidad, no
tokenización— y solo **reduce** el volumen por respuesta. Ver Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/007-movimientos-paginacion/
├── plan.md              # Este archivo
├── research.md          # Fase 0: decisiones + threat model del delta
├── data-model.md        # Fase 1: campos/estados nuevos y el helper de paginación
├── quickstart.md        # Fase 1: guía de validación
├── contracts/           # Fase 1: contratos e invariantes
│   ├── agent-tools.movimientos-paginacion.md
│   └── mcp.movimientos-paginacion.md
├── checklists/
│   └── requirements.md
└── tasks.md             # (lo genera /speckit-tasks)
```

### Source Code (repository root)

Cambios **aditivos** sobre archivos existentes; un único archivo nuevo (helper compartido):

```text
src/
├── shared/
│   └── paginacion.py                  # NUEVO: TAMANO_PAGINA=10 y paginar() determinista (reutilizable)
├── agent/
│   ├── tools/
│   │   ├── consultar_movimientos_cuenta.py    # + parámetro `desde`; descripción (oferta + confirmación)
│   │   └── consultar_movimientos_tarjeta.py   # espejo
│   └── clients/
│       ├── mcp_cuentas_http.py        # + `desde` en consultar_movimientos_cuenta
│       └── mcp_tarjetas_http.py       # + `desde` en consultar_movimientos_tarjeta
├── mcp_cuentas/
│   ├── server.py                      # + `desde`; dict de salida con total/hay_mas/periodo_asumido
│   ├── handlers/consultar_movimientos.py   # orden por recencia + paginar + periodo_asumido; num_items=total
│   └── clients/core_cuentas.py        # datos demo: +12 movimientos del mes actual para cli-001 (cuenta)
└── mcp_tarjetas/
    ├── server.py                      # espejo
    ├── handlers/consultar_movimientos.py   # espejo
    └── clients/core_tarjetas.py       # datos demo: +12 consumos del mes actual para cli-001 (tarjeta)

tests/
├── unit/test_paginacion.py            # helper paginar(): recorte, total, hay_mas, clamp, estabilidad
├── integration/test_movimientos_paginacion.py  # >10⇒10+hay_mas; =10; <10; desde=10 sin solape; periodo_asumido; auditoría
└── evals/
    ├── comportamiento/test_us8_paginacion.py    # (requiere ANTHROPIC_API_KEY) ofrece el resto + confirma el mes
    └── estructurales/test_cobertura_evals.py    # ampliar cobertura si enumera escenarios obligatorios
```

**Structure Decision**: Se mantiene "un módulo = una carpeta bajo `src/`" y el patrón [004]
(capacidad/variación = operación en MCP existente, sin topología nueva). El único archivo nuevo es
`src/shared/paginacion.py` (determinismo transversal, reutilizable por futuros módulos), coherente con
cómo `005` añadió `src/shared/identificadores.py`. Todo lo demás es modificación aditiva de la cadena
de `004`/`005`.

## Complexity Tracking

| Violación | Por qué es necesaria | Alternativa más simple y por qué se rechaza |
|-----------|----------------------|---------------------------------------------|
| SEC-004 permanece en FAIL (datos de movimientos en claro hacia el LLM) | Esta feature es de usabilidad (paginación/confirmación), no de tokenización; cerrarla excede su alcance acordado | Integrar tokenización/enmascarado ahora — se difiere al módulo que cierre SEC-001/003/004; se deja nota explícita en la spec y en WARNING.MD (sin brecha nueva) |
| Nuevo parámetro `desde` como entrada del LLM | La continuación ("ver el resto") requiere un desplazamiento stateless, determinista y testeable | Devolver TODOS los movimientos y que el modelo muestre 10 — viola Principio VII/FR-003 (el modelo decidiría el recorte) y no reduce la exposición al LLM |

## Fase final — mantenimiento

Como último paso de la implementación, actualizar `CLAUDE.md` con las decisiones transversales nuevas
(una línea por decisión, referencia `[007]`), solo lo relevante para futuras features. Candidatas
(confirmar al implementar): la **paginación determinista** de listados (orden por recencia estable +
recorte en el MCP, nunca en el modelo — Principio VII); el helper `shared/paginacion.py`
(`TAMANO_PAGINA`, `paginar()`); el patrón **`periodo_asumido`** para que el agente confirme el periodo
por defecto; y que `desde` es un **selector de continuación**, no identidad. Confirmar también que
**SEC-004 sigue abierta** (nota en `WARNING.MD`: la paginación reduce volumen, no cierra la brecha).
