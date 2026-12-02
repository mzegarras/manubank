"""Builder genérico de tools del agente desde el contrato del MCP [012].

Una capacidad = una tool. La descripción y el schema que ve el LLM provienen de `tools/list` del MCP
(fuente única, Principio II): el agente NO cablea texto ni parámetros. El wrapper, en la entrada, solo
inyecta la identidad `jwt_usuario` desde el contexto seguro de la conversación (Principio IV) y, en la
salida, transforma el dict interno del MCP a `{estado, mensaje, datos}` con normalización determinista
(Principios III/VII) vía `a_resultado`.

`construir_tool_mcp` obtiene la `DefinicionTool` de la capacidad (apareando por nombre base, tolerando
el prefijo del Gateway multi-target), excluye `jwt_usuario` del schema visible y arma el `StructuredTool`.
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from src.agent.clients.definicion import ClienteMcp, DefinicionTool
from src.agent.contexto_identidad import leer as leer_identidad
from src.shared.esquema_tool import NOMBRE_IDENTIDAD, descripcion_desde_docstring, excluir_identidad
from src.shared.resultado import a_resultado


def construir_tool_mcp(
    cliente: ClienteMcp,
    *,
    nombre_base: str,
    capacidad: str,
    nombre_agente: str,
    jwt_usuario: str | None,
) -> StructuredTool:
    """Crea la tool LangChain de una capacidad, con descripción/schema del MCP y JWT ligado al contexto.

    `nombre_base`: nombre de la operación en el MCP (p. ej. `consultar_cuentas_tool`).
    `capacidad`: clave para `a_resultado` (`cuentas`|`tarjetas`|`movimientos`).
    `nombre_agente`: nombre de la tool tal como lo ve el LLM (estable).
    `jwt_usuario`: identidad por defecto del contexto seguro; se inyecta en cada invocación, nunca
      desde el LLM. [014] Si hay identidad **por-petición** en el `ContextVar` (`contexto_identidad`),
      esa tiene prioridad (habilita un agente singleton que sirve a varios usuarios); el `jwt_usuario`
      de construcción es el fallback (compatibilidad y pruebas).
    """
    definicion = _buscar_definicion(cliente.listar_tools(), nombre_base)
    descripcion = descripcion_desde_docstring(definicion.description)
    if not descripcion:
        # Principio II / INV-A7: no exponemos una capacidad sin descripción útil.
        raise ValueError(f"la tool {nombre_base!r} del MCP no publica descripción")
    args_schema = excluir_identidad(definicion.input_schema)

    def _run(**kwargs) -> dict:
        # El wrapper solo arma los argumentos e inyecta la identidad; el schema ya excluye jwt_usuario.
        # [014] La identidad se resuelve por-petición del ContextVar; si no hay, cae al de construcción.
        argumentos = {k: v for k, v in kwargs.items() if v is not None}
        argumentos[NOMBRE_IDENTIDAD] = leer_identidad() or jwt_usuario or ""
        return a_resultado(capacidad, cliente.invocar(nombre_base, argumentos))

    return StructuredTool.from_function(
        func=_run,
        name=nombre_agente,
        description=descripcion,
        args_schema=args_schema,
    )


def _buscar_definicion(definiciones: list[DefinicionTool], nombre_base: str) -> DefinicionTool:
    """Aparea `nombre_base` con su entrada de `tools/list`, tolerando el prefijo del Gateway."""
    for d in definiciones:  # 1) coincidencia exacta (un único target, sin prefijo)
        if d.name == nombre_base:
            return d
    for d in definiciones:  # 2) nombre prefijado por target: '<target><sep>consultar_cuentas_tool'
        if d.name.endswith(nombre_base):
            return d
    raise LookupError(f"el Gateway no publica una tool para {nombre_base!r}")
