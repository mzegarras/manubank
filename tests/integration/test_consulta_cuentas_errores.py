"""Integración — errores y alcance (T011): E4, E7 del quickstart.

(E6, "fuera de alcance", es responsabilidad del system prompt / LLM, no de la tool;
se valida en la evaluación de tono E6/E8, no aquí.)
"""

from __future__ import annotations

from src.agent.tools.consultar_cuentas import construir_tool
from src.mcp_cuentas.clients.core_cuentas import CoreNoDisponible
from tests.conftest import McpClientFake, emitir_jwt


def test_e4_sin_autenticacion(core_demo):
    tool = construir_tool(McpClientFake(core_demo), jwt_usuario=None)
    salida = tool.invoke({})
    assert salida["resultado"] == "no_autenticado"


def test_e4_jwt_malformado(core_demo):
    tool = construir_tool(McpClientFake(core_demo), jwt_usuario="esto-no-es-un-jwt")
    salida = tool.invoke({})
    assert salida["resultado"] == "no_autenticado"


def test_e7_fallo_de_origen(core_demo):
    class CoreCaido:
        def cuentas_del_usuario(self, **_):
            raise CoreNoDisponible("timeout")

    tool = construir_tool(McpClientFake(CoreCaido()), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    assert salida["resultado"] == "error_origen"
    assert salida["cuentas"] == []
