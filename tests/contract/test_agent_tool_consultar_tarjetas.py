"""Contract test de la tool del agente para tarjetas (T007, T023).

Verifica el contrato de `contracts/agent-tool.consultar_tarjetas.md`:
- INV-T2: solo tarjetas del cliente del contexto.
- INV-T3: sin contexto válido → no_autenticado y no se consulta el core.
- INV-T4: fallo del MCP/origen → error_origen, sin detalles técnicos.
- INV-T5: cada tarjeta reporta ambos flags (tri-estado), sin inventar default.
- INV-T6: la entrada NO admite parámetros de número/ id / nombre (solo `tipo`).
"""

from __future__ import annotations

from src.agent.tools.consultar_tarjetas import construir_tool
from tests.conftest import McpTarjetasClientFake, emitir_jwt


def test_entrada_solo_admite_tipo():
    # [012] El schema viene de `tools/list` del MCP; solo `tipo` es visible y NUNCA `jwt_usuario`.
    tool = construir_tool(McpTarjetasClientFake(), jwt_usuario=None)
    campos = set(tool.args)
    assert campos == {
        "tipo"
    }  # sin numero_tarjeta / id / nombre ni jwt_usuario (INV-T6 / INV-A2/A3)
    assert "jwt_usuario" not in tool.args


def test_inv_t2_solo_tarjetas_del_contexto(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    assert salida["estado"] == "ok"
    assert salida["mensaje"]
    # [008] INV-A1: sin PAN en claro; cada tarjeta expone id_ref opaco + mostrar enmascarado.
    for t in salida["datos"]["tarjetas"]:
        assert "numero_tarjeta" not in t
        assert t["id_ref"].startswith("card_")
        assert t["masked"].startswith("**** ")


def test_inv_t3_sin_contexto_no_autenticado(core_demo_tarjetas):
    tool = construir_tool(McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=None)
    salida = tool.invoke({})
    assert salida["estado"] == "no_autenticado"
    assert salida["datos"]["tarjetas"] == []


def test_inv_t4_fallo_origen_sin_detalles():
    class McpCaido(McpTarjetasClientFake):
        # [012] Hereda listar_tools() (definiciones del MCP real) y solo falla al invocar.
        def invocar(self, nombre_base, argumentos):
            return {"resultado": "error_origen", "tarjetas": []}

    tool = construir_tool(McpCaido(), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    assert salida["estado"] == "error_origen"
    assert salida["datos"]["tarjetas"] == []


def test_inv_t5_cada_tarjeta_reporta_ambos_flags(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    etiquetas = ("habilitada", "deshabilitada", "no disponible")
    for tarjeta in salida["datos"]["tarjetas"]:
        # Ambos flags SIEMPRE presentes; normalizados a texto (Principio VII), sin inventar default.
        assert "compras_internet" in tarjeta
        assert "compras_extranjero" in tarjeta
        assert tarjeta["compras_internet"] in etiquetas
        assert tarjeta["compras_extranjero"] in etiquetas


def test_inv_t6_filtra_por_tipo(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({"tipo": "credito"})
    assert salida["estado"] == "ok"
    assert all(t["tipo"] == "credito" for t in salida["datos"]["tarjetas"])
