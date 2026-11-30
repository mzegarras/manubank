"""Única tool del agente: `consultar_cuentas` (T018).

Es un cliente del MCP de Cuentas vía MCP Gateway; NO toca el core ni la tokenización.
La identidad (JWT) viaja en el contexto de seguridad de la conversación, no como argumento
del LLM. La tool NO define parámetros de número de cuenta / id / nombre (INV-2, T2).

Salida y estados según contracts/agent-tool.consultar_cuentas-tarjetas.md.
✅ SEC-001 cerrada ([008]): la salida NO incluye el número de cuenta en claro; lleva una referencia
opaca (`id_ref`) y un número enmascarado (`mostrar`).
"""

from __future__ import annotations

from typing import Protocol

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from src.shared.resultado import a_resultado


class EntradaConsultarCuentas(BaseModel):
    # Único parámetro permitido: filtro opcional por tipo. Sin número/ id / nombre.
    tipo: str | None = Field(
        default=None,
        description="Filtro opcional por tipo de cuenta: 'ahorros' o 'corriente'.",
    )


class McpCuentasClient(Protocol):
    """Cliente del MCP de Cuentas (a través del Gateway)."""

    def consultar_cuentas(self, *, jwt_usuario: str | None, tipo: str | None) -> dict: ...


_DESCRIPCION = (
    "Consulta las cuentas del cliente autenticado (del contexto seguro de la conversación, "
    "nunca de un identificador escrito por el usuario). Úsala cuando el cliente pida ver sus "
    "cuentas o su saldo; no la uses para tarjetas ni para movimientos. Devuelve "
    "`{estado, mensaje, datos}`: `datos.cuentas` lista, por cuenta, su tipo, moneda, saldo "
    "disponible, estado, una referencia (`id_ref`) y el número de cuenta enmascarado (`mostrar`, "
    "p. ej. '*** 1234'). Para referirte a una cuenta ante el cliente usa el número enmascarado; "
    "conserva su `id_ref` por si otra operación necesita identificarla. `estado` puede ser: `ok` "
    "(hay cuentas), `sin_cuentas`, `no_autenticado` (sin sesión válida) o `error_origen` (no se "
    "pudo obtener); `mensaje` describe la situación en lenguaje natural. Es solo lectura."
)


def construir_tool(cliente: McpCuentasClient, *, jwt_usuario: str | None) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación.

    `jwt_usuario` se captura del contexto de la conversación (no del LLM) y se reenvía al
    MCP vía Gateway en cada invocación.
    """

    def _run(tipo: str | None = None) -> dict:
        return a_resultado("cuentas", cliente.consultar_cuentas(jwt_usuario=jwt_usuario, tipo=tipo))

    return StructuredTool.from_function(
        func=_run,
        name="consultar_cuentas",
        description=_DESCRIPCION,
        args_schema=EntradaConsultarCuentas,
    )
