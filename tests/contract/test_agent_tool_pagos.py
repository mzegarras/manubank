"""Contrato de las tools del agente para pagos ([019]): INV-AP (schema sin identidad, estados,
forma {estado,mensaje,datos}). La descripción/schema vienen de `tools/list` del MCP (Principio II).
"""

from __future__ import annotations

import dataclasses
from decimal import Decimal

from src.agent.tools.confirmar_pago import construir_tool as construir_confirmar
from src.agent.tools.preparar_pago import construir_tool as construir_preparar
from src.mcp_cuentas.clients.autorizacion_stepup import EstadoAutorizacion
from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake
from src.mcp_cuentas.models import Cuenta, EstadoCuenta, TipoCuenta
from src.shared.config import cargar_config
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


def test_inv_ap9_confirmar_devuelve_terminal_sin_exponer_url_al_llm():
    jwt = emitir_jwt("cli-001")
    client = _client()
    client.autorizacion_pagos.estado_inicial = EstadoAutorizacion.aprobado  # demo auto-aprobado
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

    # Config de prueba: allowlist del dominio del AS fake, sin espera real; auto-sí, navegador no-op.
    cfg = dataclasses.replace(
        cargar_config(),
        pago_dominios_permitidos=("manubank.test",),
        pago_poll_seg=0.0,
        pago_poll_max_seg=1.0,
    )
    from src.agent.autorizacion.interaccion_stepup import InteraccionIO

    io = InteraccionIO(
        preguntar=lambda _p: True,
        abrir=lambda _u: None,
        imprimir=lambda _m: None,
        dormir=lambda _s: None,
    )
    conf = construir_confirmar(client, jwt_usuario=jwt, config=cfg, io=io)
    res = conf.func(payment_id=pid)
    assert set(res) == {"estado", "mensaje", "datos"}
    assert res["estado"] == "pago_realizado"
    # INV-AP9/CA7: el resultado terminal que ve el LLM NO contiene la URL de autorización.
    assert "url" not in res["datos"]
    assert res["datos"]["folio"].startswith("PAY-")
