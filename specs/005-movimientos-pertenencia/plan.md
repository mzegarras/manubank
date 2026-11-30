# Implementation Plan: Selección de producto y validación de pertenencia en movimientos

**Branch**: `005-movimientos-pertenencia` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/005-movimientos-pertenencia/spec.md`

## Summary

Las dos tools de movimientos de `004` (`consultar_movimientos_cuenta`,
`consultar_movimientos_tarjeta`) pasan a aceptar un **selector opcional `numero`** (número de
cuenta / tarjeta). Cuando el cliente nombra un producto, el MCP **valida explícitamente la
pertenencia aguas arriba** (resolviendo los productos del `sub` con el JWT vía
`cuentas_del_usuario` / `tarjetas_del_usuario`) antes de devolver movimiento alguno. Un número
**ajeno o inexistente** produce un resultado nuevo `no_pertenece`, **indistinguible** entre ambos
casos (anti-enumeración) y distinto de `sin_movimientos` (producto propio sin actividad). Sin
`numero`, se conserva el comportamiento de `004` (todos los productos propios).

Enfoque técnico: cambio **aditivo** sobre la cadena ya existente (tool → cliente HTTP por-MCP →
gateway → MCP → handler → core). No se añaden targets ni se tocan `gateway/agentgateway/config.yaml`
ni `docker-compose.yml` (patrón D1/[004]: capacidad = operación en un MCP ya publicado). La
identidad sigue viniendo del contexto seguro (JWT); el `numero` es **solo un selector**, nunca
identidad ni autorización (Principio III). Esta feature **supersede** la invariante INV-AMV5 de
`004` (que prohibía parámetros de número en la tool) y la **reemplaza por un control más fuerte**:
validación de pertenencia explícita.

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos `src.`, raíz en `PYTHONPATH`).

**Primary Dependencies**: LangChain 1.x (`create_agent`), `langchain-anthropic` (`ChatAnthropic`,
`claude-opus-4-8`), `mcp` 2.x (`MCPServer`, `streamable_http_client` + `ClientSession`), `pydantic`,
`pyjwt`, `httpx`. Sin dependencias nuevas.

**Storage**: N/A (core en memoria `*Fake` en prueba; `*Http` por red privada en real).

**Testing**: `pytest` con dobles (`CoreCuentasFake`/`CoreTarjetasFake`, `McpClientFake`) y emisor de
JWT de prueba en `tests/conftest.py`; sin Claude ni red. `MANUBANK_CORE_FAKE=true`.

**Target Platform**: Servicios Python en Docker Compose (agente + MCPs + agentgateway).

**Project Type**: Agente conversacional multi-servicio (single repo, módulo = carpeta bajo `src/`).

**Performance Goals**: N/A (interacción conversacional; no hay SLA numérico en esta iteración).

**Constraints**: Entorno y datos **de prueba** (coherente con SEC-004 abierta). El `numero` NO
altera la identidad; la pertenencia se resuelve siempre con el JWT del `sub`, nunca con el número
recibido.

**Scale/Scope**: 2 tools modificadas, 2 clientes HTTP, 2 servidores MCP, 2 handlers, 2 clientes de
core, 1 Literal de auditoría ampliado, 1 helper de normalización compartido.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Seguridad por Diseño (NO NEGOCIABLE)** — **PASS**. La feature **es** un control de seguridad
  (autorización por pertenencia). Incluye análisis de amenazas en `research.md` §Threat Model
  (IDOR/BOLA, enumeración, inyección sobre el selector).
- **II. No Exposición de Datos Sensibles al LLM** — **FAIL (heredado de SEC-004, aceptado)**. Los
  movimientos y la referencia del producto siguen viajando en claro (sin tokenización). Novedad de
  esta feature: el número de producto entra además como **entrada** del LLM (selector), mismo dato
  ya presente en el contexto; se registra como **nota aditiva a SEC-004** (no abre brecha nueva).
  Mismo mecanismo de aceptación explícita y misma situación de gate que **SEC-GATE-001** / SEC-003 /
  SEC-004. Condición de uso: solo entorno de prueba.
- **III. Autorización y Pertenencia Explícitas** — **PASS (reforzado)**. Es el eje de la feature: la
  pertenencia se verifica aguas arriba con el JWT del `sub` (membresía en los productos del usuario);
  el `numero` es un selector, no prueba de propiedad; la identidad nunca llega por el body. Supersede
  INV-AMV5 de `004` con un control superior.
- **IV. MCP Gateway como Frontera de Confianza** — **PASS**. Cambio aditivo sobre operaciones ya
  publicadas; **no** se añaden targets ni se toca la config del gateway/compose; el core y la
  tokenización no se exponen. Hereda SEC-002 (tramo gateway→MCP por aislamiento de red).
- **V. Entrega Modular Incremental y Auditable** — **PASS**. Incremento autónomo con spec, contratos
  e invariantes verificables y revisión de seguridad; auditoría en todos los caminos (incluido el
  nuevo `no_pertenece`), sin PII.

**Veredicto del gate**: procede. El único FAIL (Principio II) es **heredado y ya aceptado**
(SEC-004); se procede bajo el mecanismo de aceptación explícita (Principios I/V), igual que en
`004`. Ver Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/005-movimientos-pertenencia/
├── plan.md              # Este archivo
├── research.md          # Fase 0: decisiones + threat model
├── data-model.md        # Fase 1: entidades y estados
├── quickstart.md        # Fase 1: guía de validación
├── contracts/           # Fase 1: contratos e invariantes
│   ├── agent-tools.movimientos-pertenencia.md
│   └── mcp.movimientos-pertenencia.md
├── checklists/
│   └── requirements.md
└── tasks.md             # (lo genera /speckit-tasks)
```

### Source Code (repository root)

Cambios **aditivos** sobre archivos existentes (no se crean módulos nuevos salvo un helper
compartido):

```text
src/
├── shared/
│   ├── identificadores.py          # NUEVO: normalizar_numero() (espacios/guiones) — reutilizable
│   └── auditoria.py                # + "no_pertenece" en el Literal Resultado (aditivo)
├── agent/
│   ├── tools/
│   │   ├── consultar_movimientos_cuenta.py    # + parámetro `numero`; Protocol y descripción
│   │   └── consultar_movimientos_tarjeta.py   # + parámetro `numero`; Protocol y descripción
│   └── clients/
│       ├── mcp_cuentas_http.py      # + `numero` en consultar_movimientos_cuenta
│       └── mcp_tarjetas_http.py     # + `numero` en consultar_movimientos_tarjeta
├── mcp_cuentas/
│   ├── server.py                    # + `numero` en consultar_movimientos_cuenta_tool
│   ├── handlers/consultar_movimientos.py   # + validación de pertenencia; resultado no_pertenece
│   └── clients/core_cuentas.py      # + `numero` en movimientos_de_cuenta (HTTP y Fake)
└── mcp_tarjetas/
    ├── server.py                    # + `numero` en consultar_movimientos_tarjeta_tool
    ├── handlers/consultar_movimientos.py   # espejo del de cuentas
    └── clients/core_tarjetas.py     # + `numero` en movimientos_de_tarjeta (HTTP y Fake)

tests/
├── unit/        # handlers: pertenencia ok/ajeno/inexistente/sin_numero/normalización; core fake
├── integration/ # caso adversarial de pertenencia cruzada (cli pide producto de otro cli)
└── conftest.py  # dobles ampliados: un segundo cliente con producto propio distinto
```

**Structure Decision**: Se mantiene "un módulo = una carpeta bajo `src/`" y el patrón D1/[004]
(capacidad = operación en MCP existente). El único archivo nuevo es `src/shared/identificadores.py`
(normalización transversal, reutilizable por futuros módulos). Todo lo demás es modificación aditiva
de la cadena ya existente de `004`.

## Complexity Tracking

| Violación | Por qué es necesaria | Alternativa más simple y por qué se rechaza |
|-----------|----------------------|---------------------------------------------|
| Constitution Gate II en FAIL | SEC-004 (datos de movimientos en claro) sigue abierta y aceptada; esta feature no la cierra (su alcance es autorización, no tokenización) | Integrar tokenización ahora — fuera del alcance acordado del incremento; se difiere al módulo que cierre SEC-001/003/004 |
| Supersesión de INV-AMV5 (tool acepta `numero`) | El requisito del usuario exige seleccionar un producto por su número; es la premisa de la feature | Mantener INV-AMV5 (sin selector) — imposibilita el requisito; se reemplaza por un control superior (pertenencia explícita), no se elimina sin más |

## Fase final — mantenimiento

Como último paso de la implementación, actualizar `CLAUDE.md` con las decisiones y convenciones
transversales nuevas de esta feature (una línea por decisión, con referencia `[005]`), incluyendo
solo lo relevante para futuras features. Candidatas (confirmar al implementar): el patrón de
**validación de pertenencia por selector** (número = selector, nunca identidad; pertenencia aguas
arriba con el JWT; resultado `no_pertenece` indistinguible de inexistente); el helper
`shared/identificadores.py`; y la supersesión de INV-AMV5. Actualizar también la entrada **SEC-004**
de `WARNING.MD` con la nota aditiva del número como entrada del LLM (no abre SEC nueva).
```
