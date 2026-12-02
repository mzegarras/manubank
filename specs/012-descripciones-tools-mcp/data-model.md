# Data Model — Descripciones de tools desde el MCP (tools/list)

Feature: `012-descripciones-tools-mcp`. No hay entidades de negocio nuevas (es un cambio de procedencia
de descripción/schema). Las "entidades" son estructuras de transferencia y configuración internas.

## DefinicionTool

Estructura que el cliente MCP devuelve por `listar_tools()`; refleja una entrada de `tools/list`.

| Campo | Tipo | Restricciones | Notas |
|-------|------|---------------|-------|
| `name` | `str` | no vacío | Nombre **publicado** por el Gateway; puede llevar prefijo de target. |
| `description` | `str` | no vacío | Docstring del `@mcp.tool()`, literal (con indentación). Se normaliza con dedent/strip antes de exponerla al LLM. Describe el **contrato final** `{estado, mensaje, datos}` (Q1). |
| `input_schema` | `dict` (JSON Schema) | `type: object`; incluye `jwt_usuario` en `properties` y en `required` | Derivado de la firma; parámetros no-identidad llevan `description` si se anotaron con `Field`. |

Reglas:

- Una capacidad conocida se aparea con su `DefinicionTool` por **sufijo** de nombre base
  (`name.endswith(nombre_base_mcp)`), reutilizando `resolucion.resolver_nombre_tool`.
- Si la `description` resulta vacía tras normalizar, la capacidad **no** debe exponerse (incumple
  Principio II): error en construcción (fail-fast, D6).

## EspecCapacidad (registro de routing del agente)

Una fila por capacidad. **No** contiene descripción ni declaración de parámetros (FR-003): solo routing.

| Campo | Tipo | Ejemplo | Notas |
|-------|------|---------|-------|
| `nombre_agente` | `str` | `consultar_cuentas` | Nombre de la tool **tal como lo ve el LLM**; estable (no cambia Principio I ni evals de comportamiento). |
| `nombre_base_mcp` | `str` | `consultar_cuentas_tool` | Nombre base de la operación en el MCP (sin prefijo del Gateway). |
| `capacidad` | `str` ∈ `{cuentas, tarjetas, movimientos}` | `cuentas` | Clave para `shared/resultado.a_resultado` (mensajes III + normalización VII). |

Las 4 filas:

| nombre_agente | nombre_base_mcp | capacidad | cliente/target |
|---------------|-----------------|-----------|----------------|
| `consultar_cuentas` | `consultar_cuentas_tool` | `cuentas` | Cuentas |
| `consultar_tarjetas` | `consultar_tarjetas_tool` | `tarjetas` | Tarjetas |
| `consultar_movimientos_cuenta` | `consultar_movimientos_cuenta_tool` | `movimientos` | Cuentas |
| `consultar_movimientos_tarjeta` | `consultar_movimientos_tarjeta_tool` | `movimientos` | Tarjetas |

## DescriptorToolAgente (resultado del builder)

Lo que el agente presenta al LLM por capacidad (un `StructuredTool`).

| Campo | Origen | Regla |
|-------|--------|-------|
| `name` | `EspecCapacidad.nombre_agente` | Fijado por el agente. |
| `description` | `DefinicionTool.description` (dedent/strip) | Fuente única: MCP. |
| `args_schema` | `excluir_identidad(DefinicionTool.input_schema)` | dict JSON Schema **sin** `jwt_usuario` ni su `required`. |
| `func` | closure | `func(**kwargs)` → `cliente.invocar(nombre_base_mcp, {**kwargs, "jwt_usuario": jwt or ""})` → `a_resultado(capacidad, dict_mcp)`. |

Invariante de salida: `func(...)` devuelve siempre `{estado, mensaje, datos}` (Principio III); para
`capacidad == "tarjetas"`, los flags tri-estado ya normalizados (Principio VII).

## Parámetro de identidad (`jwt_usuario`)

| Propiedad | Valor |
|-----------|-------|
| Nombre convenido | `jwt_usuario` (fijo, Q2) |
| En el MCP | parámetro `required` de cada `@mcp.tool()` que necesita identidad; `str`. |
| En el schema del agente | **ausente** (excluido por `excluir_identidad`). |
| En la invocación | inyectado por el wrapper desde el contexto seguro; nunca desde el LLM (Principio IV). |
| En auditoría | no se registra en claro (sin cambios; el MCP ya hashea el `sub`). |

## Helpers transversales nuevos (`src/shared/esquema_tool.py`)

- `descripcion_desde_docstring(texto: str) -> str`: `textwrap.dedent` + `strip`.
- `excluir_identidad(input_schema: dict, *, nombre: str = "jwt_usuario") -> dict`: copia profunda del
  schema sin `properties[nombre]` y sin `nombre` en `required`. No muta el original.
