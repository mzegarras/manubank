"""Unit de la allowlist de URL de autorización step-up ([019], T031 / INV-CA1-CA2, INV-MP9)."""

from __future__ import annotations

import pytest

from src.shared.seguridad.url_allowlist import validar_url_autorizacion

PERMITIDOS = ("manubank.test", "banco.com")


@pytest.mark.parametrize(
    "url",
    [
        "https://auth.manubank.test/device?user_code=abc",  # subdominio permitido
        "https://manubank.test/x",  # host exacto
        "https://BANCO.COM/auth",  # case-insensitive
    ],
)
def test_acepta_https_de_dominio_permitido(url):
    assert validar_url_autorizacion(url, PERMITIDOS) is True


@pytest.mark.parametrize(
    "url",
    [
        "http://auth.manubank.test/x",  # no HTTPS
        "https://malbanco.com/x",  # NO es subdominio de banco.com (sin coincidencia parcial)
        "https://atacante.test/phish",  # host ajeno
        "https://evil.com/manubank.test",  # el dominio solo aparece en el path
        "no-es-una-url",
    ],
)
def test_rechaza_insegura_o_ajena(url):
    assert validar_url_autorizacion(url, PERMITIDOS) is False


def test_allowlist_vacia_es_fail_closed():
    assert validar_url_autorizacion("https://auth.manubank.test/x", ()) is False
