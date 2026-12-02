# Research — Descripciones de tools desde el MCP (tools/list)

Feature: `012-descripciones-tools-mcp`. Todas las decisiones se verificaron empíricamente contra el
repo (mcp 2.x, langchain-core 1.8.5, langchain 1.5.2).

## D1 — De dónde salen `description` e `inputSchema` en `tools/list`

**Decisión**: La `description` de cada `tools/list` es el **docstring literal** del `@mcp.tool()`; el
`inputSchema` se deriva de la firma. Las **descripciones por-parámetro** aparecen en el schema **solo**
si el parámetro se anota `Annotated[T, Field(description="...")]`.

**Evidencia** (ejecutado en el repo):

- `mcp.list_tools()` de `consultar_cuentas_tool` devolvió `description` = el docstring completo con
  indentación (incluida la línea `jwt_usuario: ...`).
- El `input_schema` real **no** contenía descripciones de parámetros (solo `title`/`type`/`default`),
  porque los parámetros son type-hints planos.
- Un `@m.tool()` de prueba con `tipo: Annotated[str | None, Field(description="Filtro: ...")]` **sí**
  emitió `"description": "Filtro: ..."` dentro de `properties.tipo`.

**Consecuencias**:

1. Los docstrings del MCP pasan a ser lo que lee el LLM ⇒ se **reescriben** al nivel del Principio II y,
   por la clarificación Q1, describen el **contrato final** `{estado, mensaje, datos}` y sus **estados**
   (`ok`, `sin_cuentas`/`sin_tarjetas`/`sin_movimientos`, `no_pertenece`, `periodo_invalido`,
   `no_autenticado`, `error_origen`), no el formato interno del MCP.
2. Se **elimina** del docstring la documentación de `jwt_usuario` (el LLM no debe verla; además el
   parámetro se excluye del schema). El comentario interno sobre el JWT, si se quiere conservar, va como
   comentario de código `#`, no en el docstring.
3. La guía por-parámetro afinada que hoy vive en los `Field(description=...)` del agente (p. ej. `id_ref`,
   `desde`, `anio`/`mes`, `tipo`) se **traslada** a los parámetros del `@mcp.tool()` con
   `Annotated[..., Field(description=...)]` (FR-009).

**Alternativas descartadas**:

- *Parsear la sección `Args:` del docstring para derivar descripciones de parámetros*: frágil y no es lo
  que hace la librería; `Field(description=...)` es el mecanismo soportado.
- *Dejar el docstring describiendo el formato interno*: rechazado por Q1 (el LLM recibiría información
  equivocada sobre lo que le llega).

## D2 — `args_schema` como dict + `func(**kwargs)` en LangChain

**Decisión**: El agente construye cada tool con
`StructuredTool.from_function(func=_run, name=..., description=..., args_schema=<dict JSON Schema>)`,
donde `_run(**kwargs)` recibe los argumentos del LLM e inyecta el JWT.

**Evidencia**: en langchain-core 1.8.5, `StructuredTool.from_function` aceptó un `args_schema` **dict**;
`tool.args` reflejó las propiedades del dict (incluidas `description`), y `tool.invoke({"tipo": "ahorros"})`
entregó `{"tipo": "ahorros"}` al `func(**kwargs)`. `tool.args_schema` quedó como `dict`.

**Consecuencias**: no se necesita un modelo pydantic por tool en el agente; el schema del LLM es el del MCP
(dict) menos `jwt_usuario`. El nombre de la tool del agente lo fija el agente (no el MCP).

**Alternativas descartadas**:

- *Generar dinámicamente un modelo pydantic con `create_model`*: innecesario; el dict funciona y evita
  recrear tipos.

## D3 — API genérica del cliente MCP (`listar_tools` / `invocar`)

**Decisión**: Cada cliente por-target (`McpCuentasHttp`, `McpTarjetasHttp`) expone dos operaciones
genéricas, reemplazando los métodos tipados por capacidad:

- `listar_tools() -> list[DefinicionTool]`: hace `session.list_tools()` sobre el Gateway y devuelve
  `{name, description, input_schema}` por tool. **Memoiza** el resultado por instancia (se consulta una vez).
- `invocar(nombre_base: str, argumentos: dict) -> dict`: resuelve el nombre publicado con
  `resolver_nombre_tool` (tolera prefijo del Gateway multi-target), llama `session.call_tool`, mapea
  `isError` a `error_origen` (D-ERR [011]) y extrae el dict. Cualquier fallo de transporte ⇒
  `{"resultado": "error_origen", ...}` como hoy.

**Rationale**: "el wrapper solo pasa el jwt" se cumple de forma literal en la entrada: el wrapper arma
`argumentos = {**args_llm, "jwt_usuario": jwt or ""}` y llama `invocar`. Se reutiliza `resolucion.py` y
`_llamar` existentes.

**Alternativas descartadas**:

- *Mantener los métodos tipados (`consultar_cuentas`, …)*: perpetúan una firma por capacidad en el cliente;
  el genérico es coherente con un schema dinámico y reduce acoplamiento. (Se eliminan.)

## D4 — Exclusión de la identidad por nombre fijo

**Decisión** (Q2): el parámetro de identidad se reconoce por **nombre fijo `jwt_usuario`**. Un helper
transversal `shared/esquema_tool.excluir_identidad(input_schema)` devuelve una copia del schema sin la
propiedad `jwt_usuario` y sin ella en `required`. Convención: **toda** tool del MCP que requiera identidad
usa ese nombre.

**Guardrail**: nueva eval estructural `test_principio_iv_identidad.py` que construye las 4 tools del agente
y falla si alguna expone `jwt_usuario` (o cualquier nombre de la lista de identidad) en su `args`.

**Rationale**: las 4 tools ya usan `jwt_usuario`; es simple, verificable y de bajo riesgo mientras la eval
haga cumplir la convención. Refuerza el Principio IV.

**Alternativas descartadas**:

- *Marcador/metadato por tool en el MCP*: más flexible en el nombre pero añade un mecanismo nuevo y
  disciplina de anotación; innecesario hoy.
- *Lista configurable por entorno*: sobre-ingeniería para 1 solo nombre.

## D5 — Registro de capacidades en el agente

**Decisión**: una tabla declara, por capacidad, solo **routing**: `nombre_agente` (p. ej.
`consultar_cuentas`), `nombre_base_mcp` (`consultar_cuentas_tool`) y `capacidad` para `a_resultado`
(`cuentas`/`tarjetas`/`movimientos`), más a qué cliente/target pertenece. No contiene descripción ni
declaración de parámetros (FR-003). Los módulos `src/agent/tools/*.py` conservan estas constantes y
delegan en el builder genérico `tools/fabrica.py`.

**Rationale**: `a_resultado` necesita la clave de capacidad para la normalización (VII) y los mensajes
(III); el nombre de la tool del agente se mantiene estable para no afectar Principio I ni las evals de
comportamiento. Mantener `construir_tool(cliente, *, jwt_usuario)` por módulo preserva la firma que usan
los tests actuales.

**Alternativas descartadas**:

- *Exponer dinámicamente TODAS las tools que liste el Gateway*: rompe el mapeo a `a_resultado` por
  capacidad y el control del set expuesto (FR-007 fija 4). Se mantiene un set conocido con descripción
  sourced del MCP.

## D6 — Fallo al obtener `tools/list` en la construcción (fail-fast)

**Decisión** (Q3): `construir_agente` obtiene las definiciones de cada cliente al construir; si
`listar_tools()` falla (Gateway caído/credencial), **propaga una excepción clara** y la construcción
aborta. Sin modo degradado ni caché en disco. No se registra identidad ni datos sensibles en el error.

**Rationale**: el Gateway es imprescindible para toda llamada y para el modelo; un agente construido con
descripciones inventadas operaría con un contrato equivocado.

**Alternativas descartadas**: arranque degradado con placeholders; caché del último listado. Descartadas
por Q3.

## D7 — Tests sin red (single source verificable)

**Decisión**: los fakes de `tests/conftest.py` (`McpClientFake`, `McpTarjetasClientFake`) implementan:

- `listar_tools()`: importan el **MCP real** (`src.mcp_cuentas.server.mcp` /
  `src.mcp_tarjetas.server.mcp`) y devuelven su `list_tools()` (ejecutado con `anyio.from_thread`/`run`
  sincrónicamente). Así la descripción/schema que ve el agente en tests es exactamente la del MCP real,
  sin red.
- `invocar(nombre_base, argumentos)`: despacha al handler correspondiente (la lógica que hoy tienen
  `consultar_cuentas`/`consultar_movimientos_*`), devolviendo el dict interno.

**Rationale**: el código del **agente** sigue sin importar el MCP (frontera X intacta); solo el código de
test lo hace, lo cual es coherente con el rol de doble del MCP. Permite afirmar la propiedad de fuente
única en las evals estructurales.

**Alternativas descartadas**:

- *Hardcodear definiciones falsas en el conftest*: divergirían del MCP real y no probarían la fuente única.

## D8 — Normalización de la descripción

**Decisión**: helper `shared/esquema_tool.descripcion_desde_docstring(texto)` aplica `textwrap.dedent` +
`strip` a la `description` recibida (el docstring llega con indentación de bloque). Es cosmético pero
necesario para que la descripción del LLM no arrastre sangrías.

**Rationale**: observado en D1: la `description` conserva la indentación del código fuente.

## Resumen de impacto en artefactos existentes

- **Contract tests** (`tests/contract/test_agent_tool_*`): dejan de importar `Entrada*`/`_DESCRIPCION`;
  pasan a afirmar sobre `tool.args` (schema dinámico) que `jwt_usuario` no está y que los parámetros
  esperados (p. ej. `tipo`, `id_ref`, `desde`, `anio`, `mes`) sí están. Mantienen las aserciones de
  comportamiento (invocación con fake → estados y datos).
- **Unit tests** que importan `Entrada*` (`tests/unit/test_tools_movimientos_idref.py`): se adaptan al
  schema dinámico.
- **Evals estructurales**: `test_principio_i`, `test_principio_iii`, `test_principio_vii` siguen válidas
  (construyen las tools vía `construir_tool`); se añade `test_principio_iv_identidad`.
- **No** cambian: `system_prompt.md` (I), `shared/resultado.py`, `shared/auditoria.py`, la salida de
  datos (SEC-004 intacta), `gateway/agentgateway/config.yaml` ni `docker-compose.yml` (caso (b): misma
  publicación de MCPs; no hay target nuevo).
