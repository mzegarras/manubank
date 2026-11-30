"""Pruebas del normalizador de identificadores de producto (T003, [005])."""

from __future__ import annotations

from src.shared.identificadores import normalizar_numero


def test_normaliza_espacios_y_guiones():
    assert normalizar_numero("4111 1111 1111 1234") == "4111111111111234"
    assert normalizar_numero("4111-1111-1111-1234") == "4111111111111234"
    assert normalizar_numero("0011-2233-4455-1234") == "0011223344551234"


def test_formas_equivalentes_coinciden():
    assert normalizar_numero("4111 1111 1111 1234") == normalizar_numero("4111-1111-1111-1234")


def test_vacio_o_none():
    assert normalizar_numero(None) == ""
    assert normalizar_numero("") == ""


def test_sin_coincidencias_parciales():
    # El número completo normalizado NO coincide con un sufijo (anti-enumeración, TP2).
    assert normalizar_numero("1234") != normalizar_numero("4111-1111-1111-1234")
