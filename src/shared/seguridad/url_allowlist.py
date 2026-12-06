"""Allowlist de dominios para la URL de autorización step-up (`[019]`, Principio V).

Control determinista **fuera del modelo**: una URL de autorización solo es aceptable si es **HTTPS**
y su host está en una **allowlist** de dominios del banco. Es defensa en profundidad contra
open-redirect/phishing hacia un dominio atacante (SEC-004/TM9): el MCP solo emite URLs permitidas y el
cliente la **re-valida** antes de abrir el navegador (INV-CA1, INV-MP9).

Fail-closed: una allowlist vacía ⇒ **ninguna** URL se considera permitida.
"""

from __future__ import annotations

from urllib.parse import urlparse


def validar_url_autorizacion(url: str, dominios: tuple[str, ...] | list[str]) -> bool:
    """`True` sii `url` es HTTPS y su host coincide (exacto o subdominio) con algún dominio permitido.

    - Esquema distinto de `https` ⇒ `False` (nunca `http`).
    - `dominios` vacío ⇒ `False` (fail-closed).
    - Coincidencia por host exacto (`banco.com`) o subdominio (`auth.banco.com` ⊂ `banco.com`); nunca
      coincidencia parcial de cadena (`malbanco.com` NO casa con `banco.com`).
    """
    if not dominios:
        return False
    try:
        partes = urlparse(url)
    except ValueError:
        return False
    if partes.scheme != "https" or not partes.hostname:
        return False
    host = partes.hostname.lower().rstrip(".")
    for dominio in dominios:
        d = dominio.strip().lower().rstrip(".")
        if not d:
            continue
        if host == d or host.endswith("." + d):
            return True
    return False
