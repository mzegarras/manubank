"""Contract test de la tool del agente `consultar_movimientos_cuenta` (T005, [004]).

Verifica las invariantes INV-AMV* de contracts/agent-tools.movimientos.md (caso cuenta).
El caso de tarjeta se añade en US2 (T018).
"""

from __future__ import annotations

from decimal import Decimal

from src.agent.tools.consultar_cuentas import construir_tool as construir_cuentas
from src.agent.tools.consultar_movimientos_cuenta import construir_tool
from src.agent.tools.consultar_movimientos_tarjeta import (
    construir_tool as construir_tool_tarjeta,
)
from src.agent.tools.consultar_tarjetas import construir_tool as construir_tarjetas
from src.mcp_cuentas.clients.core_cuentas import CoreNoDisponible
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt

REF_AHORROS = "0011-2233-4455-1234"
REF_CREDITO = "4111-1111-1111-1234"


def _id_ref_cuenta(cliente, jwt):
    return construir_cuentas(cliente, jwt_usuario=jwt).invoke({})["datos"]["cuentas"][0]["id_ref"]


def _id_ref_tarjeta(cliente, jwt):
    return construir_tarjetas(cliente, jwt_usuario=jwt).invoke({})["datos"]["tarjetas"][0]["id_ref"]


def test_inv_amv2_solo_movimientos_del_sub(core_demo_movimientos_cuenta):
    """INV-AMV2: los movimientos devueltos son del `sub` del contexto."""
    cliente = McpClientFake(core_demo_movimientos_cuenta)
    jwt = emitir_jwt("cli-001")
    salida = construir_tool(cliente, jwt_usuario=jwt).invoke(
        {"id_ref": _id_ref_cuenta(cliente, jwt)}
    )
    assert salida["estado"] == "ok"
    assert salida["datos"]["movimientos"]
    # [SEC-004] el número de cuenta ya no viaja en el detalle; no debe aparecer en la salida.
    assert all("numero_cuenta" not in m for m in salida["datos"]["movimientos"])


def test_inv_amv3_sin_contexto_no_autenticado(core_demo_movimientos_cuenta):
    """INV-AMV3: sin contexto válido ⇒ no_autenticado y no se consulta."""
    tool = construir_tool(McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=None)
    salida = tool.invoke({})
    assert salida["estado"] == "no_autenticado"
    assert salida["datos"]["movimientos"] == []


def test_inv_amv4_error_origen_sin_detalles(core_demo_movimientos_cuenta):
    """INV-AMV4: un fallo del origen al pedir movimientos se mapea a error_origen."""

    class CoreFalla:
        # Entrega la cuenta para listar/validar pertenencia y falla solo al pedir movimientos.
        def cuentas_del_usuario(self, **_):
            return [
                Cuenta(
                    numero_cuenta=REF_AHORROS,
                    tipo=TipoCuenta.ahorros,
                    moneda="PEN",
                    saldo_disponible=Decimal(0),
                    estado=EstadoCuenta.activa,
                )
            ]

        def movimientos_de_cuenta(self, **_):
            raise CoreNoDisponible("boom")

    cliente = McpClientFake(CoreFalla())
    jwt = emitir_jwt("cli-001")
    salida = construir_tool(cliente, jwt_usuario=jwt).invoke(
        {"id_ref": _id_ref_cuenta(cliente, jwt)}
    )
    assert salida["estado"] == "error_origen"
    assert salida["datos"]["movimientos"] == []


def test_inv_a1_selector_idref_obligatorio_y_solo_lectura(core_demo_movimientos_cuenta):
    """[015] INV-A1 (supersede la opcionalidad de `009`): la tool declara `id_ref` como REQUERIDO.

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
    # [015] id_ref es obligatorio en el schema visible; jwt_usuario sigue excluido (Principio IV).
    assert "id_ref" in tool.args_schema["required"]
    assert "jwt_usuario" not in tool.args_schema.get("required", [])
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
    cliente = McpTarjetasClientFake(core_demo_movimientos_tarjeta)
    jwt = emitir_jwt("cli-001")
    salida = construir_tool_tarjeta(cliente, jwt_usuario=jwt).invoke(
        {"id_ref": _id_ref_tarjeta(cliente, jwt)}
    )
    assert salida["estado"] == "ok"
    assert salida["datos"]["movimientos"]
    # [SEC-004] el PAN ya no viaja en el detalle; no debe aparecer en la salida.
    assert all("numero_tarjeta" not in m for m in salida["datos"]["movimientos"])


def test_inv_amv3_tarjeta_sin_contexto_no_autenticado(core_demo_movimientos_tarjeta):
    tool = construir_tool_tarjeta(
        McpTarjetasClientFake(core_demo_movimientos_tarjeta), jwt_usuario=None
    )
    assert tool.invoke({})["estado"] == "no_autenticado"


def test_inv_a1_tarjeta_selector_idref_obligatorio(core_demo_movimientos_tarjeta):
    """[015] INV-A1 para la tool de tarjeta: `id_ref` requerido en el schema visible ([012] del MCP)."""
    tool = construir_tool_tarjeta(
        McpTarjetasClientFake(core_demo_movimientos_tarjeta), jwt_usuario=emitir_jwt("cli-001")
    )
    campos = set(tool.args)
    # [007] incluye `desde` (selector de continuación de paginación, no identidad).
    assert campos == {"anio", "mes", "tipo", "id_ref", "desde"}
    assert "jwt_usuario" not in tool.args
    assert "id_ref" in tool.args_schema["required"]
    assert "jwt_usuario" not in tool.args_schema.get("required", [])
    assert tool.args["desde"].get("default") == 0


def test_inv_amv6_tarjeta_por_defecto_mes_actual(core_demo_movimientos_tarjeta):
    tool = construir_tool_tarjeta(
        McpTarjetasClientFake(core_demo_movimientos_tarjeta), jwt_usuario=emitir_jwt("cli-001")
    )
    salida = tool.invoke({})
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 11}
    assert all(m["fecha"].startswith("2026-11") for m in salida["datos"]["movimientos"])
