# Implementation Plan: Descripciones de tools desde el MCP (tools/list)

**Branch**: `012-descripciones-tools-mcp` | **Date**: 2026-11-30 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/012-descripciones-tools-mcp/spec.md`

## Summary

Hoy la descripción y el schema de entrada que ve el LLM por capacidad están **duplicados**: docstring
+ firma del `@mcp.tool()` en el MCP, y un `_DESCRIPCION` + modelo pydantic `Entrada*` cableados a mano
en cada `src/agent/tools/*.py`. Esta feature convierte al **MCP en la única fuente de verdad**: el
agente obtiene descripción y schema de cada capacidad por `tools/list` (vía Gateway) al construirse,
y el wrapper del agente deja de declararlos.

Enfoque técnico (validado empíricamente en este repo):

- El **MCP** publica en `tools/list` la `description` (= docstring del `@mcp.tool()`, literal) y el
  `inputSchema` (derivado de la firma). Las descripciones por-parámetro aparecen en el schema **solo**
  si el parámetro se anota `Annotated[T, Field(description=...)]`. ⇒ Reescribimos los docstrings a
  nivel Principio II describiendo el **contrato final** `{estado, mensaje, datos}` y sus estados
  (clarificación Q1), y anotamos los parámetros no-identidad con `Field(description=...)`.
- El **agente** construye cada tool dinámicamente: `StructuredTool.from_function(func, name, description,
  args_schema=<dict JSON Schema>)`. `langchain-core` 1.8.5 acepta `args_schema` como **dict** y una
  `func(**kwargs)`; el wrapper inyecta el JWT desde el contexto seguro y transforma la salida con
  `shared/resultado.a_resultado(...)` (se conservan Principios III/VII).
- El parámetro de identidad se reconoce por **nombre fijo `jwt_usuario`** (clarificación Q2) y se
  **elimina** del schema visible por el LLM.
- `tools/list` se consulta **una vez por cliente en la construcción**; si falla, la construcción
  **falla rápido** (clarificación Q3), sin modo degradado ni caché.

## Technical Context

**Language/Version**: Python 3.11+, imports absolutos `src.` (raíz en PYTHONPATH).

**Primary Dependencies**: LangChain 1.x (`create_agent`, `langchain_core.tools.StructuredTool`),
`langchain-anthropic`, MCP `mcp` 2.x (`MCPServer`, `ClientSession`, `streamable_http_client`),
Pydantic v2.

**Storage**: N/A.

**Testing**: pytest (unit/contract/integration) + evals (`tests/evals/estructurales` sin red,
`tests/evals/comportamiento` omitidas sin `ANTHROPIC_API_KEY`). Dobles en `tests/conftest.py`.

**Target Platform**: contenedores Linux / local; agente → Gateway (agentgateway) → MCPs.

**Project Type**: single project (agente + MCPs + `src/shared`).

**Performance Goals**: construcción del agente añade 1 `tools/list` por cliente (2 en total, memoizado
por instancia). Impacto despreciable; no afecta la latencia por mensaje.

**Constraints**: no cambiar el system prompt (I); no exponer `jwt_usuario` al LLM (IV); mantener la
frontera del Gateway (X) — el **código del agente no importa el MCP**; las evals estructurales corren
**sin red**.

**Scale/Scope**: 4 capacidades en 2 MCP targets (Cuentas: `consultar_cuentas_tool`,
`consultar_movimientos_cuenta_tool`; Tarjetas: `consultar_tarjetas_tool`,
`consultar_movimientos_tarjeta_tool`).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Efecto de esta feature | Veredicto |
|-----------|------------------------|-----------|
| I. System prompt mínimo | No se toca el prompt (FR-010, SC-006). Eval `test_principio_i_prompt` sigue verde. | ✅ Pasa |
| II. Tools autodescriptivas | Se **refuerza**: fuente única (MCP) y docstrings elevados al nivel II (FR-008). | ✅ Pasa (mejora) |
| III. Resultados autodescriptivos | El wrapper sigue devolviendo `{estado, mensaje, datos}` vía `a_resultado` (FR-006). | ✅ Pasa |
| IV. Identidad desde la sesión | `jwt_usuario` se **excluye** del schema visible y se inyecta en el wrapper (FR-004/005); nueva eval estructural. | ✅ Pasa (+eval) |
| V. Controles fuera del modelo | Sin cambios; la identidad no es parametrizable por el LLM. | ✅ Pasa |
| VI. Datos no confiables | Sin cambios; la salida de datos no se altera (SEC-004 intacta). | ✅ Pasa |
| VII. Normalización determinista | Los flags tri-estado se siguen normalizando en la tool (`a_resultado`). | ✅ Pasa |
| VIII. Operaciones con efecto | N/A: todas las tools siguen siendo de solo lectura. | ✅ N/A |
| IX. Evals obligatorias | Cambia descripción/forma de entrada ⇒ se actualizan contract/eval y se añaden casos; todas deben pasar (FR-013). | ✅ Pasa (gated) |
| X. Frontera del Gateway | El agente sigue hablando **solo** con el Gateway; `tools/list` es op estándar del Gateway. El código del agente no importa el MCP (solo el código de test lo hace para los fakes). | ✅ Pasa |
| XI. Auditoría sin PII | `tools/list` no transporta PII; la auditoría del MCP no cambia. | ✅ Pasa |

**Resultado del gate**: sin violaciones. **Complexity Tracking** vacío.

## Project Structure

### Documentation (this feature)

```text
specs/012-descripciones-tools-mcp/
├── plan.md              # Este archivo
├── research.md          # Fase 0
├── data-model.md        # Fase 1
├── quickstart.md        # Fase 1
├── contracts/           # Fase 1
│   ├── mcp-tool.descripcion.md
│   └── agent-tool.descripcion-dinamica.md
└── checklists/
    └── requirements.md  # (de /speckit-specify + /speckit-clarify)
```

### Source Code (repository root)

```text
src/
├── agent/
│   ├── app.py                       # construir_agente: obtiene definiciones por cliente (fail-fast)
│   ├── tools/
│   │   ├── fabrica.py               # NUEVO: builder genérico tool dinámica (desc+schema del MCP, strip jwt)
│   │   ├── consultar_cuentas.py     # queda como routing: constantes capacidad→(nombre_agente, base_mcp, clave)
│   │   ├── consultar_tarjetas.py    #   (se elimina _DESCRIPCION y el modelo Entrada*)
│   │   ├── consultar_movimientos_cuenta.py
│   │   └── consultar_movimientos_tarjeta.py
│   └── clients/
│       ├── mcp_cuentas_http.py      # + listar_tools() y invocar(base, args) genérico (memoiza listado)
│       ├── mcp_tarjetas_http.py     # idem
│       └── resolucion.py            # reutilizado para aparear base ↔ nombre publicado (prefijo)
├── mcp_cuentas/server.py            # docstrings reescritos (contrato final) + Field(description=...) por parámetro
├── mcp_tarjetas/server.py           # idem
└── shared/
    ├── esquema_tool.py              # NUEVO: dedent de descripción + excluir_identidad(input_schema)
    └── resultado.py                 # sin cambios (a_resultado se sigue usando)

tests/
├── conftest.py                      # fakes: + listar_tools() (desde el MCP real) y invocar(base,args)
├── contract/                        # se actualizan para afirmar schema dinámico sin jwt (no modelo estático)
├── unit/                            # idem donde importen Entrada*/_DESCRIPCION
└── evals/estructurales/
    ├── test_principio_iv_identidad.py   # NUEVO: ninguna tool del agente expone parámetro de identidad
    └── ...                              # resto sigue verde
```

**Structure Decision**: single project existente. La descripción/schema dejan de vivir en
`src/agent/tools/*.py`; esos módulos retienen **solo** identificadores de routing (nombre de tool del
agente, nombre base del MCP, clave de capacidad para `a_resultado`) — no son descripción ni declaración
de parámetros, así que FR-003 se cumple. La lógica común (dedent, exclusión de identidad, construcción
del `StructuredTool`) es transversal.

## Complexity Tracking

> Sin violaciones de la Constitución; no aplica.

## Nota de implementación (ajuste sobre el diseño)

Durante la implementación, al volverse **genéricos** los clientes por-target (`listar_tools()`+`invocar()`),
`mcp_cuentas_http.py` y `mcp_tarjetas_http.py` quedaron **idénticos** (solo diferían en docstrings y ambos
apuntan a la misma URL del Gateway). Se **unificaron** en un único cliente genérico
`src/agent/clients/mcp_http.py` → `McpGatewayHttp`, instanciado una sola vez (sirve todos los targets).
Donde este plan, `research.md` (D3/D7) y `data-model.md` dicen "cliente por-target
(`McpCuentasHttp`/`McpTarjetasHttp`)", léase el cliente único `McpGatewayHttp`. Nota: el `Tool` del SDK
`mcp` expone `input_schema` (snake_case), no `inputSchema` (regresión corregida + test de cobertura).

## Phases

### Phase 0: Outline & Research

Ver `research.md`. Resuelve y documenta: (D1) de dónde salen `description` y `inputSchema` en `tools/list`
y cómo se obtienen las descripciones por-parámetro; (D2) soporte de `args_schema` como dict + `func(**kwargs)`
en langchain-core 1.8.5; (D3) API genérica del cliente (`listar_tools`/`invocar`) y reutilización de
`resolver_nombre_tool`; (D4) exclusión de identidad por nombre fijo; (D5) registro de capacidades en el
agente; (D6) fail-fast en construcción; (D7) estrategia de tests sin red (fakes que sourcing del MCP real);
(D8) normalización de la descripción (dedent/strip). **Todos los NEEDS CLARIFICATION resueltos.**

### Phase 1: Design & Contracts

- `data-model.md`: entidades `DefinicionTool`, `EspecCapacidad` (registro), `DescriptorToolAgente`,
  y el contrato de `jwt_usuario` como parámetro de identidad.
- `contracts/mcp-tool.descripcion.md`: invariantes `INV-M*` del lado MCP (docstring describe contrato
  final, parámetros no-identidad anotados, `jwt_usuario` presente y `required`, no PII en la descripción).
- `contracts/agent-tool.descripcion-dinamica.md`: invariantes `INV-A*` del lado agente (desc+schema desde
  `tools/list`; `jwt_usuario` excluido; nombres de tools del agente sin cambio; set de 4; salida
  `{estado,mensaje,datos}`; fail-fast).
- `quickstart.md`: cómo validar de punta a punta (pytest, inspección de schema, editar un docstring y ver
  el cambio reflejado sin tocar `src/agent/tools/`).

### Phase final: Mantenimiento

Actualizar `CLAUDE.md` con las decisiones de diseño y convenciones nuevas de esta feature, una línea por
decisión, con referencia a la spec (`[012] ...`). Solo información **transversal** y reutilizable por
futuras features (p. ej.: la descripción/schema de cada tool del agente proviene de `tools/list` del MCP;
el wrapper solo inyecta `jwt_usuario` y transforma a `{estado,mensaje,datos}`; convención de nombre de
identidad; fail-fast al construir; helper `shared/esquema_tool.py`).
