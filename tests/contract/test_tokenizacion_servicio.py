"""Contract — servicio de tokenización a través del cliente que usan los MCP ([008]).

Verifica el contrato observable (contracts/tokenizacion.servicio.md) desde la frontera
`ClienteTokenizacion` (la que consumen los handlers): emisión opaca + enmascarado, resolución del
valor original, idempotencia y anti-enumeración. La semántica fina de TTL/partición se prueba en
`tests/unit/test_tokenizacion_vault.py`.
"""

from __future__ import annotations

import pytest

from src.shared.tokenizacion_cliente import ReferenciaNoValida
from src.tokenizacion.cliente_fake import TokenizacionFake
from tests.conftest import emitir_jwt

JWT = emitir_jwt("cli-001")


def test_inv_t1_t3_emitir_opaco_y_enmascarado():
    tok = TokenizacionFake()
    [c] = tok.emitir(jwt_usuario=JWT, tipo="cuenta", valores=["0011-2233-4455-1234"])
    assert c.id_ref.startswith("acct_")
    assert "1234" not in c.id_ref
    assert c.mostrar == "*** 1234"


def test_inv_t4_resolver_round_trip():
    tok = TokenizacionFake()
    [c] = tok.emitir(jwt_usuario=JWT, tipo="cuenta", valores=["0011-2233-4455-1234"])
    assert tok.resolver(jwt_usuario=JWT, tipo="cuenta", id_refs=[c.id_ref]) == [
        "0011-2233-4455-1234"
    ]


def test_inv_t2_idempotencia_lote():
    tok = TokenizacionFake()
    r1 = tok.emitir(jwt_usuario=JWT, tipo="cuenta", valores=["111", "222"])
    r2 = tok.emitir(jwt_usuario=JWT, tipo="cuenta", valores=["111", "222"])
    assert [t.id_ref for t in r1] == [t.id_ref for t in r2]


def test_inv_t5_resolver_invalido_indistinguible():
    # [009] el cliente traduce la no-resolución a ReferenciaNoValida (contrato estable).
    tok = TokenizacionFake()
    with pytest.raises(ReferenciaNoValida):
        tok.resolver(jwt_usuario=JWT, tipo="cuenta", id_refs=["acct_no_existe_aaaaaaaaaaaaaaaaaaa"])
