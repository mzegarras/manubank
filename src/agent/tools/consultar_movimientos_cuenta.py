"""Tool del agente: `consultar_movimientos_cuenta` (T014, [004]).

Cliente del MCP de Cuentas vía MCP Gateway; NO toca el core ni la tokenización. La identidad
(JWT) viaja en el contexto de seguridad de la conversación, no como argumento del LLM. La tool
NO define parámetros de número de cuenta / id / nombre (INV-AMV5); solo `anio`, `mes` y `tipo`.

Salida y estados según contracts/agent-tools.movimientos.md.
⚠️ SEC-004: la salida incluye `numero_cuenta` y `glosa` en claro.
"""

from __future__ import annotations

from typing import Protocol

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field


class EntradaConsultarMovimientosCuenta(BaseModel):
    # Parámetros permitidos: periodo (opcional) y filtro por tipo. Sin número/ id / nombre.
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
        description="Filtro opcional por tipo de cuenta: 'ahorros' o 'corriente'.",
    )


class McpMovimientosCuentaClient(Protocol):
    """Cliente del MCP de Cuentas (a través del Gateway) para movimientos."""

    def consultar_movimientos_cuenta(
        self, *, jwt_usuario: str | None, anio: int | None, mes: int | None, tipo: str | None
    ) -> dict: ...


_DESCRIPCION = (
    "Consulta los movimientos de las cuentas del cliente autenticado en un mes. Por defecto el "
    "mes actual; acepta un mes previo indicando 'anio' y 'mes'. Devuelve, por movimiento: fecha, "
    "hora, glosa, moneda, importe (negativo = cargo, positivo = abono) y saldo resultante. Úsala "
    "cuando el cliente pida ver sus movimientos, consumos o actividad de cuenta. No recibe números "
    "de cuenta ni identificadores escritos por el usuario: la identidad proviene del contexto "
    "seguro de la conversación. Es solo lectura."
)


def construir_tool(
    cliente: McpMovimientosCuentaClient, *, jwt_usuario: str | None
) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación.

    `jwt_usuario` se captura del contexto (no del LLM) y se reenvía al MCP vía Gateway.
    """

    def _run(anio: int | None = None, mes: int | None = None, tipo: str | None = None) -> dict:
        return cliente.consultar_movimientos_cuenta(
            jwt_usuario=jwt_usuario, anio=anio, mes=mes, tipo=tipo
        )

    return StructuredTool.from_function(
        func=_run,
        name="consultar_movimientos_cuenta",
        description=_DESCRIPCION,
        args_schema=EntradaConsultarMovimientosCuenta,
    )
