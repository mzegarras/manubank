"""Tool del agente: `confirmar_pago` ([019]).

A diferencia del resto de wrappers (routing puro, [012]), este **compone** el routing con la
**interacción de autorización del cliente** (`src/agent/autorizacion/interaccion_stepup.py`): la URL de
`requiere_autorizacion` y el *loop* de *polling* viven en código del cliente, nunca en el LLM
(desviación justificada en plan.md → Complexity Tracking; contracts/cliente-autorizacion.md).

La descripción y el schema siguen viniendo de `tools/list` del MCP (Principio II); aquí solo se
envuelve el `_run` del routing para conducir la autorización antes de devolver el resultado terminal.
"""

from __future__ import annotations

from langchain_core.tools import StructuredTool

from src.agent.autorizacion.interaccion_stepup import InteraccionIO, conducir_autorizacion
from src.agent.clients.definicion import ClienteMcp
from src.agent.tools.fabrica import construir_tool_mcp
from src.shared.config import Config, cargar_config

NOMBRE_AGENTE = "confirmar_pago"
NOMBRE_BASE_MCP = "confirmar_pago_tool"
CAPACIDAD = "pagos"


def construir_tool(
    cliente: ClienteMcp,
    *,
    jwt_usuario: str | None,
    config: Config | None = None,
    io: InteraccionIO | None = None,
) -> StructuredTool:
    """Crea la tool `confirmar_pago` envolviendo el routing con la interacción de autorización.

    `io` permite inyectar la E/S del cliente en pruebas (por defecto, stdin/navegador/espera reales).
    """
    config = config or cargar_config()
    base = construir_tool_mcp(
        cliente,
        nombre_base=NOMBRE_BASE_MCP,
        capacidad=CAPACIDAD,
        nombre_agente=NOMBRE_AGENTE,
        jwt_usuario=jwt_usuario,
    )

    def _run(**kwargs) -> dict:
        # Cada invocación de `base.func` llama a `confirmar_pago` con el mismo payment_id: la primera
        # obtiene la URL; las siguientes son el *polling*. La URL no se expone al LLM (INV-CA7).
        return conducir_autorizacion(
            lambda: base.func(**kwargs),
            dominios=config.pago_dominios_permitidos,
            poll_seg=config.pago_poll_seg,
            poll_max_seg=config.pago_poll_max_seg,
            io=io,
        )

    return StructuredTool.from_function(
        func=_run,
        name=base.name,
        description=base.description,
        args_schema=base.args_schema,
    )
