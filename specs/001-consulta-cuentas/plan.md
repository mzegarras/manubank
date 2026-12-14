# Implementation Plan: Consulta de Cuentas (Agente Bancario)

**Branch**: `001-consulta-cuentas` | **Date**: 2026-11-28 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-consulta-cuentas/spec.md`

> ⚠️ **AVISO DE SEGURIDAD (gap deliberado)**: Esta revisión del plan **NO usa el servicio de
> tokenización**; el MCP de Cuentas devuelve los datos **en claro** (incluido el número de
> cuenta completo), por lo que llegan al contexto de Claude. Esto **incumple el Principio II**
> de la constitución y el **FR-005** de la spec. Se acepta de forma explícita y temporal.
> **Registrado como SEC-001 en [`WARNING.MD`](../../docs/WARNING.MD)** (bitácora central de brechas
> del proyecto). Coherente con el objetivo de **identificar brechas de seguridad**; remediación
> planificada: módulo de tokenización posterior.

## Summary

Primer módulo del agente bancario: un cliente autenticado consulta sus cuentas conversando
con un agente de tono amable y servicial, construido con **LangChain** (orquestación, una
única tool `consultar_cuentas`) y **Claude** (LLM). La tool invoca, a través del **MCP
Gateway**, al **MCP de Cuentas**, que obtiene las cuentas del cliente del core bancario usando
el JWT del usuario (pertenencia aguas arriba). **En esta iteración los datos viajan en claro**:
no se integra el servicio de tokenización y el resumen devuelto incluye el número de cuenta
real. La pertenencia (Principio III) y la frontera del Gateway (Principio IV) se mantienen; la
no exposición de PII al LLM (Principio II) queda como brecha aceptada y registrada.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: LangChain (orquestación del agente y definición de tools);
`langchain-anthropic` + API de Claude (LLM); cliente MCP (conexión del agente al MCP Gateway);
cliente HTTP hacia el core bancario / API de cuentas. **Fuera de alcance de esta iteración**:
servicio de tokenización.

**Storage**: N/A para esta feature. El agente es sin estado de negocio; las cuentas provienen
del core (fuente de verdad).

**Testing**: pytest (unit, contract, integration); evaluación cualitativa del tono con un
conjunto de conversaciones de prueba.

**Target Platform**: Servicio backend en Linux (agente + MCP de Cuentas como servicios).

**Project Type**: Servicio backend agéntico (agente LangChain + servidor MCP), integrado vía
MCP Gateway.

**Performance Goals**: p95 de la llamada a la tool `consultar_cuentas` (gateway → MCP → core,
excluyendo la generación del LLM) < 2 s en condiciones normales.

**Constraints** (derivadas de la constitución, con la excepción aceptada de esta iteración):
- La tool solo devuelve cuentas del cliente autenticado (pertenencia verificada aguas arriba).
  **[VIGENTE]**
- El agente llega al MCP solo vía MCP Gateway. **[VIGENTE]**
- Toda consulta genera traza de auditoría sin datos sensibles en claro. **[VIGENTE]**
- Ningún dato sensible en claro en el contexto del LLM. **[SUSPENDIDO esta iteración — gap
  SEC-001]**: los datos vienen en claro por decisión explícita; se remedia con tokenización
  en un módulo posterior.

**Scale/Scope**: MVP de un módulo / una tool, solo lectura. Español por defecto. Volumen de
piloto.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Evaluado contra `.specify/memory/constitution.md` v1.0.0.

| Principio | Gate para este módulo | Estado |
|-----------|-----------------------|--------|
| I. Seguridad por Diseño | Existe análisis de amenazas (research.md §Threat Model) y la brecha se registra y acepta explícitamente, con remediación planificada. | PASS (con gap registrado) |
| II. No Exposición de Datos Sensibles al LLM | La tool devuelve el número de cuenta y datos en claro, que llegan a Claude. | **FAIL — gap SEC-001 aceptado** |
| III. Autorización y Pertenencia Explícitas | El MCP obtiene cuentas del core con el JWT del usuario; nunca por datos del mensaje. | PASS |
| IV. MCP Gateway como Frontera de Confianza | El agente llega al MCP de Cuentas solo vía MCP Gateway. (El servicio de tokenización no participa en esta iteración.) | PASS |
| V. Entrega Modular Incremental y Auditable | Alcance de un módulo / una tool, solo lectura; auditoría estructurada sin PII (FR-010); la brecha abierta queda aceptada de forma explícita. | PASS |

**Resultado**: GATE NO LIMPIO. Hay una violación conocida del Principio II, aceptada de forma
explícita y registrada como **SEC-001 en [`WARNING.MD`](../../docs/WARNING.MD)** (más resumen en
Complexity Tracking). El gate no limpio se anota además como **SEC-GATE-001** en `WARNING.MD`.
No se procede como si fuera seguro: la brecha es visible, rastreada y con remediación
comprometida. Consistente con el objetivo del proyecto (identificar brechas) y con el mecanismo
de aceptación explícita de los Principios I y V. Decisión del usuario; requiere confirmación
consciente.

## Project Structure

### Documentation (this feature)

```text
specs/001-consulta-cuentas/
├── plan.md              # Este archivo (/speckit-plan)
├── research.md          # Fase 0 (/speckit-plan)
├── data-model.md        # Fase 1 (/speckit-plan)
├── quickstart.md        # Fase 1 (/speckit-plan)
├── contracts/           # Fase 1 (/speckit-plan)
│   ├── agent-tool.consultar_cuentas.md
│   └── mcp-cuentas.consultar_cuentas.md
└── tasks.md             # Fase 2 (/speckit-tasks - NO creado por /speckit-plan)
```

### Source Code (repository root)

```text
src/
├── agent/                       # Agente conversacional (LangChain + Claude)
│   ├── app.py                   # Punto de entrada del agente / runtime de conversación
│   ├── prompts/
│   │   └── system_prompt.py     # Persona: tono amable y servicial, límites de alcance
│   └── tools/
│       └── consultar_cuentas.py # Única tool; cliente MCP vía MCP Gateway (no toca el core)
│
├── mcp_cuentas/                 # Servidor MCP de Cuentas (publicado en el MCP Gateway)
│   ├── server.py                # Registro de la operación consultar_cuentas
│   ├── handlers/
│   │   └── consultar_cuentas.py # Orquesta: core → resumen (EN CLARO, sin tokenización)
│   └── clients/
│       └── core_cuentas.py      # Cliente del core bancario (usa JWT del usuario)
│                                # (clients/tokenizacion.py: diferido a módulo posterior)
│
└── shared/
    ├── seguridad/
    │   └── contexto.py          # Extracción/validación de JWT (sub, azp, conversacionId)
    └── auditoria.py             # Logging de auditoría estructurado sin PII

tests/
├── contract/                    # Contratos de la tool y del MCP
├── integration/                 # Flujo agente → gateway → MCP → core (dobles de prueba)
└── unit/                        # Auditoría, contexto de seguridad, handler

gateway/
└── registro-mcp-cuentas.md      # Config/documentación del registro del MCP en el Gateway
```

**Structure Decision**: Se mantiene la separación de tres piezas que refleja la frontera de
confianza (`src/agent/` = lo que ve el LLM, `src/mcp_cuentas/` = único componente que habla con
el core, `src/shared/` = seguridad y auditoría). Respecto a la revisión anterior se **elimina de
esta iteración** el cliente de tokenización y el enmascarado: el MCP devuelve datos en claro. El
hueco de la tokenización se reintroducirá al remediar SEC-001.

## Complexity Tracking

> Se registra la violación de la constitución aceptada en esta iteración.

| Violación | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| **SEC-001** — Datos en claro hacia el LLM (incumple Principio II / FR-005): el MCP devuelve número de cuenta completo y demás datos sin tokenizar ni enmascarar. | Decisión explícita del usuario para avanzar "de a pocos" sin montar aún el servicio de tokenización; permite validar antes el flujo agente → Gateway → MCP → core y el tono. | La alternativa segura (tokenizar/enmascarar ya) es la correcta y es justamente la remediación planificada; se pospone por decisión de alcance, no porque sea inviable. Mientras tanto la brecha queda registrada, acotada a entorno de prueba y con remediación comprometida. |

**Registro de brecha SEC-001**: La ficha completa (severidad, componentes, estado, condición de
uso, remediación y detección) vive en la bitácora central [`WARNING.MD`](../../docs/WARNING.MD). Aquí
se resume: severidad Alta, estado Aceptada (temporal), uso solo en entorno de prueba, remediación
vía servicio de tokenización en módulo posterior.
