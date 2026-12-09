"""Contrato de las tools del agente para pagos ([019]): INV-AP (schema sin identidad, estados,
forma {estado,mensaje,datos}). La descripción/schema vienen de `tools/list` del MCP (Principio II).
"""

from __future__ import annotations

from decimal import Decimal

from src.agent.tools.confirmar_pago import construir_tool as construir_confirmar
from src.agent.tools.preparar_pago import construir_tool as construir_preparar
from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from tests.conftest import McpClientFake, emitir_jwt


def _client() -> McpClientFake:
    return McpClientFake(
        core=CoreCuentasFake(
            {
                "cli-001": [
                    Cuenta(
                        numero_cuenta="0011-2233-4455-1234",
                        tipo=TipoCuenta.ahorros,
                        moneda="PEN",
                        saldo_disponible=Decimal("1530.75"),
                        estado=EstadoCuenta.activa,
                    )
                ]
            }
        )
    )


def test_inv_ap2_schema_excluye_identidad_y_ctx():
    jwt = emitir_jwt("cli-001")
    client = _client()
    prep = construir_preparar(client, jwt_usuario=jwt)
    conf = construir_confirmar(client, jwt_usuario=jwt)
    for tool in (prep, conf):
        assert "jwt_usuario" not in tool.args
        assert "ctx" not in tool.args
    # La capacidad declara sus parámetros propios (del contrato del MCP).
    assert {"id_ref", "beneficiario", "importe", "moneda"} <= set(prep.args)
    assert "payment_id" in conf.args
    assert prep.name == "preparar_pago" and conf.name == "confirmar_pago"


def test_inv_ap1_ap6_preparar_devuelve_forma_y_estado():
    jwt = emitir_jwt("cli-001")
    client = _client()
    id_ref = client.invocar("consultar_cuentas_tool", {"jwt_usuario": jwt})["cuentas"][0]["id_ref"]
    prep = construir_preparar(client, jwt_usuario=jwt)
    res = prep.func(
        id_ref=id_ref, beneficiario="0099-8877-6655-4321", importe="200.00", moneda="PEN"
    )
    assert set(res) == {"estado", "mensaje", "datos"}
    assert res["estado"] == "pago_preparado"
    assert res["datos"]["resumen"]["origen_masked"] == "*** 1234"


def test_inv_030_14_confirmar_por_enlace_sin_url_al_llm():
    # [030] El wrapper intercepta requiere_autorizacion, valida HTTPS+allowlist, imprime el enlace y hace
    # polling; el resultado TERMINAL que ve el LLM NO contiene la URL (INV-030-14). Simulamos la captura del
    # banco en el primer `dormir` del polling (core.capturar).
    import dataclasses

    from src.agent.autorizacion.interaccion_stepup import InteraccionIO
    from src.shared.config import cargar_config

    jwt = emitir_jwt("cli-001")
    client = _client()
    id_ref = client.invocar("consultar_cuentas_tool", {"jwt_usuario": jwt})["cuentas"][0]["id_ref"]
    pid = client.invocar(
        "preparar_pago_tool",
        {
            "jwt_usuario": jwt,
            "id_ref": id_ref,
            "beneficiario": "0099-8877-6655-4321",
            "importe": "200.00",
            "moneda": "PEN",
        },
    )["payment_id"]

    cfg = dataclasses.replace(
        cargar_config(),
        pago_dominios_permitidos=("pagos.manubank.test",),
        pago_poll_seg=0.1,
        pago_poll_max_seg=2.0,
    )
    io = InteraccionIO(
        imprimir=lambda _m: None,
        dormir=lambda _s: client._core.capturar(
            jwt_usuario=jwt, payment_id=pid
        ),  # el banco captura
    )
    conf = construir_confirmar(client, jwt_usuario=jwt, config=cfg, io=io)
    res = conf.func(payment_id=pid)
    assert set(res) == {"estado", "mensaje", "datos"}
    assert res["estado"] == "pago_realizado"
    assert "url" not in res["datos"]  # INV-030-14: la URL nunca llega al LLM
    assert res["datos"]["folio"].startswith("PAY-")
