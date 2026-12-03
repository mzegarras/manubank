"""Contract test del MCP para `consultar_movimientos_cuenta` (T006, [004]).

Verifica las invariantes INV-MMV* de contracts/mcp.movimientos.md (caso cuenta) ejecutando el
handler real con un core en memoria y el reloj inyectado. El caso tarjeta se añade en US2 (T018).
"""

from __future__ import annotations

import logging

from src.mcp_cuentas.handlers.consultar_movimientos import consultar_movimientos_cuenta
from src.mcp_tarjetas.handlers.consultar_movimientos import consultar_movimientos_tarjeta
from src.tokenizacion.cliente_fake import TokenizacionFake
from tests.conftest import AHORA, emitir_jwt

REF_AHORROS = "0011-2233-4455-1234"
REF_CREDITO = "4111-1111-1111-1234"


def _call(core, sub, *, anio=None, mes=None, tipo=None, numero=REF_AHORROS):
    # [015] id_ref obligatorio: emitimos la referencia del producto en el MISMO vault y la pasamos.
    tok = TokenizacionFake(ahora=AHORA)
    jwt = emitir_jwt(sub)
    [t] = tok.emitir(jwt_usuario=jwt, tipo="cuenta", valores=[numero])
    return consultar_movimientos_cuenta(
        jwt_usuario=jwt,
        anio=anio,
        mes=mes,
        tipo=tipo,
        core=core,
        tokenizador=tok,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=AHORA,
        id_ref=t.id_ref,
    )


def test_inv_mmv2_pertenencia_por_jwt(core_demo_movimientos_cuenta):
    """INV-MMV2: solo movimientos del sub; [015] un producto propio sin actividad en el periodo
    (2026-09 vacío) ⇒ sin_movimientos (ya no se consulta "todos los productos")."""
    r = _call(core_demo_movimientos_cuenta, "cli-001")
    assert r.resultado == "ok"
    # [SEC-004] el número de cuenta ya no se expone en el detalle; la pertenencia al producto
    # consultado la garantiza el handler (resolución id_ref→cuenta + validación aguas arriba).
    assert r.movimientos
    r2 = _call(core_demo_movimientos_cuenta, "cli-001", anio=2026, mes=9)
    assert r2.resultado == "sin_movimientos"


def test_inv_mmv3_periodo_por_defecto_y_invalido(core_demo_movimientos_cuenta):
    """INV-MMV3: por defecto mes actual; mes 13 o futuro ⇒ periodo_invalido."""
    r = _call(core_demo_movimientos_cuenta, "cli-001")
    assert (r.periodo.anio, r.periodo.mes) == (2026, 11)
    futuro = _call(core_demo_movimientos_cuenta, "cli-001", anio=2027, mes=1)
    assert futuro.resultado == "periodo_invalido"
    assert futuro.periodo is None
    mes_malo = _call(core_demo_movimientos_cuenta, "cli-001", anio=2026, mes=13)
    assert mes_malo.resultado == "periodo_invalido"


def test_inv_mmv3_periodo_invalido_no_consulta_el_core():
    """INV-MMV3: un periodo inválido NO llega al core."""

    class CoreSpy:
        llamado = False

        def cuentas_del_usuario(self, **_):
            return []

        def movimientos_de_cuenta(self, **_):
            CoreSpy.llamado = True
            return []

    r = _call(CoreSpy(), "cli-001", anio=2027, mes=1)
    assert r.resultado == "periodo_invalido"
    assert CoreSpy.llamado is False


def test_inv_mmv4_una_consulta_un_solo_mes(core_demo_movimientos_cuenta):
    """INV-MMV4: pedir octubre devuelve solo octubre (no el mes actual)."""
    r = _call(core_demo_movimientos_cuenta, "cli-001", anio=2026, mes=10)
    assert r.resultado == "ok"
    assert r.movimientos
    assert all(m.fecha.startswith("2026-10") for m in r.movimientos)


def test_inv_mmv5_auditoria_sin_pii_con_periodo(core_demo_movimientos_cuenta, caplog):
    """INV-MMV5: auditoría con operacion/num_items/periodo y sin PII (glosa/ref/sub)."""
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        _call(core_demo_movimientos_cuenta, "cli-001")
    linea = [r.getMessage() for r in caplog.records if "auditoria" in r.getMessage()][-1]
    assert "consultar_movimientos_cuenta" in linea
    assert "2026-11" in linea  # periodo
    assert "Supermercado" not in linea  # glosa NO en auditoría
    assert "cli-001" not in linea  # sub NO en claro
    assert REF_AHORROS not in linea  # referencia NO en auditoría


def test_inv_mmv6_campos_y_signo_del_importe(core_demo_movimientos_cuenta):
    """INV-MMV6: cada movimiento trae fecha/hora/glosa/moneda/importe(signo)/saldo."""
    r = _call(core_demo_movimientos_cuenta, "cli-001")
    primero = r.movimientos[0]
    assert primero.fecha and primero.hora and primero.glosa and primero.moneda
    assert primero.saldo is not None
    # [007] los movimientos vienen ordenados por recencia desc (el primero es el más reciente),
    # así que el signo no se ancla a una posición: basta con que el periodo conserve ambos signos.
    assert any(m.importe < 0 for m in r.movimientos)  # hay un cargo
    assert any(m.importe > 0 for m in r.movimientos)  # hay un abono


def test_inv_mmv7_solo_lectura_no_muta_el_core(core_demo_movimientos_cuenta):
    """INV-MMV7: la consulta no muta el core."""
    jwt = emitir_jwt("cli-001")
    antes = core_demo_movimientos_cuenta.movimientos_de_cuenta(jwt_usuario=jwt, anio=2026, mes=11)
    _call(core_demo_movimientos_cuenta, "cli-001")
    despues = core_demo_movimientos_cuenta.movimientos_de_cuenta(jwt_usuario=jwt, anio=2026, mes=11)
    assert len(antes) == len(despues)


# --- Caso tarjeta (US2, T018): mismas invariantes ejecutando el handler de tarjeta ---


def _call_tarjeta(core, sub, *, anio=None, mes=None, tipo=None, numero=REF_CREDITO):
    # [015] id_ref obligatorio: emitimos la referencia del producto en el MISMO vault y la pasamos.
    tok = TokenizacionFake(ahora=AHORA)
    jwt = emitir_jwt(sub)
    [t] = tok.emitir(jwt_usuario=jwt, tipo="tarjeta", valores=[numero])
    return consultar_movimientos_tarjeta(
        jwt_usuario=jwt,
        anio=anio,
        mes=mes,
        tipo=tipo,
        core=core,
        tokenizador=tok,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=AHORA,
        id_ref=t.id_ref,
    )


def test_inv_mmv2_tarjeta_pertenencia(core_demo_movimientos_tarjeta):
    r = _call_tarjeta(core_demo_movimientos_tarjeta, "cli-001")
    assert r.resultado == "ok"
    # [SEC-004] el PAN ya no se expone en el detalle; la pertenencia la garantiza el handler.
    assert r.movimientos
    # [015] sin_movimientos = producto propio sin actividad en el periodo (2026-09 vacío).
    r2 = _call_tarjeta(core_demo_movimientos_tarjeta, "cli-001", anio=2026, mes=9)
    assert r2.resultado == "sin_movimientos"


def test_inv_mmv3_tarjeta_periodo_invalido(core_demo_movimientos_tarjeta):
    assert (
        _call_tarjeta(core_demo_movimientos_tarjeta, "cli-001", anio=2027, mes=1).resultado
        == "periodo_invalido"
    )


def test_inv_mmv5_tarjeta_auditoria_sin_pii(core_demo_movimientos_tarjeta, caplog):
    with caplog.at_level(logging.INFO, logger="manubank.auditoria"):
        _call_tarjeta(core_demo_movimientos_tarjeta, "cli-001")
    linea = [r.getMessage() for r in caplog.records if "auditoria" in r.getMessage()][-1]
    assert "consultar_movimientos_tarjeta" in linea
    assert "2026-11" in linea
    assert REF_CREDITO not in linea  # PAN NO en auditoría
    assert "Netflix" not in linea  # glosa NO en auditoría


def test_inv_mmv6_tarjeta_campos_y_signo(core_demo_movimientos_tarjeta):
    r = _call_tarjeta(core_demo_movimientos_tarjeta, "cli-001")
    assert all(m.fecha and m.hora and m.glosa and m.moneda for m in r.movimientos)
    assert all(m.importe < 0 for m in r.movimientos)  # ambos consumos de noviembre son cargos
