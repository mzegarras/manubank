"""El core fake acota los movimientos por `numero` (comparación normalizada) (T007/T017, [005])."""

from __future__ import annotations

from tests.conftest import emitir_jwt


def test_core_cuentas_filtra_por_numero(core_demo_movimientos_cuenta):
    jwt_001 = emitir_jwt("cli-001")
    propia = "0011-2233-4455-1234"

    movs = core_demo_movimientos_cuenta.movimientos_de_cuenta(
        jwt_usuario=jwt_001, anio=2026, mes=11, numero=propia
    )
    assert movs
    assert all(m.numero_cuenta == propia for m in movs)


def test_core_cuentas_numero_normalizado(core_demo_movimientos_cuenta):
    jwt_001 = emitir_jwt("cli-001")
    # Mismo número con espacios ⇒ encuentra los mismos movimientos (normalización).
    movs = core_demo_movimientos_cuenta.movimientos_de_cuenta(
        jwt_usuario=jwt_001, anio=2026, mes=11, numero="0011 2233 4455 1234"
    )
    assert movs


def test_core_tarjetas_filtra_por_numero(core_demo_movimientos_tarjeta):
    jwt_001 = emitir_jwt("cli-001")
    propia = "4111-1111-1111-1234"

    movs = core_demo_movimientos_tarjeta.movimientos_de_tarjeta(
        jwt_usuario=jwt_001, anio=2026, mes=11, numero=propia
    )
    assert movs
    assert all(m.numero_tarjeta == propia for m in movs)
