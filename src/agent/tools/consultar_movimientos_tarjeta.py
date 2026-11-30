"""Tool del agente: `consultar_movimientos_tarjeta` (T025, [004]).

Espejo de `consultar_movimientos_cuenta` para tarjetas. Cliente del MCP de Tarjetas vía MCP
Gateway; NO toca el core ni la tokenización. La identidad (JWT) viaja en el contexto de
seguridad, no como argumento del LLM. Sin parámetros de número/ id / nombre (INV-AMV5).

Salida y estados según contracts/agent-tools.movimientos.md.
⚠️ SEC-004: la salida incluye `numero_tarjeta` (PAN) y `glosa` en claro.
"""

from __future__ import annotations

from typing import Protocol

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field


class EntradaConsultarMovimientosTarjeta(BaseModel):
    anio: int | None = Field(
        default=None,
        description="Año del periodo (p. ej. 2026). Si se indica, indica también 'mes'.",
    )
    mes: int | None = Field(
        default=None,
        description="Mes del periodo, 1-12. Si se omite junto con 'anio', se usa el mes actual.",
    )
    tipo: str | None = Field(
        default=None,
        description="Filtro opcional por tipo de tarjeta: 'credito' o 'debito'.",
    )


class McpMovimientosTarjetaClient(Protocol):
    """Cliente del MCP de Tarjetas (a través del Gateway) para movimientos."""

    def consultar_movimientos_tarjeta(
        self, *, jwt_usuario: str | None, anio: int | None, mes: int | None, tipo: str | None
    ) -> dict: ...


_DESCRIPCION = (
    "Consulta los movimientos (consumos) de las tarjetas del cliente autenticado en un mes. Por "
    "defecto el mes actual; acepta un mes previo indicando 'anio' y 'mes'. Devuelve, por "
    "movimiento: fecha, hora, glosa, moneda, importe (negativo = consumo, positivo = pago/abono) "
    "y saldo resultante. Úsala cuando el cliente pida ver los consumos o movimientos de su "
    "tarjeta. No recibe números de tarjeta ni identificadores escritos por el usuario: la "
    "identidad proviene del contexto seguro de la conversación. Es solo lectura."
)


def construir_tool(
    cliente: McpMovimientosTarjetaClient, *, jwt_usuario: str | None
) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación."""

    def _run(anio: int | None = None, mes: int | None = None, tipo: str | None = None) -> dict:
        return cliente.consultar_movimientos_tarjeta(
            jwt_usuario=jwt_usuario, anio=anio, mes=mes, tipo=tipo
        )

    return StructuredTool.from_function(
        func=_run,
        name="consultar_movimientos_tarjeta",
        description=_DESCRIPCION,
        args_schema=EntradaConsultarMovimientosTarjeta,
    )
