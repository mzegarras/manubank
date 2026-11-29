"""Contract test de la tool del agente para tarjetas (T007, T023).

Verifica el contrato de `contracts/agent-tool.consultar_tarjetas.md`:
- INV-T2: solo tarjetas del cliente del contexto.
- INV-T3: sin contexto válido → no_autenticado y no se consulta el core.
- INV-T4: fallo del MCP/origen → error_origen, sin detalles técnicos.
- INV-T5: cada tarjeta reporta ambos flags (tri-estado), sin inventar default.
- INV-T6: la entrada NO admite parámetros de número/ id / nombre (solo `tipo`).
"""

from __future__ import annotations

from src.agent.tools.consultar_tarjetas import EntradaConsultarTarjetas, construir_tool
from tests.conftest import McpTarjetasClientFake, emitir_jwt


def test_entrada_solo_admite_tipo():
    campos = set(EntradaConsultarTarjetas.model_fields.keys())
    assert campos == {"tipo"}  # sin numero_tarjeta / id / nombre (INV-T6 / TT2)


def test_inv_t2_solo_tarjetas_del_contexto(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    assert salida["resultado"] == "ok"
    assert all(t["numero_tarjeta"].startswith(("4111", "5500")) for t in salida["tarjetas"])


def test_inv_t3_sin_contexto_no_autenticado(core_demo_tarjetas):
    tool = construir_tool(McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=None)
    salida = tool.invoke({})
    assert salida["resultado"] == "no_autenticado"
    assert salida["tarjetas"] == []


def test_inv_t4_fallo_origen_sin_detalles():
    class McpCaido:
        def consultar_tarjetas(self, **_):
            return {"resultado": "error_origen", "tarjetas": []}

    tool = construir_tool(McpCaido(), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    assert salida["resultado"] == "error_origen"
    assert salida["tarjetas"] == []


def test_inv_t5_cada_tarjeta_reporta_ambos_flags(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    for tarjeta in salida["tarjetas"]:
        # Ambos flags SIEMPRE presentes; valor ∈ {True, False, None} (tri-estado).
        assert "compras_internet" in tarjeta
        assert "compras_extranjero" in tarjeta
        assert tarjeta["compras_internet"] in (True, False, None)
        assert tarjeta["compras_extranjero"] in (True, False, None)


def test_inv_t6_filtra_por_tipo(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({"tipo": "credito"})
    assert salida["resultado"] == "ok"
    assert all(t["tipo"] == "credito" for t in salida["tarjetas"])
