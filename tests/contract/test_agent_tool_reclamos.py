"""Contrato de las tools del agente de Reclamos [013] — INV-AR*
(specs/013-gestion-reclamos/contracts/agent-tool.reclamos.md).

La descripción y el schema provienen de `tools/list` del MCP; el wrapper excluye `jwt_usuario` e
inyecta la identidad, y transforma la salida a `{estado, mensaje, datos}`.
"""

from __future__ import annotations

from src.agent.tools.consultar_reclamos import construir_tool as t_consultar
from src.agent.tools.preparar_reclamo import construir_tool as t_preparar
from src.agent.tools.presentar_reclamo import construir_tool as t_presentar
from src.shared.esquema_tool import NOMBRE_IDENTIDAD
from tests.conftest import McpReclamosClientFake, emitir_jwt

_JWT = emitir_jwt("cli-001")


def _tools(cliente):
    return [
        t_preparar(cliente, jwt_usuario=_JWT),
        t_presentar(cliente, jwt_usuario=_JWT),
        t_consultar(cliente, jwt_usuario=_JWT),
    ]


# INV-AR1 — ninguna tool expone la identidad.
def test_ninguna_tool_expone_jwt():
    for tool in _tools(McpReclamosClientFake()):
        assert NOMBRE_IDENTIDAD not in set(tool.args), f"{tool.name} expone {NOMBRE_IDENTIDAD}"


# INV-AR* — las tres tienen descripción no vacía (fuente única, Principio II).
def test_tres_tools_con_descripcion():
    tools = _tools(McpReclamosClientFake())
    assert {t.name for t in tools} == {
        "preparar_reclamo",
        "presentar_reclamo",
        "consultar_reclamos",
    }
    for tool in tools:
        assert tool.description.strip()


# INV-AR2/AR3 — la salida cumple {estado, mensaje, datos} con estados aditivos.
def test_salida_forma_estado_mensaje_datos(core_reclamos_demo):
    cliente = McpReclamosClientFake(core_reclamos_demo)
    consultar = t_consultar(cliente, jwt_usuario=emitir_jwt("cli-002"))
    salida = consultar.func()  # cli-002 no tiene reclamos
    assert set(salida.keys()) == {"estado", "mensaje", "datos"}
    assert salida["estado"] == "sin_reclamos"
    assert salida["mensaje"]


# INV-AR8 — la salida no expone el número de producto.
def test_salida_sin_numero_de_producto(core_reclamos_demo):
    cliente = McpReclamosClientFake(core_reclamos_demo)
    consultar = t_consultar(cliente, jwt_usuario=_JWT)
    salida = consultar.func()
    texto = str(salida).lower()
    assert "numero_cuenta" not in texto and "numero_tarjeta" not in texto
