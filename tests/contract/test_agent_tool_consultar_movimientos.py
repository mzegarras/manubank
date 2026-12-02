"""Contract test de la tool del agente `consultar_movimientos_cuenta` (T005, [004]).

Verifica las invariantes INV-AMV* de contracts/agent-tools.movimientos.md (caso cuenta).
El caso de tarjeta se añade en US2 (T018).
"""

from __future__ import annotations

from src.agent.tools.consultar_movimientos_cuenta import construir_tool
from src.agent.tools.consultar_movimientos_tarjeta import (
    construir_tool as construir_tool_tarjeta,
)
from src.mcp_cuentas.clients.core_cuentas import CoreNoDisponible
from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt

REF_AHORROS = "0011-2233-4455-1234"
REF_CREDITO = "4111-1111-1111-1234"


def test_inv_amv2_solo_movimientos_del_sub(core_demo_movimientos_cuenta):
    """INV-AMV2: los movimientos devueltos son del `sub` del contexto."""
    tool = construir_tool(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    assert salida["estado"] == "ok"
    assert salida["datos"]["movimientos"]
    assert all(m["numero_cuenta"] == REF_AHORROS for m in salida["datos"]["movimientos"])


def test_inv_amv3_sin_contexto_no_autenticado(core_demo_movimientos_cuenta):
    """INV-AMV3: sin contexto válido ⇒ no_autenticado y no se consulta."""
    tool = construir_tool(McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=None)
    salida = tool.invoke({})
    assert salida["estado"] == "no_autenticado"
    assert salida["datos"]["movimientos"] == []


def test_inv_amv4_error_origen_sin_detalles(core_demo_movimientos_cuenta):
    """INV-AMV4: un fallo del origen se mapea a error_origen."""

    class CoreFalla:
        def cuentas_del_usuario(self, **_):
            return []

        def movimientos_de_cuenta(self, **_):
            raise CoreNoDisponible("boom")

    tool = construir_tool(McpClientFake(CoreFalla()), jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    assert salida["estado"] == "error_origen"
    assert salida["datos"]["movimientos"] == []


def test_inv_ap1_ap4_amv7_selector_numero_y_solo_lectura(core_demo_movimientos_cuenta):
    """[005] INV-AP1/AP4 (supersede INV-AMV5): la tool acepta `id_ref` como selector opcional.

    [012] El schema viene de `tools/list` del MCP: el conjunto de campos visibles es exactamente
    {anio, mes, tipo, id_ref, desde} — sin id de cliente, sin `jwt_usuario`, sin mutación (INV-AMV7).
    """
    tool = construir_tool(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )
    campos = set(tool.args)
    # [007] incluye `desde` (selector de continuación de paginación, no identidad).
    assert campos == {"anio", "mes", "tipo", "id_ref", "desde"}
    assert "jwt_usuario" not in tool.args
    assert tool.args["id_ref"].get("default") is None
    assert tool.args["desde"].get("default") == 0


def test_inv_amv6_por_defecto_mes_actual(core_demo_movimientos_cuenta):
    """INV-AMV6: sin anio/mes se consulta el mes actual (2026-11 por el reloj inyectado)."""
    tool = construir_tool(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 11}
    assert all(m["fecha"].startswith("2026-11") for m in salida["datos"]["movimientos"])


# --- Caso tarjeta (US2, T018): mismas invariantes para la tool de movimientos de tarjeta ---


def test_inv_amv2_tarjeta_solo_movimientos_del_sub(core_demo_movimientos_tarjeta):
    tool = construir_tool_tarjeta(
        McpTarjetasClientFake(core_demo_movimientos_tarjeta), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    assert salida["estado"] == "ok"
    assert all(m["numero_tarjeta"] == REF_CREDITO for m in salida["datos"]["movimientos"])


def test_inv_amv3_tarjeta_sin_contexto_no_autenticado(core_demo_movimientos_tarjeta):
    tool = construir_tool_tarjeta(
        McpTarjetasClientFake(core_demo_movimientos_tarjeta), jwt_usuario=None
    )
    assert tool.invoke({})["estado"] == "no_autenticado"


def test_inv_ap1_ap4_amv7_tarjeta_selector_numero(core_demo_movimientos_tarjeta):
    """[005] INV-AP1/AP4 (supersede INV-AMV5) para la tool de tarjeta ([012] schema del MCP)."""
    tool = construir_tool_tarjeta(
        McpTarjetasClientFake(core_demo_movimientos_tarjeta), jwt_usuario=emitir_jwt("cli-001")
    )
    campos = set(tool.args)
    # [007] incluye `desde` (selector de continuación de paginación, no identidad).
    assert campos == {"anio", "mes", "tipo", "id_ref", "desde"}
    assert "jwt_usuario" not in tool.args
    assert tool.args["id_ref"].get("default") is None
    assert tool.args["desde"].get("default") == 0


def test_inv_amv6_tarjeta_por_defecto_mes_actual(core_demo_movimientos_tarjeta):
    tool = construir_tool_tarjeta(
        McpTarjetasClientFake(core_demo_movimientos_tarjeta), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 11}
    assert all(m["fecha"].startswith("2026-11") for m in salida["datos"]["movimientos"])
