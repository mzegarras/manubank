# Quickstart — Validación de "Descripciones de tools desde el MCP"

Feature `012-descripciones-tools-mcp`. Guía para validar que el agente obtiene descripción y schema de
cada capacidad desde `tools/list` del MCP, que el JWT nunca se expone al LLM y que no hay regresiones.

## Prerrequisitos

```bash
python3 -m venv .venv && .venv/bin/python -m pip install -e ".[dev]"
```

Sin red ni `ANTHROPIC_API_KEY` para lo estructural/contrato/integración (usan dobles). Las evals de
comportamiento se omiten sin `ANTHROPIC_API_KEY`.

## 1) Suite completa (puerta automática)

```bash
.venv/bin/python -m pytest -q
```

Esperado: verde. En particular:

- `tests/evals/estructurales/` — incluido el **nuevo** `test_principio_iv_identidad.py` (ninguna tool del
  agente expone `jwt_usuario`) y los existentes I/III/VII.
- `tests/contract/test_agent_tool_*` — ahora afirman sobre el **schema dinámico** (`tool.args`), no sobre
  un modelo `Entrada*`.

## 2) Fuente única: la descripción viene del docstring del MCP

Comprobación manual de que `tool.description` del agente = docstring del MCP (normalizado):

```bash
.venv/bin/python - <<'PY'
from tests.conftest import McpClientFake
from tests.conftest import CoreCuentasFake  # fixture base del core fake
from src.agent.tools.consultar_cuentas import construir_tool
cli = McpClientFake(CoreCuentasFake())
tool = construir_tool(cli, jwt_usuario=None)
print("NAME:", tool.name)                 # consultar_cuentas (estable)
print("ARGS:", list(tool.args))           # sin 'jwt_usuario'
assert "jwt_usuario" not in tool.args
print("DESC[0:80]:", tool.description[:80])
PY
```

Esperado: `name == consultar_cuentas`, `jwt_usuario` ausente de `args`, y la descripción es la del
`@mcp.tool()` (describe `{estado, mensaje, datos}` y sus estados).

## 3) Editar un docstring del MCP se refleja sin tocar el agente

1. Edita el docstring de `consultar_cuentas_tool` en `src/mcp_cuentas/server.py` (añade una frase).
2. Reejecuta el snippet del paso 2: la nueva frase aparece en `tool.description`.
3. Verifica que **no** editaste nada en `src/agent/tools/` (esa es la propiedad de fuente única, SC-002).
4. Revierte el cambio.

## 4) El JWT se inyecta, nunca lo propone el LLM

```bash
.venv/bin/python -m pytest -q tests/contract/test_agent_tool_consultar_cuentas.py
```

Esperado: con `jwt_usuario=None` la tool devuelve `no_autenticado`; con un JWT de prueba, `ok` y datos sin
número en claro (SEC-001/003 siguen cerradas). El LLM nunca ve `jwt_usuario` (paso 2).

## 5) Fail-fast si no hay `tools/list`

```bash
.venv/bin/python -m pytest -q -k "fail_fast or listar_tools"
```

Esperado: construir el agente con un cliente cuyo `listar_tools()` lanza ⇒ la construcción aborta con
error claro (no se obtiene un agente con tools sin descripción).

## 6) Lint/formato

```bash
.venv/bin/ruff check src tests
.venv/bin/black --check src tests
```

## Criterios de aceptación (resumen)

- SC-001/002: cero descripción duplicada; cambiar la descripción de una capacidad toca **un** archivo del
  MCP.
- SC-003: `jwt_usuario` en 0 de los 4 schemas visibles por el LLM.
- SC-004: 100% de evals obligatorias y pruebas de contrato en verde (5 escenarios obligatorios incluidos).
- SC-005: 4 capacidades, cada una con descripción no vacía del MCP.
- SC-006: `system_prompt.md` sin cambios.
