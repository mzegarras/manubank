"""Las tools de movimientos exponen el selector `id_ref` y lo reenvían al cliente ([009]).

INV-A1/A3: `id_ref` es opcional y, cuando se pasa, llega al cliente del MCP tal cual; la identidad
viaja por el contexto (jwt_usuario), no como argumento del LLM. Supersede el `numero` de `005`.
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


def test_tool_cuenta_expone_id_ref_y_lo_reenvia():
    cliente = _ClienteCaptura()
    tool = construir_cuenta(cliente, jwt_usuario="jwt-ctx")

    assert "id_ref" in tool.args_schema.model_fields  # INV-A1
    assert "numero" not in tool.args_schema.model_fields  # supersede 005

    tool.func(id_ref="acct_8f3aKe2LpQ9xWz5RtVn7Bc")
    assert cliente.kwargs["id_ref"] == "acct_8f3aKe2LpQ9xWz5RtVn7Bc"
    assert cliente.kwargs["jwt_usuario"] == "jwt-ctx"  # identidad del contexto (INV-A3)


def test_tool_tarjeta_expone_id_ref_y_lo_reenvia():
    cliente = _ClienteCaptura()
    tool = construir_tarjeta(cliente, jwt_usuario="jwt-ctx")

    assert "id_ref" in tool.args_schema.model_fields
    assert "numero" not in tool.args_schema.model_fields

    tool.func(id_ref="card_Qw7eRt2YuI8oPa4SdF6gHj")
    assert cliente.kwargs["id_ref"] == "card_Qw7eRt2YuI8oPa4SdF6gHj"
    assert cliente.kwargs["jwt_usuario"] == "jwt-ctx"
