"""Tool del agente: `consultar_movimientos_cuenta` (T014, [004]).

Cliente del MCP de Cuentas vía MCP Gateway; NO toca el core ni la tokenización. La identidad
(JWT) viaja en el contexto de seguridad de la conversación, no como argumento del LLM.

[005] La tool acepta un selector opcional `numero` (número de cuenta) para acotar a una cuenta
concreta; el MCP valida la pertenencia (INV-AP1/AP2). `numero` es un SELECTOR, no identidad ni
prueba de propiedad. Esto SUPERSEDE INV-AMV5 de 004 (que prohibía el parámetro de número).

Salida y estados según contracts/agent-tools.movimientos-pertenencia.md (añade `no_pertenece`).
⚠️ SEC-004: la salida incluye `numero_cuenta` y `glosa` en claro; además `numero` entra como
entrada del LLM (mismo dato; nota aditiva a SEC-004).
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
    numero: str | None = Field(
        default=None,
        description=(
            "Número de la cuenta a consultar. Indícalo SOLO si el cliente nombra una cuenta "
            "concreta (p. ej. 'los movimientos de mi cuenta 0011-2233-4455-1234'); si no nombra "
            "ninguna, omítelo para ver todas sus cuentas. No lo inventes."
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
        numero: str | None = None,
        desde: int = 0,
    ) -> dict: ...


_DESCRIPCION = (
    "Consulta los movimientos de las cuentas del cliente autenticado en un mes. Por defecto el "
    "mes actual; para un mes previo indica 'anio' (p. ej. 2026) y 'mes' (1-12) juntos; no "
    "consultes meses futuros. Devuelve `{estado, mensaje, datos}`: `datos.movimientos` lista, por "
    "movimiento, fecha, hora, glosa, moneda, importe (negativo = cargo, positivo = abono) y saldo "
    "resultante, y `datos.periodo` el mes consultado. `estado` puede ser: `ok`, `sin_movimientos`, "
    "`periodo_invalido` (mes futuro o inválido), `no_pertenece` (el número indicado no es del "
    "cliente), `no_autenticado` o `error_origen`. Úsala para movimientos/consumos/actividad de "
    "cuenta; para tarjetas usa la herramienta de movimientos de tarjeta. Si el cliente nombra una "
    "cuenta concreta, pasa su número en 'numero' (selector; si no, omítelo y se devuelven todas "
    "sus cuentas); no lo inventes. La identidad proviene del contexto seguro, no del número: el "
    "banco valida que la cuenta sea suya. "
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
        numero: str | None = None,
        desde: int = 0,
    ) -> dict:
        return a_resultado(
            "movimientos",
            cliente.consultar_movimientos_cuenta(
                jwt_usuario=jwt_usuario, anio=anio, mes=mes, tipo=tipo, numero=numero, desde=desde
            ),
        )

    return StructuredTool.from_function(
        func=_run,
        name="consultar_movimientos_cuenta",
        description=_DESCRIPCION,
        args_schema=EntradaConsultarMovimientosCuenta,
    )
