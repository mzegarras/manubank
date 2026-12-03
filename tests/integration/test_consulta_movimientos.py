"""Integration tests de movimientos con dobles (T007, [004]; [015] id_ref obligatorio).

Flujo tool del agente → handler real → core en memoria (sin Claude ni red). Cubre los escenarios
E1, E5, E6, E7, E9 de quickstart.md para movimientos de cuenta. E3 (tarjeta) se añade en US2.
E8 (fuera de alcance conversacional) y E10/E11 requieren Claude en vivo.

[015] Las tools de movimientos exigen un `id_ref`: se obtiene listando los productos del cliente
(consulta previa) y se pasa a la consulta de movimientos. Sin selector no hay consulta.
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

CUENTA_PROPIA = "0011-2233-4455-1234"


def _id_ref_cuenta(cliente, jwt, i=0):
    """Lista las cuentas del cliente y devuelve el `id_ref` de la i-ésima (consulta previa)."""
    cuentas = construir_cuentas(cliente, jwt_usuario=jwt).invoke({})
    return cuentas["datos"]["cuentas"][i]["id_ref"]


def _id_ref_tarjeta(cliente, jwt, i=0):
    tarjetas = construir_tarjetas(cliente, jwt_usuario=jwt).invoke({})
    return tarjetas["datos"]["tarjetas"][i]["id_ref"]


def test_e1_movimientos_cuenta_mes_actual(core_demo_movimientos_cuenta):
    """E1: cliente con movimientos en el mes actual → ok con campos correctos."""
    cliente = McpClientFake(core_demo_movimientos_cuenta)
    jwt = emitir_jwt("cli-001")
    id_ref = _id_ref_cuenta(cliente, jwt)
    salida = construir_tool(cliente, jwt_usuario=jwt).invoke({"id_ref": id_ref})
    assert salida["estado"] == "ok"
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 11}
    # [SEC-004] el número de cuenta ya no está entre los campos del detalle.
    campos = {"id_movimiento", "fecha", "hora", "glosa", "moneda", "importe", "saldo"}
    assert all(campos <= set(m) for m in salida["datos"]["movimientos"])
    assert all("numero_cuenta" not in m for m in salida["datos"]["movimientos"])


def test_e5_periodo_sin_movimientos(core_demo_movimientos_cuenta):
    """E5: un mes válido sin actividad de ese producto → sin_movimientos."""
    cliente = McpClientFake(core_demo_movimientos_cuenta)
    jwt = emitir_jwt("cli-001")
    id_ref = _id_ref_cuenta(cliente, jwt)
    salida = construir_tool(cliente, jwt_usuario=jwt).invoke(
        {"id_ref": id_ref, "anio": 2026, "mes": 9}  # septiembre sin movimientos
    )
    assert salida["estado"] == "sin_movimientos"
    assert salida["datos"]["movimientos"] == []


def test_e6_pertenencia_no_devuelve_terceros(core_demo_movimientos_cuenta):
    """E6: cada cliente solo ve sus movimientos; [015] un cliente sin productos no obtiene ningún
    `id_ref`, luego no puede consultar movimientos."""
    cliente_a = McpClientFake(core_demo_movimientos_cuenta)
    jwt_a = emitir_jwt("cli-001")
    id_ref = _id_ref_cuenta(cliente_a, jwt_a)
    salida_a = construir_tool(cliente_a, jwt_usuario=jwt_a).invoke({"id_ref": id_ref})
    assert salida_a["estado"] == "ok"
    # [SEC-004] el número ya no se expone; la pertenencia la garantiza el handler (id_ref→cuenta).
    assert salida_a["datos"]["movimientos"]
    # cli-002 no tiene cuentas: la consulta previa no entrega ninguna referencia.
    cuentas_b = construir_cuentas(
        McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=emitir_jwt("cli-002")
    ).invoke({})
    assert cuentas_b["datos"]["cuentas"] == []


def test_e7_sin_autenticacion(core_demo_movimientos_cuenta):
    """E7: sin JWT válido → no_autenticado y no se consulta (la validación del JWT precede al id_ref)."""
    tool = construir_tool(McpClientFake(core_demo_movimientos_cuenta), jwt_usuario=None)
    salida = tool.invoke({"id_ref": "acct_cualquiera_xxxxxxxxxxxx"})
    assert salida["estado"] == "no_autenticado"


def test_e3_movimientos_tarjeta_mes_actual(core_demo_movimientos_tarjeta):
    """E3: consumos de tarjeta del mes actual → ok, movimientos de tarjeta (no de cuenta)."""
    cliente = McpTarjetasClientFake(core_demo_movimientos_tarjeta)
    jwt = emitir_jwt("cli-001")
    id_ref = _id_ref_tarjeta(cliente, jwt)
    salida = construir_tool_tarjeta(cliente, jwt_usuario=jwt).invoke({"id_ref": id_ref})
    assert salida["estado"] == "ok"
    assert salida["datos"]["periodo"] == {"anio": 2026, "mes": 11}
    # [SEC-004] ni el PAN ni el número de cuenta viajan en el detalle de movimientos de tarjeta.
    assert salida["datos"]["movimientos"]
    assert all("numero_tarjeta" not in m for m in salida["datos"]["movimientos"])
    assert all("numero_cuenta" not in m for m in salida["datos"]["movimientos"])


def test_e9_fallo_de_origen():
    """E9: el origen no responde al pedir movimientos → error_origen sin detalles técnicos."""

    class CoreFalla:
        # Entrega la cuenta para listar (emitir id_ref) y validar pertenencia, pero falla al pedir
        # movimientos: así se ejercita la caída del core en el paso de consulta (no en la pertenencia).
        def cuentas_del_usuario(self, **_):
            return [
                Cuenta(
                    numero_cuenta=CUENTA_PROPIA,
                    tipo=TipoCuenta.ahorros,
                    moneda="PEN",
                    saldo_disponible=Decimal(0),
                    estado=EstadoCuenta.activa,
                )
            ]

        def movimientos_de_cuenta(self, **_):
            raise CoreNoDisponible("sin conexión")

    cliente = McpClientFake(CoreFalla())
    jwt = emitir_jwt("cli-001")
    id_ref = _id_ref_cuenta(cliente, jwt)
    salida = construir_tool(cliente, jwt_usuario=jwt).invoke({"id_ref": id_ref})
    assert salida["estado"] == "error_origen"
