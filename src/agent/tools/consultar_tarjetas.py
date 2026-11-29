"""Segunda tool del agente: `consultar_tarjetas` (T016).

Es un cliente del MCP de Tarjetas vía MCP Gateway; NO toca el core ni la tokenización.
La identidad (JWT) viaja en el contexto de seguridad de la conversación, no como argumento
del LLM. La tool NO define parámetros de número de tarjeta / id / nombre (INV-T2, INV-T6, TT2).

Salida y estados según contracts/agent-tool.consultar_tarjetas.md.
⚠️ SEC-003: la salida incluye `numero_tarjeta` (PAN) en claro. Los flags NO son sensibles.
"""

from __future__ import annotations

from typing import Protocol

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field


class EntradaConsultarTarjetas(BaseModel):
    # Único parámetro permitido: filtro opcional por tipo. Sin número/ id / nombre.
    tipo: str | None = Field(
        default=None,
        description="Filtro opcional por tipo de tarjeta: 'credito' o 'debito'.",
    )


class McpTarjetasClient(Protocol):
    """Cliente del MCP de Tarjetas (a través del Gateway)."""

    def consultar_tarjetas(self, *, jwt_usuario: str | None, tipo: str | None) -> dict: ...


_DESCRIPCION = (
    "Consulta las tarjetas del cliente autenticado y devuelve un resumen (tipo, marca, "
    "moneda, estado y número de tarjeta) e indica, por tarjeta, si las compras por internet "
    "y las compras en el extranjero están habilitadas o deshabilitadas. Úsala cuando el "
    "cliente pida ver sus tarjetas o pregunte por esos permisos. No recibe números de tarjeta "
    "ni identificadores escritos por el usuario: la identidad proviene del contexto seguro de "
    "la conversación. Es solo lectura: no activa ni desactiva nada."
)


def construir_tool(cliente: McpTarjetasClient, *, jwt_usuario: str | None) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación.

    `jwt_usuario` se captura del contexto de la conversación (no del LLM) y se reenvía al
    MCP vía Gateway en cada invocación.
    """

    def _run(tipo: str | None = None) -> dict:
        return cliente.consultar_tarjetas(jwt_usuario=jwt_usuario, tipo=tipo)

    return StructuredTool.from_function(
        func=_run,
        name="consultar_tarjetas",
        description=_DESCRIPCION,
        args_schema=EntradaConsultarTarjetas,
    )
