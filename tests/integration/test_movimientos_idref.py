"""Selector de movimientos por `id_ref` — flujos de [009] (US1/US2/US3).

US1: resolver un `id_ref` (de una consulta previa) y devolver los movimientos de ese producto.
US2: `id_ref` que no resuelve (inexistente/otra conversación) ⇒ `no_pertenece` indistinguible;
     caída del servicio de tokenización ⇒ `error_origen` (distinto de `no_pertenece`).
US3: pertenencia defensiva — un `id_ref` que resuelve a un número ajeno ⇒ `no_pertenece`.

El comportamiento "expirado a los 15 min" se cubre a nivel de vault en
`tests/unit/test_tokenizacion_vault.py::test_inv_t7_ttl_fijo_15_min`; aquí, para el handler, basta un
cliente que señale la no-resolución (indistinguible de expirado por diseño).
"""

from __future__ import annotations

from src.agent.tools.consultar_cuentas import construir_tool as construir_cuentas
from src.agent.tools.consultar_movimientos_cuenta import construir_tool as construir_mov_cuenta
from src.mcp_cuentas.handlers.consultar_movimientos import consultar_movimientos_cuenta
from src.shared.tokenizacion_cliente import TokenizacionNoDisponible
from src.tokenizacion.cliente_fake import TokenizacionFake
from tests.conftest import AHORA, McpClientFake, emitir_jwt

CUENTA_PROPIA = "0011-2233-4455-1234"
NUMERO_AJENO = "0022-2233-4455-5555"  # de otro titular; no está entre las cuentas de cli-001


# ── US1: resolver id_ref → movimientos de ese producto ──


def test_us1_idref_de_consulta_previa_devuelve_sus_movimientos(core_demo_movimientos_cuenta):
    # Mismo McpClientFake ⇒ mismo vault para emitir (consulta de cuentas) y resolver (movimientos).
    cliente = McpClientFake(core_demo_movimientos_cuenta)
    jwt = emitir_jwt("cli-001")
    cuentas = construir_cuentas(cliente, jwt_usuario=jwt).invoke({})
    id_ref = cuentas["datos"]["cuentas"][0]["id_ref"]

    salida = construir_mov_cuenta(cliente, jwt_usuario=jwt).invoke({"id_ref": id_ref})
    assert salida["estado"] == "ok"
    assert salida["datos"]["movimientos"]
    # [SEC-004] solo movimientos de la cuenta seleccionada (garantizado por el handler); el número
    # ya no se expone en el detalle.
    assert all("numero_cuenta" not in m for m in salida["datos"]["movimientos"])


# ── US2: no-resolución indistinguible / caída ──


def _handler(core, tokenizador, *, id_ref, sub="cli-001"):
    return consultar_movimientos_cuenta(
        jwt_usuario=emitir_jwt(sub),
        anio=None,
        mes=None,
        tipo=None,
        core=core,
        tokenizador=tokenizador,
        jwt_secret=None,
        jwt_algoritmo="HS256",
        ahora=AHORA,
        id_ref=id_ref,
    )


def test_us2_inexistente_y_otra_conversacion_son_indistinguibles(core_demo_movimientos_cuenta):
    tok = TokenizacionFake(ahora=AHORA)
    # Emitimos un id_ref en la conversación "conv-OTRA"; aquí resolvemos como "conv-1" (default).
    [t] = tok.emitir(
        jwt_usuario=emitir_jwt("cli-001", conversacion_id="conv-OTRA"),
        tipo="cuenta",
        valores=[CUENTA_PROPIA],
    )
    otra_conv = _handler(core_demo_movimientos_cuenta, tok, id_ref=t.id_ref)
    inexistente = _handler(
        core_demo_movimientos_cuenta, tok, id_ref="acct_no_existe_xxxxxxxxxxxxxxx"
    )
    # Indistinguibles: mismo resultado, sin datos (anti-enumeración).
    assert otra_conv.resultado == inexistente.resultado == "no_pertenece"
    assert otra_conv.movimientos == inexistente.movimientos == []


class _TokCaido:
    """Doble que simula el servicio de tokenización caído."""

    def emitir(self, **_):  # pragma: no cover - no se usa aquí
        raise TokenizacionNoDisponible("caído")

    def resolver(self, **_):
        raise TokenizacionNoDisponible("caído")


def test_us2_caida_del_vault_es_error_origen(core_demo_movimientos_cuenta):
    r = _handler(core_demo_movimientos_cuenta, _TokCaido(), id_ref="acct_cualquiera_zzzzzzzzzzzzz")
    assert r.resultado == "error_origen"  # distinto de no_pertenece (INV-M4)
    assert r.movimientos == []


# ── US3: pertenencia defensiva (resuelve a un número ajeno) ──


class _TokResuelveAjeno:
    """Doble que resuelve CUALQUIER id_ref a un número que no es del cliente."""

    def emitir(self, **_):  # pragma: no cover - no se usa aquí
        raise AssertionError("no debería emitir")

    def resolver(self, *, jwt_usuario, tipo, id_refs):
        return [NUMERO_AJENO for _ in id_refs]


def test_us3_idref_que_resuelve_a_numero_ajeno_es_no_pertenece(core_demo_movimientos_cuenta):
    r = _handler(
        core_demo_movimientos_cuenta, _TokResuelveAjeno(), id_ref="acct_loquesea_yyyyyyyyyyy"
    )
    assert r.resultado == "no_pertenece"  # defensa en profundidad (INV-M5)
    assert r.movimientos == []
