"""Tool del agente: `consultar_movimientos_cuenta` (T014, [004]).

Cliente del MCP de Cuentas vía MCP Gateway; NO toca el core ni la tokenización. La identidad
(JWT) viaja en el contexto de seguridad de la conversación, no como argumento del LLM.

[009] La tool acepta un selector opcional `id_ref` (la referencia opaca de una cuenta obtenida en
una consulta previa) para acotar a una cuenta concreta; el MCP lo **resuelve** y valida la
pertenencia. Es un SELECTOR, no identidad ni prueba de propiedad. **Supersede** el `numero` en claro
de `005` (tras `008` el agente ya no dispone del número).

Salida y estados según contracts/agent-tool.movimientos-idref.md.
⚠️ SEC-004: la salida de movimientos sigue incluyendo `numero_cuenta` y `glosa` en claro (fuera de
alcance de `009`); el selector de entrada ya NO es el número en claro, sino el `id_ref` opaco.
"""

from __future__ import annotations

from typing import Protocol

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from src.shared.resultado import a_resultado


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
    id_ref: str | None = Field(
        default=None,
        description=(
            "Referencia de la cuenta a consultar: el `id_ref` que devolvió una consulta previa de "
            "cuentas (p. ej. 'acct_...'). Indícalo SOLO si el cliente se refiere a una cuenta "
            "concreta que ya listaste; si no, omítelo para ver todas sus cuentas. No inventes ni "
            "construyas referencias: usa tal cual el `id_ref` que recibiste."
        ),
    )
    desde: int = Field(
        default=0,
        description=(
            "Desplazamiento de paginación: nº de movimientos ya mostrados de este mismo periodo. "
            "Déjalo en 0 en la primera consulta. Para ver el resto cuando `datos.hay_mas` es "
            "verdadero, vuelve a llamar con 'desde' igual a cuántos llevas mostrados (p. ej. 10, "
            "luego 20). No es identidad ni prueba de propiedad; no lo inventes."
        ),
    )


class McpMovimientosCuentaClient(Protocol):
    """Cliente del MCP de Cuentas (a través del Gateway) para movimientos."""

    def consultar_movimientos_cuenta(
        self,
        *,
        jwt_usuario: str | None,
        anio: int | None,
        mes: int | None,
        tipo: str | None,
        id_ref: str | None = None,
        desde: int = 0,
    ) -> dict: ...


_DESCRIPCION = (
    "Consulta los movimientos de las cuentas del cliente autenticado en un mes. Por defecto el "
    "mes actual; para un mes previo indica 'anio' (p. ej. 2026) y 'mes' (1-12) juntos; no "
    "consultes meses futuros. Devuelve `{estado, mensaje, datos}`: `datos.movimientos` lista, por "
    "movimiento, fecha, hora, glosa, moneda, importe (negativo = cargo, positivo = abono) y saldo "
    "resultante, y `datos.periodo` el mes consultado. `estado` puede ser: `ok`, `sin_movimientos`, "
    "`periodo_invalido` (mes futuro o inválido), `no_pertenece` (la cuenta referida no es del "
    "cliente o la referencia ya no es válida), `no_autenticado` o `error_origen`. Úsala para "
    "movimientos/consumos/actividad de cuenta; para tarjetas usa la herramienta de movimientos de "
    "tarjeta. Si el cliente se refiere a una cuenta concreta que ya listaste, pasa su `id_ref` en "
    "'id_ref' (selector; si no, omítelo y se devuelven todas sus cuentas); no inventes referencias. "
    "La identidad proviene del contexto seguro, no de la referencia: el banco valida que la cuenta "
    "sea suya. Si el estado es `no_pertenece`, la referencia pudo caducar: vuelve a consultar las "
    "cuentas para obtener una fresca. "
    "Devuelve como máximo los 10 movimientos más recientes del periodo; `datos.total` es el total "
    "y `datos.hay_mas` indica si quedan más. Si `datos.hay_mas` es verdadero, ofrece al cliente ver "
    "el resto y, cuando lo acepte, vuelve a llamar con 'desde' igual a cuántos ya mostraste (p. ej. "
    "10, luego 20); no reordenes ni descartes movimientos por tu cuenta. Si `datos.periodo_asumido` "
    "es verdadero (el cliente no indicó mes), confirma en tu respuesta el mes y año de "
    "`datos.periodo`. Es solo lectura."
)


def construir_tool(
    cliente: McpMovimientosCuentaClient, *, jwt_usuario: str | None
) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación.

    `jwt_usuario` se captura del contexto (no del LLM) y se reenvía al MCP vía Gateway.
    """

    def _run(
        anio: int | None = None,
        mes: int | None = None,
        tipo: str | None = None,
        id_ref: str | None = None,
        desde: int = 0,
    ) -> dict:
        return a_resultado(
            "movimientos",
            cliente.consultar_movimientos_cuenta(
                jwt_usuario=jwt_usuario, anio=anio, mes=mes, tipo=tipo, id_ref=id_ref, desde=desde
            ),
        )

    return StructuredTool.from_function(
        func=_run,
        name="consultar_movimientos_cuenta",
        description=_DESCRIPCION,
        args_schema=EntradaConsultarMovimientosCuenta,
    )
