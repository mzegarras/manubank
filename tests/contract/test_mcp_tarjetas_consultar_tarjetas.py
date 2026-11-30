"""Contract test del MCP de Tarjetas (T008, T023).

Verifica INV-MT2 (pertenencia por JWT, sin filtro por identidad en parámetros),
INV-MT5 (auditoría en todos los caminos, sin PII, operacion=consultar_tarjetas, num_items),
INV-MT6 (cada ResumenTarjeta incluye ambos flags con su valor, sin default) e
INV-MT7 (solo lectura: el core no se muta).
"""

from __future__ import annotations

import json
import logging

from src.mcp_tarjetas.clients.core_tarjetas import CoreNoDisponible, CoreTarjetasFake
from src.mcp_tarjetas.handlers.consultar_tarjetas import consultar_tarjetas
from src.tokenizacion.cliente_fake import TokenizacionFake
from tests.conftest import TS, emitir_jwt


def _consultar(core, sub, **kw):
    return consultar_tarjetas(
        jwt_usuario=emitir_jwt(sub),
        tipo=None,
        core=core,
        tokenizador=TokenizacionFake(),
        jwt_secret=None,
        jwt_algoritmo="HS256",
        timestamp=TS,
        **kw,
    )


def test_inv_mt2_pertenencia_por_jwt(core_demo_tarjetas: CoreTarjetasFake):
    # El sub del JWT determina las tarjetas; no hay parámetro de identidad.
    r1 = _consultar(core_demo_tarjetas, "cli-001")
    assert r1.resultado == "ok"
    # [008] INV-M3: la vista NO lleva el PAN en claro; lleva id_ref opaco + mostrar (últimos 4).
    assert len(r1.tarjetas) == 2
    assert all(not hasattr(t, "numero_tarjeta") for t in r1.tarjetas)
    assert all(t.id_ref.startswith("card_") for t in r1.tarjetas)
    assert {t.masked for t in r1.tarjetas} == {
        "**** ***** ***** 1234",
        "**** ***** ***** 9876",
    }

    r2 = _consultar(core_demo_tarjetas, "cli-002")
    assert r2.resultado == "sin_tarjetas"
    assert r2.tarjetas == []


def test_inv_mt6_flags_tri_estado(core_demo_tarjetas: CoreTarjetasFake):
    r = _consultar(core_demo_tarjetas, "cli-001")
    credito = next(t for t in r.tarjetas if t.tipo.value == "credito")
    debito = next(t for t in r.tarjetas if t.tipo.value == "debito")
    assert credito.compras_internet is True
    assert credito.compras_extranjero is False
    assert debito.compras_internet is False
    assert debito.compras_extranjero is None  # no informado, sin asumir default


def test_inv_mt5_auditoria_en_error_sin_pii(core_demo_tarjetas: CoreTarjetasFake, caplog):
    class CoreCaido:
        def tarjetas_del_usuario(self, **_):
            raise CoreNoDisponible("boom")

    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        r = _consultar(CoreCaido(), "cli-001")

    assert r.resultado == "error_origen"
    registros = [rec.getMessage() for rec in caplog.records if "auditoria" in rec.getMessage()]
    assert registros, "debe auditarse incluso en error_origen"
    payload = registros[-1]
    # No contiene el número de tarjeta ni el sub en claro.
    assert "4111-1111-1111-1234" not in payload
    assert "cli-001" not in payload
    datos = json.loads(payload.split("auditoria ", 1)[1])
    assert datos["operacion"] == "consultar_tarjetas"
    assert datos["resultado"] == "error_origen"
    assert datos["num_items"] == 0
    assert datos["sub_ref"].startswith("sub_")


def test_inv_mt7_solo_lectura_no_muta_core(core_demo_tarjetas: CoreTarjetasFake):
    # [008] Se compara por el enmascarado (estable); el id_ref es opaco y puede variar entre vaults.
    antes = {t.masked for t in _consultar(core_demo_tarjetas, "cli-001").tarjetas}
    # Una segunda consulta devuelve exactamente lo mismo (no hay escritura).
    despues = {t.masked for t in _consultar(core_demo_tarjetas, "cli-001").tarjetas}
    assert antes == despues
