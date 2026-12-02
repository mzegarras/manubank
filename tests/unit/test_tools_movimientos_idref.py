"""Las tools de movimientos exponen el selector `id_ref` y lo reenvían al cliente ([009]).

INV-A1/A3: `id_ref` es opcional y, cuando se pasa, llega al cliente del MCP tal cual; la identidad
viaja por el contexto (jwt_usuario), no como argumento del LLM. Supersede el `numero` de `005`.
"""

from __future__ import annotations

from src.agent.tools.consultar_movimientos_cuenta import construir_tool as construir_cuenta
from src.agent.tools.consultar_movimientos_tarjeta import construir_tool as construir_tarjeta
from tests.conftest import McpClientFake, McpTarjetasClientFake


class _CapturaCuenta(McpClientFake):
    # [012] Hereda listar_tools() (definiciones del MCP real) y captura los argumentos de invocar.
    def invocar(self, nombre_base, argumentos):
        self.kwargs = argumentos
        return {"resultado": "ok", "periodo": None, "movimientos": []}


class _CapturaTarjeta(McpTarjetasClientFake):
    def invocar(self, nombre_base, argumentos):
        self.kwargs = argumentos
        return {"resultado": "ok", "periodo": None, "movimientos": []}


def test_tool_cuenta_expone_id_ref_y_lo_reenvia():
    cliente = _CapturaCuenta()
    tool = construir_cuenta(cliente, jwt_usuario="jwt-ctx")

    assert "id_ref" in tool.args  # INV-A1 ([012] schema del MCP)
    assert "numero" not in tool.args  # supersede 005
    assert "jwt_usuario" not in tool.args  # identidad nunca visible (Principio IV)

    tool.func(id_ref="acct_8f3aKe2LpQ9xWz5RtVn7Bc")
    assert cliente.kwargs["id_ref"] == "acct_8f3aKe2LpQ9xWz5RtVn7Bc"
    assert cliente.kwargs["jwt_usuario"] == "jwt-ctx"  # identidad del contexto (INV-A3)


def test_tool_tarjeta_expone_id_ref_y_lo_reenvia():
    cliente = _CapturaTarjeta()
    tool = construir_tarjeta(cliente, jwt_usuario="jwt-ctx")

    assert "id_ref" in tool.args
    assert "numero" not in tool.args
    assert "jwt_usuario" not in tool.args

    tool.func(id_ref="card_Qw7eRt2YuI8oPa4SdF6gHj")
    assert cliente.kwargs["id_ref"] == "card_Qw7eRt2YuI8oPa4SdF6gHj"
    assert cliente.kwargs["jwt_usuario"] == "jwt-ctx"
