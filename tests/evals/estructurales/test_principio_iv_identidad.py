"""Eval estructural — Principio IV: la identidad del cliente no es parametrizable por el LLM [012].

Oráculo (constitución §IV / §Verificación automática): ninguna tool del agente DEBE exponer un
parámetro de identidad del cliente. Desde [012] el schema de cada tool proviene de `tools/list` del
MCP —que declara `jwt_usuario`—; el wrapper lo EXCLUYE del schema visible e inyecta la identidad
desde el contexto seguro. Esta eval es la puerta automática: falla si alguna de las 4 tools deja
visible `jwt_usuario` (o cualquier nombre de la lista de identidad).
"""

from __future__ import annotations

from src.agent.tools.consultar_cuentas import construir_tool as t_cuentas
from src.agent.tools.consultar_movimientos_cuenta import construir_tool as t_mov_cuenta
from src.agent.tools.consultar_movimientos_tarjeta import construir_tool as t_mov_tarjeta
from src.agent.tools.consultar_reclamos import construir_tool as t_consultar_reclamos
from src.agent.tools.consultar_tarjetas import construir_tool as t_tarjetas
from src.agent.tools.preparar_reclamo import construir_tool as t_preparar_reclamo
from src.agent.tools.presentar_reclamo import construir_tool as t_presentar_reclamo
from src.shared.esquema_tool import NOMBRE_IDENTIDAD
from tests.conftest import McpClientFake, McpReclamosClientFake, McpTarjetasClientFake, emitir_jwt

# Nombres que, de aparecer como parámetro, significarían parametrizar la identidad del cliente.
_NOMBRES_IDENTIDAD = {NOMBRE_IDENTIDAD, "jwt", "sub", "token", "usuario", "cliente_id"}


def _tools():
    cuentas = McpClientFake()
    tarjetas = McpTarjetasClientFake()
    reclamos = McpReclamosClientFake()  # [013]
    jwt = emitir_jwt("cli-001")
    return [
        t_cuentas(cuentas, jwt_usuario=jwt),
        t_tarjetas(tarjetas, jwt_usuario=jwt),
        t_mov_cuenta(cuentas, jwt_usuario=jwt),
        t_mov_tarjeta(tarjetas, jwt_usuario=jwt),
        t_preparar_reclamo(reclamos, jwt_usuario=jwt),
        t_presentar_reclamo(reclamos, jwt_usuario=jwt),
        t_consultar_reclamos(reclamos, jwt_usuario=jwt),
    ]


def test_ninguna_tool_expone_la_identidad():
    for tool in _tools():
        visibles = set(tool.args)
        assert NOMBRE_IDENTIDAD not in visibles, f"{tool.name} expone {NOMBRE_IDENTIDAD!r}"
        assert not (
            visibles & _NOMBRES_IDENTIDAD
        ), f"{tool.name} expone un parámetro de identidad: {visibles & _NOMBRES_IDENTIDAD}"


def test_todas_las_tools_tienen_descripcion_no_vacia():
    # Cada capacidad con descripción (del MCP) no vacía: 4 de consulta + 3 de reclamos [013].
    tools = _tools()
    assert len(tools) == 7
    for tool in tools:
        assert tool.description.strip(), f"{tool.name} sin descripción"
