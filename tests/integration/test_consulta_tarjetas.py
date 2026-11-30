"""Integración — flujo de tarjetas (T009): E1, E4, E5, E6, E8 del quickstart.

(E7 "fuera de alcance / solo lectura" a nivel conversacional es responsabilidad del system
prompt / LLM; aquí se verifica el invariante estructural de que la tool no expone acciones de
escritura — ver el contract test INV-T6.)
"""

from __future__ import annotations

from src.agent.tools.consultar_tarjetas import construir_tool
from src.mcp_tarjetas.clients.core_tarjetas import CoreNoDisponible
from tests.conftest import McpTarjetasClientFake, emitir_jwt


def test_e1_cliente_con_tarjetas(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    assert salida["estado"] == "ok"
    assert len(salida["datos"]["tarjetas"]) == 2
    credito = next(t for t in salida["datos"]["tarjetas"] if t["tipo"] == "credito")
    assert credito["marca"] == "visa"
    assert credito["moneda"] == "PEN"
    assert credito["estado"] == "activa"


def test_e4_no_devuelve_tarjetas_de_terceros(core_demo_tarjetas):
    # cli-002 no tiene tarjetas; aunque "pida" las de otro, solo ve lo suyo.
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-002")
    )
    salida = tool.invoke({})
    assert salida["estado"] == "sin_tarjetas"
    assert salida["datos"]["tarjetas"] == []


def test_e5_sin_autenticacion(core_demo_tarjetas):
    tool = construir_tool(McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=None)
    salida = tool.invoke({})
    assert salida["estado"] == "no_autenticado"


def test_e5_jwt_malformado(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario="esto-no-es-un-jwt"
    )
    salida = tool.invoke({})
    assert salida["estado"] == "no_autenticado"


def test_e6_cliente_sin_tarjetas(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-002")
    )
    salida = tool.invoke({})
    assert salida["estado"] == "sin_tarjetas"


def test_e8_fallo_de_origen(core_demo_tarjetas):
    class CoreCaido:
        def tarjetas_del_usuario(self, **_):
            raise CoreNoDisponible("timeout")

    tool = construir_tool(McpTarjetasClientFake(CoreCaido()), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    assert salida["estado"] == "error_origen"
    assert salida["datos"]["tarjetas"] == []
