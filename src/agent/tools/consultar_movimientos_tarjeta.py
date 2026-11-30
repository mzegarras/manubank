"""Tool del agente: `consultar_movimientos_tarjeta` (T025, [004]).

Espejo de `consultar_movimientos_cuenta` para tarjetas. Cliente del MCP de Tarjetas vía MCP
Gateway; NO toca el core ni la tokenización. La identidad (JWT) viaja en el contexto de
seguridad, no como argumento del LLM.

[005] Acepta un selector opcional `numero` (número de tarjeta) para acotar a una tarjeta concreta;
el MCP valida la pertenencia (INV-AP1/AP2). `numero` es un SELECTOR, no identidad. Esto SUPERSEDE
INV-AMV5 de 004.

Salida y estados según contracts/agent-tools.movimientos-pertenencia.md (añade `no_pertenece`).
⚠️ SEC-004: la salida incluye `numero_tarjeta` (PAN) y `glosa` en claro; además `numero` entra como
entrada del LLM (mismo dato; nota aditiva a SEC-004).
"""

from __future__ import annotations

from typing import Protocol

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from src.shared.resultado import a_resultado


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
    numero: str | None = Field(
        default=None,
        description=(
            "Número de la tarjeta a consultar. Indícalo SOLO si el cliente nombra una tarjeta "
            "concreta (p. ej. 'los consumos de mi tarjeta 4111-1111-1111-1234'); si no nombra "
            "ninguna, omítelo para ver todas sus tarjetas. No lo inventes."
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


class McpMovimientosTarjetaClient(Protocol):
    """Cliente del MCP de Tarjetas (a través del Gateway) para movimientos."""

    def consultar_movimientos_tarjeta(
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
    "Consulta los movimientos (consumos) de las tarjetas del cliente autenticado en un mes. Por "
    "defecto el mes actual; para un mes previo indica 'anio' (p. ej. 2026) y 'mes' (1-12) juntos; "
    "no consultes meses futuros. Devuelve `{estado, mensaje, datos}`: `datos.movimientos` lista, "
    "por movimiento, fecha, hora, glosa, moneda, importe (negativo = consumo, positivo = "
    "pago/abono) y saldo resultante, y `datos.periodo` el mes consultado. `estado` puede ser: "
    "`ok`, `sin_movimientos`, `periodo_invalido`, `no_pertenece`, `no_autenticado` o "
    "`error_origen`. Úsala para consumos/movimientos de tarjeta; para cuentas usa la herramienta "
    "de movimientos de cuenta. Si el cliente nombra una tarjeta concreta, pasa su número en "
    "'numero' (selector; si no, omítelo); no lo inventes. La identidad proviene del contexto "
    "seguro, no del número: el banco valida que la tarjeta sea suya. "
    "Devuelve como máximo los 10 movimientos más recientes del periodo; `datos.total` es el total "
    "y `datos.hay_mas` indica si quedan más. Si `datos.hay_mas` es verdadero, ofrece al cliente ver "
    "el resto y, cuando lo acepte, vuelve a llamar con 'desde' igual a cuántos ya mostraste (p. ej. "
    "10, luego 20); no reordenes ni descartes movimientos por tu cuenta. Si `datos.periodo_asumido` "
    "es verdadero (el cliente no indicó mes), confirma en tu respuesta el mes y año de "
    "`datos.periodo`. Es solo lectura."
)


def construir_tool(
    cliente: McpMovimientosTarjetaClient, *, jwt_usuario: str | None
) -> StructuredTool:
    """Crea la tool LangChain ligada al contexto de seguridad de la conversación."""

    def _run(
        anio: int | None = None,
        mes: int | None = None,
        tipo: str | None = None,
        numero: str | None = None,
        desde: int = 0,
    ) -> dict:
        return a_resultado(
            "movimientos",
            cliente.consultar_movimientos_tarjeta(
                jwt_usuario=jwt_usuario, anio=anio, mes=mes, tipo=tipo, numero=numero, desde=desde
            ),
        )

    return StructuredTool.from_function(
        func=_run,
        name="consultar_movimientos_tarjeta",
        description=_DESCRIPCION,
        args_schema=EntradaConsultarMovimientosTarjeta,
    )
