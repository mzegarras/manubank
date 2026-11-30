"""Unit tests del helper de paginación determinista (T003, [007]).

Verifica INV-MPG1/INV-PG2 a nivel de función pura: recorte `[desde, desde+tamano)`, `total`,
`hay_mas`, clamp de `desde<0` y estabilidad/idempotencia.
"""

from __future__ import annotations

from src.shared.paginacion import TAMANO_PAGINA, paginar


def test_tamano_pagina_es_diez():
    assert TAMANO_PAGINA == 10


def test_mas_de_diez_devuelve_primera_pagina_y_hay_mas():
    items = list(range(25))
    pagina, total, hay_mas = paginar(items, desde=0)
    assert pagina == list(range(10))
    assert total == 25
    assert hay_mas is True


def test_exactamente_diez_devuelve_todos_sin_hay_mas():
    items = list(range(10))
    pagina, total, hay_mas = paginar(items, desde=0)
    assert pagina == items
    assert total == 10
    assert hay_mas is False


def test_menos_de_diez_devuelve_todos_sin_hay_mas():
    items = list(range(4))
    pagina, total, hay_mas = paginar(items, desde=0)
    assert pagina == items
    assert total == 4
    assert hay_mas is False


def test_continuacion_sin_solape_ni_repeticion():
    items = list(range(25))
    p1, _, hay1 = paginar(items, desde=0)
    p2, _, hay2 = paginar(items, desde=10)
    p3, total, hay3 = paginar(items, desde=20)
    assert p1 == list(range(10)) and hay1 is True
    assert p2 == list(range(10, 20)) and hay2 is True
    assert p3 == list(range(20, 25)) and hay3 is False
    # Sin solape ni repetición entre páginas; cubren el total exacto.
    assert p1 + p2 + p3 == items
    assert total == 25


def test_desde_mayor_o_igual_que_total_devuelve_pagina_vacia():
    items = list(range(25))
    pagina, total, hay_mas = paginar(items, desde=25)
    assert pagina == []
    assert total == 25
    assert hay_mas is False


def test_desde_negativo_se_trata_como_cero():
    items = list(range(5))
    assert paginar(items, desde=-3) == paginar(items, desde=0)


def test_lista_vacia():
    pagina, total, hay_mas = paginar([], desde=0)
    assert pagina == []
    assert total == 0
    assert hay_mas is False


def test_es_idempotente():
    items = list(range(25))
    assert paginar(items, desde=10) == paginar(items, desde=10)
