"""Contract test del MCP de Cuentas (T009).

Verifica INV-M2 (pertenencia por JWT, sin filtro por identidad en parámetros) e
INV-M5 (auditoría en todos los caminos, sin PII).
"""

from __future__ import annotations

import json
import logging

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake, CoreNoDisponible
from src.mcp_cuentas.handlers.consultar_cuentas import consultar_cuentas
from src.tokenizacion.cliente_fake import TokenizacionFake
from tests.conftest import TS, emitir_jwt


def _consultar(core, sub, **kw):
    return consultar_cuentas(
        jwt_usuario=emitir_jwt(sub),
        tipo=None,
        core=core,
        tokenizador=TokenizacionFake(),
        jwt_secret=None,
        jwt_algoritmo="HS256",
        timestamp=TS,
        **kw,
    )


def test_inv_m2_pertenencia_por_jwt(core_demo: CoreCuentasFake):
    # El sub del JWT determina las cuentas; no hay parámetro de identidad.
    r1 = _consultar(core_demo, "cli-001")
    assert r1.resultado == "ok"
    # [008] INV-M3: la vista NO lleva el número en claro; lleva id_ref opaco + mostrar (últimos 4).
    assert len(r1.cuentas) == 1
    assert not hasattr(r1.cuentas[0], "numero_cuenta")
    assert r1.cuentas[0].id_ref.startswith("acct_")
    assert r1.cuentas[0].masked == "*** 1234"

    r2 = _consultar(core_demo, "cli-002")
    assert r2.resultado == "sin_cuentas"
    assert r2.cuentas == []


def test_inv_m5_auditoria_en_error_sin_pii(core_demo: CoreCuentasFake, caplog):
    class CoreCaido:
        def cuentas_del_usuario(self, **_):
            raise CoreNoDisponible("boom")

    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        r = _consultar(CoreCaido(), "cli-001")

    assert r.resultado == "error_origen"
    registros = [rec.getMessage() for rec in caplog.records if "auditoria" in rec.getMessage()]
    assert registros, "debe auditarse incluso en error_origen"
    # El payload de auditoría no contiene el número de cuenta ni el sub en claro.
    payload = registros[-1]
    assert "0011-2233-4455-1234" not in payload
    assert "cli-001" not in payload
    datos = json.loads(payload.split("auditoria ", 1)[1])
    assert datos["resultado"] == "error_origen"
    assert datos["num_items"] == 0
    assert datos["sub_ref"].startswith("sub_")


def test_inv_023_3_fail_closed_sin_fallback_a_datos_demo(core_demo: CoreCuentasFake):
    """[023] INV-023-3: ante un fallo del core, la tool devuelve `error_origen` y NO cae a datos
    de demostración (sin fallback a fake). El doble `core_demo` tiene una cuenta ('*** 1234'); el
    core caído no debe hacer que ese dato —ni ningún otro— aparezca en la respuesta.
    """

    class CoreCaido:
        def cuentas_del_usuario(self, **_):
            raise CoreNoDisponible("boom")

    r = _consultar(CoreCaido(), "cli-001")
    assert r.resultado == "error_origen"
    assert r.cuentas == []
