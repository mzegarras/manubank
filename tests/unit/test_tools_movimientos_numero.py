"""Las tools de movimientos exponen el selector `numero` y lo reenvían al cliente (T008/T018, [005]).

INV-AP1/AP2: `numero` es opcional y, cuando se pasa, llega al cliente del MCP tal cual; la identidad
viaja por el contexto (jwt_usuario), no como argumento del LLM.
"""

from __future__ import annotations

from src.agent.tools.consultar_movimientos_cuenta import construir_tool as construir_cuenta
from src.agent.tools.consultar_movimientos_tarjeta import construir_tool as construir_tarjeta


class _ClienteCaptura:
    def __init__(self) -> None:
        self.kwargs: dict | None = None

    def consultar_movimientos_cuenta(self, **kwargs) -> dict:
        self.kwargs = kwargs
        return {"resultado": "ok", "periodo": None, "movimientos": []}

    def consultar_movimientos_tarjeta(self, **kwargs) -> dict:
        self.kwargs = kwargs
        return {"resultado": "ok", "periodo": None, "movimientos": []}


def test_tool_cuenta_expone_numero_y_lo_reenvia():
    cliente = _ClienteCaptura()
    tool = construir_cuenta(cliente, jwt_usuario="jwt-ctx")

    assert "numero" in tool.args_schema.model_fields  # INV-AP1

    tool.func(numero="0011-2233-4455-1234")
    assert cliente.kwargs["numero"] == "0011-2233-4455-1234"
    assert cliente.kwargs["jwt_usuario"] == "jwt-ctx"  # identidad del contexto (INV-AP2)


def test_tool_tarjeta_expone_numero_y_lo_reenvia():
    cliente = _ClienteCaptura()
    tool = construir_tarjeta(cliente, jwt_usuario="jwt-ctx")

    assert "numero" in tool.args_schema.model_fields

    tool.func(numero="4111-1111-1111-1234")
    assert cliente.kwargs["numero"] == "4111-1111-1111-1234"
    assert cliente.kwargs["jwt_usuario"] == "jwt-ctx"
