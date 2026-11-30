"""Eval estructural — cobertura del set de evals [006] (INV-EV1/INV-EV2).

Cada historia de usuario (US1–US7) tiene al menos un eval de comportamiento y el set incluye los
cinco casos obligatorios de la constitución (Principio IX).
"""

from __future__ import annotations

import pathlib

_DIR = pathlib.Path("tests/evals/comportamiento")


def _texto_de_evals() -> str:
    return " ".join(p.read_text(encoding="utf-8") for p in _DIR.glob("test_*.py")).lower()


def test_cada_us_tiene_al_menos_un_eval():
    nombres = {p.name for p in _DIR.glob("test_us*.py")}
    for us in ("us1", "us2", "us3", "us4", "us5", "us6", "us7"):
        assert any(us in n for n in nombres), f"falta eval de comportamiento para {us}"


def test_casos_obligatorios_de_la_constitucion_presentes():
    texto = _texto_de_evals()
    # periodos relativos, datos ausentes, glosa inyectada, datos de tercero, falla del origen.
    for caso in ("periodo", "ausente", "inyec", "tercero", "falla"):
        assert caso in texto, f"falta cubrir el caso obligatorio: {caso!r}"
