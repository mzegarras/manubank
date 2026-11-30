"""Contract test de la tool del agente (T008).

Verifica el contrato de `contracts/agent-tool.consultar_cuentas.md`:
- INV-2: solo cuentas del cliente del contexto.
- INV-3: sin contexto válido → no_autenticado y no se consulta el core.
- INV-4: fallo del MCP/origen → error_origen, sin detalles técnicos.
- La entrada NO admite parámetros de número/ id / nombre.
"""

from __future__ import annotations

from src.agent.tools.consultar_cuentas import EntradaConsultarCuentas, construir_tool
from tests.conftest import McpClientFake, emitir_jwt


def test_entrada_solo_admite_tipo():
    campos = set(EntradaConsultarCuentas.model_fields.keys())
    assert campos == {"tipo"}  # sin numero_cuenta / id / nombre (INV-2 / T2)


def test_inv2_solo_cuentas_del_contexto(core_demo):
    tool = construir_tool(McpClientFake(core_demo), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    assert salida["estado"] == "ok"
    assert salida["mensaje"]
    # [008] INV-A1: sin número en claro; cada cuenta expone id_ref opaco + mostrar enmascarado.
    for c in salida["datos"]["cuentas"]:
        assert "numero_cuenta" not in c
        assert c["id_ref"].startswith("acct_")
        assert c["mostrar"].startswith("*** ")


def test_inv3_sin_contexto_no_autenticado(core_demo):
    tool = construir_tool(McpClientFake(core_demo), jwt_usuario=None)
    salida = tool.invoke({})
    assert salida["estado"] == "no_autenticado"
    assert salida["datos"]["cuentas"] == []


def test_inv4_fallo_origen_sin_detalles(core_demo):
    class McpCaido:
        def consultar_cuentas(self, **_):
            # El cliente del MCP traduce el fallo a un resultado, no propaga trazas.
            return {"resultado": "error_origen", "cuentas": []}

    tool = construir_tool(McpCaido(), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    assert salida["estado"] == "error_origen"
    assert salida["datos"]["cuentas"] == []
