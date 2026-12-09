"""Validación de la URL de autorización del pago ([030], revive el helper de [019]).

Defensa en profundidad en el **cliente del agente**: solo se abre un enlace si es **HTTPS** y su host está en
una **allowlist** de dominios del banco. Protege contra open-redirect/phishing si un resultado de herramienta
trajera una URL inesperada. Fail-closed: una allowlist **vacía** ⇒ ninguna URL se considera permitida.
"""

from __future__ import annotations

from urllib.parse import urlparse


def validar_url_autorizacion(
    url: str | None, dominios_permitidos: tuple[str, ...] | list[str]
) -> bool:
    """True solo si `url` es HTTPS y su host está (exactamente) en `dominios_permitidos`. Puro/determinista."""
    if not url or not dominios_permitidos:
        return False
    try:
        partes = urlparse(url)
    except ValueError:
        return False
    if partes.scheme != "https" or not partes.hostname:
        return False
    return partes.hostname in set(dominios_permitidos)
