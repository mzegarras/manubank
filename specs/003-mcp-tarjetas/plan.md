# Implementation Plan: Consulta de Tarjetas (MCP de Tarjetas)

**Branch**: `003-mcp-tarjetas` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/003-mcp-tarjetas/spec.md`

> ⚠️ **AVISO DE SEGURIDAD (gap deliberado)**: Esta iteración del MCP de Tarjetas **NO usa el
> servicio de tokenización**; devuelve los datos **en claro** (incluido el número de tarjeta /
> PAN completo), por lo que llegan al contexto de Claude. Esto **incumple el Principio II** de
> la constitución y el **FR-007** de la spec. Se acepta de forma explícita y temporal.
> **Registrado como SEC-003 en [`WARNING.MD`](../../docs/WARNING.MD)** (bitácora central de brechas).
> Coherente con el objetivo de **identificar brechas de seguridad**; remediación planificada:
> integrar el servicio de tokenización en un módulo posterior (misma remediación que SEC-001).
> Los dos flags (compras por internet / en el extranjero) **no** son identificadores sensibles.

## Summary

Tercer módulo del agente bancario: un cliente autenticado consulta sus **tarjetas** conversando
con el agente (LangChain + Claude), que gana una segunda tool `consultar_tarjetas`. La tool
invoca, **a través del mismo MCP Gateway (agentgateway)**, a un **nuevo MCP de Tarjetas**
(`src/mcp_tarjetas/`), que obtiene las tarjetas del cliente del core usando el JWT del usuario
(pertenencia aguas arriba) y devuelve, por cada tarjeta, su resumen más el estado de dos flags
de control de uso: **compras por internet** y **compras en el extranjero** (habilitado /
deshabilitado / no disponible). Esta feature **ejercita y valida** la invariante de
extensibilidad del gateway introducida en 002 (FR-010: añadir una capacidad publicándola tras el
gateway sin que el agente conozca la dirección interna del MCP). **En esta iteración los datos
viajan en claro** (gap SEC-003). Alcance: **solo lectura**; no se activan/desactivan flags.

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos con prefijo `src.`).

**Primary Dependencies**: LangChain 1.x (`create_agent`, `StructuredTool`); `langchain-anthropic`
+ Claude; MCP `mcp` 2.x (`MCPServer`, `streamable_http_client` + `ClientSession`); `pydantic`;
`httpx`; `pyjwt`. **Fuera de alcance de esta iteración**: servicio de tokenización.

**Storage**: N/A. El agente y el MCP son sin estado de negocio; las tarjetas provienen del core
(fuente de verdad). En pruebas se usa un core en memoria (`CoreTarjetasFake`).

**Testing**: pytest (unit, contract, integration) con dobles (`CoreTarjetasFake`,
`McpTarjetasClientFake`) y emisor de JWT de prueba; no requiere Claude ni red.

**Target Platform**: Servicios backend en Linux vía Docker Compose. El MCP de Tarjetas se suma
como **segundo target** del agentgateway, en la red interna, sin puerto de host.

**Project Type**: Servicio backend agéntico (agente LangChain + servidor MCP), integrado vía MCP
Gateway. Reutiliza `src/shared` (seguridad, auditoría, config).

**Performance Goals**: p95 de la llamada a `consultar_tarjetas` (gateway → MCP → core,
excluyendo la generación del LLM) < 2 s en condiciones normales.

**Constraints** (constitución, con la excepción aceptada de esta iteración):
- La tool solo devuelve tarjetas del cliente autenticado (pertenencia aguas arriba). **[VIGENTE]**
- El agente llega al MCP de Tarjetas solo vía MCP Gateway. **[VIGENTE]**
- Toda consulta genera traza de auditoría sin datos sensibles en claro. **[VIGENTE]**
- Ningún dato sensible en claro en el contexto del LLM. **[SUSPENDIDO — gap SEC-003]**: el
  número de tarjeta viene en claro por decisión explícita; se remedia con tokenización después.

**Scale/Scope**: Un módulo / una tool nueva, solo lectura, español por defecto. Volumen de piloto.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Evaluado contra `.specify/memory/constitution.md` v1.0.0.

| Principio | Gate para este módulo | Estado |
|-----------|-----------------------|--------|
| I. Seguridad por Diseño | Existe análisis de amenazas (research.md §Threat Model); la brecha se registra y acepta explícitamente, con remediación planificada. | PASS (con gap registrado) |
| II. No Exposición de Datos Sensibles al LLM | La tool devuelve el número de tarjeta (PAN) y datos en claro, que llegan a Claude. Los flags no son sensibles. | **FAIL — gap SEC-003 aceptado** |
| III. Autorización y Pertenencia Explícitas | El MCP de Tarjetas obtiene las tarjetas del core con el JWT del usuario; nunca por datos del mensaje. | PASS |
| IV. MCP Gateway como Frontera de Confianza | El agente llega al MCP de Tarjetas solo vía gateway (nuevo target); el core y la tokenización no se publican. | PASS |
| V. Entrega Modular Incremental y Auditable | Alcance de un módulo / una tool, solo lectura; auditoría estructurada sin PII (FR-013); brecha abierta aceptada explícitamente. | PASS |

**Resultado**: GATE NO LIMPIO. Violación conocida del Principio II, aceptada de forma explícita
y registrada como **SEC-003 en [`WARNING.MD`](../../docs/WARNING.MD)** (resumen en Complexity
Tracking). Misma situación de gobierno que **SEC-GATE-001** de 001 (gate no limpio por una brecha
de datos en claro aceptada). No se procede como si fuera seguro: la brecha es visible, rastreada
y con remediación comprometida, bajo el mecanismo de aceptación explícita de los Principios I y V.
Decisión del usuario; requiere confirmación consciente.

## Project Structure

### Documentation (this feature)

```text
specs/003-mcp-tarjetas/
├── plan.md              # Este archivo (/speckit-plan)
├── research.md          # Fase 0 (/speckit-plan)
├── data-model.md        # Fase 1 (/speckit-plan)
├── quickstart.md        # Fase 1 (/speckit-plan)
├── contracts/           # Fase 1 (/speckit-plan)
│   ├── agent-tool.consultar_tarjetas.md
│   └── mcp-tarjetas.consultar_tarjetas.md
└── tasks.md             # Fase 2 (/speckit-tasks - NO creado por /speckit-plan)
```

### Source Code (repository root)

```text
src/
├── agent/                         # Agente conversacional (LangChain + Claude)
│   ├── app.py                     # [MODIF] registra AMBAS tools (cuentas + tarjetas)
│   ├── prompts/
│   │   └── system_prompt.py       # [MODIF] amplía alcance: ahora también tarjetas y flags
│   ├── clients/
│   │   └── mcp_tarjetas_http.py   # [NUEVO] cliente del MCP de Tarjetas vía gateway
│   └── tools/
│       └── consultar_tarjetas.py  # [NUEVO] segunda tool; cliente MCP (no toca el core)
│
├── mcp_tarjetas/                  # [NUEVO] Servidor MCP de Tarjetas (2.º target del gateway)
│   ├── server.py                  # Publica consultar_tarjetas_tool (streamable-http)
│   ├── models.py                  # Tarjeta (interna) / ResumenTarjeta (expuesta, EN CLARO)
│   ├── handlers/
│   │   └── consultar_tarjetas.py  # Orden fijo: validar JWT → core → ResumenTarjeta[] → auditar
│   ├── clients/
│   │   └── core_tarjetas.py       # CoreTarjetasHttp + CoreTarjetasFake (usa JWT del usuario)
│   └── docker/
│       └── Dockerfile             # build context = raíz (comparte src/shared y pyproject)
│
└── shared/
    └── auditoria.py               # [MODIF] auditoría neutra de capacidad (ver research D3)

tests/
├── contract/
│   ├── test_agent_tool_consultar_tarjetas.py    # [NUEVO] INV-T* de la tool
│   └── test_mcp_tarjetas_consultar_tarjetas.py  # [NUEVO] INV-MT* del MCP
├── integration/
│   ├── test_consulta_tarjetas.py                # [NUEVO] E1–E3 (flujo con dobles)
│   └── test_sec003_datos_en_claro.py            # [NUEVO] reproduce SEC-003 (xfail objetivo)
└── unit/
    └── test_tarjetas.py                         # [NUEVO] models/handler/flags

gateway/
├── agentgateway/config.yaml       # [MODIF] añade target `mcp-tarjetas` (2.º target)
└── registro-mcp-tarjetas.md       # [NUEVO] documenta el registro del MCP de Tarjetas

docker-compose.yml                 # [MODIF] servicio mcp-tarjetas en manubank-interna, sin puerto
tests/conftest.py                  # [MODIF] fixtures: core_demo_tarjetas, McpTarjetasClientFake
```

**Structure Decision**: Se replica la separación de tres piezas que refleja la frontera de
confianza (`src/agent/` = lo que ve el LLM; `src/mcp_tarjetas/` = único componente que habla con
el core de tarjetas; `src/shared/` = seguridad y auditoría). El nuevo MCP se publica como
**segundo target** del mismo agentgateway, demostrando la extensibilidad de 002 (FR-010). El
cliente del agente y la tool se añaden en paralelo a los de cuentas (una capacidad = una tool =
un cliente), sin rediseñar el agente. El hueco de la tokenización se reintroducirá al remediar
SEC-003 (junto con SEC-001).

## Complexity Tracking

> Se registra la violación de la constitución aceptada en esta iteración.

| Violación | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| **SEC-003** — Datos de tarjeta en claro hacia el LLM (incumple Principio II / FR-007): el MCP devuelve el número de tarjeta (PAN) completo y demás datos sin tokenizar ni enmascarar. | Decisión explícita del usuario para avanzar "de a pocos": validar primero el flujo agente → Gateway → MCP de Tarjetas → core y el reporte de flags, antes de montar la tokenización. | La alternativa segura (tokenizar/enmascarar ya) es la correcta y es justamente la remediación planificada; se pospone por decisión de alcance, no porque sea inviable. La brecha queda registrada, acotada a entorno de prueba y con remediación comprometida. |

**Registro de brecha SEC-003**: La ficha completa (severidad, componentes, estado, condición de
uso, remediación y detección) vive en la bitácora central [`WARNING.MD`](../../docs/WARNING.MD). Aquí
se resume: severidad Alta, estado Aceptada (temporal), uso solo en entorno de prueba
(`MANUBANK_CORE_FAKE=true`), remediación vía servicio de tokenización en módulo posterior. Los
flags de compras por internet / en el extranjero **no** son sensibles y se exponen sin brecha.

## Phase 0 — Outline & Research

Ver [research.md](./research.md): decisiones D1–D6 y el **Threat Model** (Principio I). No quedan
marcadores NEEDS CLARIFICATION.

## Phase 1 — Design & Contracts

- [data-model.md](./data-model.md): entidades `Tarjeta` (interna), `ResumenTarjeta` (expuesta,
  en claro por SEC-003) con los dos flags, y la auditoría neutra de capacidad.
- [contracts/agent-tool.consultar_tarjetas.md](./contracts/agent-tool.consultar_tarjetas.md) e
  [contracts/mcp-tarjetas.consultar_tarjetas.md](./contracts/mcp-tarjetas.consultar_tarjetas.md):
  invariantes verificables `INV-T*` (tool) e `INV-MT*` (MCP).
- [quickstart.md](./quickstart.md): escenarios E1–E7 de validación end-to-end.

### Re-evaluación del Constitution Check (post-diseño)

El diseño no cambia el veredicto: II permanece **FAIL (SEC-003 aceptado)**; I, III, IV y V en
PASS. El diseño mantiene pertenencia por JWT aguas arriba (III), el gateway como única vía (IV)
y auditoría sin PII (V), y deja el hueco de tokenización explícito para la remediación.

### Paso de mantenimiento (último de la fase final)

Actualizar `CLAUDE.md` con las decisiones de diseño y convenciones nuevas de esta feature, una
línea por decisión, con referencia a la spec (p. ej. "[003] ..."). Incluir solo información
**transversal y relevante** para futuras features (p. ej. patrón "un MCP = un target del
gateway", auditoría neutra de capacidad, reporte de flags con tri-estado). No añadir entradas por
añadir.
