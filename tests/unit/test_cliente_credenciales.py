"""Unit tests del proveedor de token de servicio (`[017]`, contracts/tokens-servicio-y-hops.md).

Cacheo, renovación por expiración y fail-closed, con `http` y reloj inyectados (sin red). INV-K9/K10.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from src.shared.seguridad.cliente_credenciales import (
    ProveedorTokenServicio,
    TokenServicioNoDisponible,
)


class _Resp:
    def __init__(self, cuerpo, status=200) -> None:
        self._cuerpo = cuerpo
        self._status = status

    def raise_for_status(self):
        if self._status >= 400:
            raise RuntimeError(f"HTTP {self._status}")

    def json(self):
        return self._cuerpo


class _HttpFake:
    def __init__(self, respuestas) -> None:
        self._respuestas = list(respuestas)
        self.llamadas = 0

    def post(self, url, data=None, timeout=None):
        self.llamadas += 1
        r = self._respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class _Reloj:
    def __init__(self, t: datetime) -> None:
        self.t = t

    def __call__(self) -> datetime:
        return self.t


def _proveedor(http, reloj):
    return ProveedorTokenServicio(
        token_url="https://kc/token",
        client_id="mcp-cuentas",
        client_secret="secreto",
        margen_seg=30,
        http=http,
        ahora=reloj,
    )


def test_inv_k9_obtiene_y_cachea():
    http = _HttpFake([_Resp({"access_token": "tok-1", "expires_in": 300})])
    reloj = _Reloj(datetime(2026, 12, 3, tzinfo=UTC))
    prov = _proveedor(http, reloj)
    assert prov.token() == "tok-1"
    # Segunda llamada dentro de la ventana ⇒ NO vuelve a pedir (cacheado).
    assert prov.token() == "tok-1"
    assert http.llamadas == 1


def test_inv_k9_renueva_cerca_de_expiracion():
    http = _HttpFake(
        [
            _Resp({"access_token": "tok-1", "expires_in": 300}),
            _Resp({"access_token": "tok-2", "expires_in": 300}),
        ]
    )
    reloj = _Reloj(datetime(2026, 12, 3, tzinfo=UTC))
    prov = _proveedor(http, reloj)
    assert prov.token() == "tok-1"
    # Avanza el reloj más allá de (exp - margen) ⇒ renueva.
    reloj.t = reloj.t + timedelta(seconds=290)
    assert prov.token() == "tok-2"
    assert http.llamadas == 2


def test_inv_k10_fail_closed_sin_token_vigente():
    http = _HttpFake([RuntimeError("kc caído")])
    reloj = _Reloj(datetime(2026, 12, 3, tzinfo=UTC))
    prov = _proveedor(http, reloj)
    with pytest.raises(TokenServicioNoDisponible):
        prov.token()


def test_inv_k10_usa_token_vigente_si_renovacion_falla():
    http = _HttpFake(
        [_Resp({"access_token": "tok-1", "expires_in": 300}), RuntimeError("kc caído")]
    )
    reloj = _Reloj(datetime(2026, 12, 3, tzinfo=UTC))
    prov = _proveedor(http, reloj)
    assert prov.token() == "tok-1"
    # Dentro del margen pero forzamos renovación avanzando a la zona de margen; si KC falla y el
    # token aún es vigente (ahora < exp), se reutiliza en vez de fallar.
    reloj.t = reloj.t + timedelta(seconds=280)  # ahora < exp(300), dentro del margen(30)
    assert prov.token() == "tok-1"
