"""Unit — enmascarado por regex configurable del vault ([010]).

Cubre: sustitución por tipo (INV-T3′), fallback `por_defecto` (INV-T17), el guardrail duro que nunca
revela más de `MAX_REVELADO` aunque la config sea insegura (INV-T16) y la carga fail-safe desde
`mascaras.yaml` (INV-T18).
"""

from __future__ import annotations

import re
import textwrap

from src.tokenizacion.enmascarado import (
    MASCARAS_POR_DEFECTO,
    ReglaMascara,
    cargar_mascaras,
    enmascarar,
)


def test_sustitucion_por_tipo():
    # cuenta y tarjeta tienen formatos distintos; ambos revelan solo los últimos 4.
    assert enmascarar("cuenta", "0011-2233-4455-1234") == "*** 1234"
    assert enmascarar("tarjeta", "4111 1111 1111 5678") == "**** ***** ***** 5678"


def test_tipo_desconocido_usa_por_defecto():
    assert enmascarar("prestamo", "9999-0000-1111-2222") == "*** 2222"


def test_guardrail_degrada_regla_insegura():
    # Regla mal escrita que revelaría el valor entero: el tope duro la degrada a máscara segura.
    reglas = dict(MASCARAS_POR_DEFECTO)
    reglas["cuenta"] = ReglaMascara(patron=re.compile(r"^(.*)$"), reemplazo=r"\1")
    assert enmascarar("cuenta", "0011223344551234", mascaras=reglas) == "***"


def test_valor_mas_corto_que_el_cap_no_dispara_guardrail():
    # Un valor de ≤4 caracteres no puede enmascararse más; se devuelve tal cual (no es violación).
    assert enmascarar("cuenta", "12") == "12"


def test_cargar_mascaras_desde_yaml(tmp_path):
    ruta = tmp_path / "mascaras.yaml"
    ruta.write_text(
        textwrap.dedent("""
            mascaras:
              cuenta:
                patron: '^.*(\\d{2})$'
                reemplazo: 'cta-\\1'
            """),
        encoding="utf-8",
    )
    reglas = cargar_mascaras(ruta)
    assert enmascarar("cuenta", "0011223344551234", mascaras=reglas) == "cta-34"
    # Un tipo no redefinido conserva el default del módulo.
    assert enmascarar("tarjeta", "4111111111115678", mascaras=reglas) == "**** ***** ***** 5678"


def test_cargar_mascaras_archivo_inexistente_cae_a_defaults(tmp_path):
    reglas = cargar_mascaras(tmp_path / "no_existe.yaml")
    assert enmascarar("cuenta", "0011223344551234", mascaras=reglas) == "*** 1234"


def test_cargar_mascaras_regex_invalido_cae_al_default(tmp_path):
    ruta = tmp_path / "mascaras.yaml"
    ruta.write_text(
        textwrap.dedent("""
            mascaras:
              cuenta:
                patron: '^(\\d{4}$'
                reemplazo: '*** \\1'
            """),
        encoding="utf-8",
    )
    reglas = cargar_mascaras(ruta)
    # El regex no compila ⇒ esa entrada cae al default de código, no revienta.
    assert enmascarar("cuenta", "0011223344551234", mascaras=reglas) == "*** 1234"
