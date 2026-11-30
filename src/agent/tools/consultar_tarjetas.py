"""Segunda tool del agente: `consultar_tarjetas` (T016).

Es un cliente del MCP de Tarjetas vía MCP Gateway; NO toca el core ni la tokenización.
La identidad (JWT) viaja en el contexto de seguridad de la conversación, no como argumento
del LLM. La tool NO define parámetros de número de tarjeta / id / nombre (INV-T2, INV-T6, TT2).

Salida y estados según contracts/agent-tool.consultar_cuentas-tarjetas.md.
✅ SEC-003 cerrada ([008]): la salida NO incluye el PAN en claro; lleva una referencia opaca
(`id_ref`) y un PAN enmascarado (`masked`). Los flags NO son sensibles.
"""

from __future__ import annotations

from typing import Protocol

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from src.shared.resultado import a_resultado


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
    "Consulta las tarjetas del cliente autenticado (del contexto seguro de la conversación, "
    "nunca de un identificador escrito por el usuario). Úsala cuando el cliente pida ver sus "
    "tarjetas o pregunte por esos permisos; no la uses para cuentas ni movimientos. Devuelve "
    "`{estado, mensaje, datos}`: `datos.tarjetas` lista, por tarjeta, tipo, marca, moneda, "
    "estado, una referencia (`id_ref`), el número enmascarado (`masked`, p. ej. "
    "'**** ***** ***** 1234') y, "
    "para las compras por internet y en el extranjero, su estado ya resuelto como 'habilitada', "
    "'deshabilitada' o 'no disponible' (no informado). Para referirte a una tarjeta ante el "
    "cliente usa el número enmascarado. `estado` puede ser: `ok`, `sin_tarjetas`, `no_autenticado` "
    "o `error_origen`. Es solo lectura: no activa ni desactiva nada."
)


def construir_tool(cliente: McpTarjetasClient, *, jwt_usuario: str | None) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación.

    `jwt_usuario` se captura del contexto de la conversación (no del LLM) y se reenvía al
    MCP vía Gateway en cada invocación.
    """

    def _run(tipo: str | None = None) -> dict:
        return a_resultado(
            "tarjetas", cliente.consultar_tarjetas(jwt_usuario=jwt_usuario, tipo=tipo)
        )

    return StructuredTool.from_function(
        func=_run,
        name="consultar_tarjetas",
        description=_DESCRIPCION,
        args_schema=EntradaConsultarTarjetas,
    )
