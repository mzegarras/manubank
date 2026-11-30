"""Eval estructural — Principio VII: normalización determinista [006] (INV-V1/V2).

La tool de tarjetas presenta los flags ya resueltos a texto; un ausente (`None`) es "no
disponible", nunca se asume un default ni se omite.
"""

from __future__ import annotations

from src.agent.tools.consultar_tarjetas import construir_tool
from src.shared.resultado import normalizar_flag
from tests.conftest import McpTarjetasClientFake, emitir_jwt

_ETIQUETAS = {"habilitada", "deshabilitada", "no disponible"}


def test_normalizar_flag_mapea_tri_estado():
    assert normalizar_flag(True) == "habilitada"
    assert normalizar_flag(False) == "deshabilitada"
    assert normalizar_flag(None) == "no disponible"


def test_flags_de_tarjeta_son_etiquetas(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    tarjetas = tool.invoke({})["datos"]["tarjetas"]
    assert tarjetas, "el fixture debe traer tarjetas"
    for tarjeta in tarjetas:
        assert tarjeta["compras_internet"] in _ETIQUETAS
        assert tarjeta["compras_extranjero"] in _ETIQUETAS


def test_flag_ausente_es_no_disponible(core_demo_tarjetas):
    tool = construir_tool(
        McpTarjetasClientFake(core_demo_tarjetas), jwt_usuario=emitir_jwt("cli-001")
    )
    tarjetas = tool.invoke({})["datos"]["tarjetas"]
    # El fixture tiene una tarjeta con compras_extranjero=None → "no disponible".
    assert any(t["compras_extranjero"] == "no disponible" for t in tarjetas)
