"""Única tool del agente: `consultar_cuentas` (T018).

Es un cliente del MCP de Cuentas vía MCP Gateway; NO toca el core ni la tokenización.
La identidad (JWT) viaja en el contexto de seguridad de la conversación, no como argumento
del LLM. La tool NO define parámetros de número de cuenta / id / nombre (INV-2, T2).

Salida y estados según contracts/agent-tool.consultar_cuentas.md.
⚠️ SEC-001: la salida incluye `numero_cuenta` en claro.
"""

from __future__ import annotations

from typing import Protocol

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field


class EntradaConsultarCuentas(BaseModel):
    # Único parámetro permitido: filtro opcional por tipo. Sin número/ id / nombre.
    tipo: str | None = Field(
        default=None,
        description="Filtro opcional por tipo de cuenta: 'ahorros' o 'corriente'.",
    )


class McpCuentasClient(Protocol):
    """Cliente del MCP de Cuentas (a través del Gateway)."""

    def consultar_cuentas(self, *, jwt_usuario: str | None, tipo: str | None) -> dict:
        ...


_DESCRIPCION = (
    "Consulta las cuentas del cliente autenticado y devuelve un resumen (tipo, moneda, "
    "saldo disponible, estado y número de cuenta). Úsala cuando el cliente pida ver sus "
    "cuentas o su saldo. No recibe números de cuenta ni identificadores escritos por el "
    "usuario: la identidad proviene del contexto seguro de la conversación."
)


def construir_tool(cliente: McpCuentasClient, *, jwt_usuario: str | None) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación.

    `jwt_usuario` se captura del contexto de la conversación (no del LLM) y se reenvía al
    MCP vía Gateway en cada invocación.
    """

    def _run(tipo: str | None = None) -> dict:
        return cliente.consultar_cuentas(jwt_usuario=jwt_usuario, tipo=tipo)

    return StructuredTool.from_function(
        func=_run,
        name="consultar_cuentas",
        description=_DESCRIPCION,
        args_schema=EntradaConsultarCuentas,
    )
