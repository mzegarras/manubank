"""US3 / INV-A11 / INV-A12 / SC-003 / SC-007 [014]: reintentos ante transitorios.

Verifica el clasificador `es_transitorio` y la conducta del bridge: un transitorio recuperado en
≤3 intentos ⇒ éxito; un transitorio persistente ⇒ `error_origen` tras agotar reintentos; un error
NO transitorio (o `isError` de negocio) ⇒ un solo intento. Backoff a 0 para no dormir en pruebas.
"""

from __future__ import annotations

from typing import ClassVar

import httpx
import mcp_types as _mcp_types
from mcp.shared.exceptions import MCPError

import src.agent.clients.gateway_bridge as mod
from src.shared.reintentos import es_transitorio


async def _send_discover_legacy(self, version):
    # Servidor legacy: negotiate_auto degrada a `initialize`.
    raise MCPError(_mcp_types.METHOD_NOT_FOUND, "method not found")


def _http_status_error(code: int) -> httpx.HTTPStatusError:
    req = httpx.Request("POST", "http://agentgateway:3000/mcp")
    resp = httpx.Response(code, request=req)
    return httpx.HTTPStatusError(f"status {code}", request=req, response=resp)


def test_es_transitorio_clasifica_por_tipo_y_codigo():
    assert es_transitorio(httpx.ConnectError("x"))
    assert es_transitorio(httpx.ReadTimeout("x"))
    assert es_transitorio(_http_status_error(503))
    assert es_transitorio(_http_status_error(502))
    assert es_transitorio(_http_status_error(504))
    # No transitorios: 4xx y fallos de negocio.
    assert not es_transitorio(_http_status_error(400))
    assert not es_transitorio(_http_status_error(401))
    assert not es_transitorio(ValueError("x"))


class _TransporteCM:
    async def __aenter__(self):
        return ("r", "w")

    async def __aexit__(self, *exc):
        return False


def _sesion_que_falla(veces: int, excepcion_factory, contador: dict):
    """Fabrica un doble de ClientSession cuyo `call_tool` falla `veces` veces y luego responde ok."""

    class _Sesion:
        def __init__(self, read, write):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        send_discover = _send_discover_legacy

        async def initialize(self):
            return None

        async def call_tool(self, name, args):
            contador["intentos"] = contador.get("intentos", 0) + 1
            if contador["intentos"] <= veces:
                raise excepcion_factory()

            class _R:
                structured_content: ClassVar[dict] = {"resultado": "ok", "cuentas": []}

            return _R()

    return _Sesion


def _bridge(monkeypatch, sesion_cls, contador):
    def fake_transport(url, *, http_client=None, **_kw):
        contador["aperturas"] = contador.get("aperturas", 0) + 1
        return _TransporteCM()

    monkeypatch.setattr(mod, "streamable_http_client", fake_transport)
    monkeypatch.setattr(mod, "ClientSession", sesion_cls)
    cliente = mod.GatewayMcpBridge(
        "http://agentgateway:3000/mcp", app_token="tok", max_reintentos=3, backoff_base_seg=0.0
    )
    cliente._nombre_cache["consultar_cuentas_tool"] = "consultar_cuentas_tool"
    return cliente


def test_transitorio_se_recupera_dentro_de_los_reintentos(monkeypatch):
    contador: dict = {}
    cliente = _bridge(
        monkeypatch, _sesion_que_falla(2, lambda: httpx.ReadTimeout("corte"), contador), contador
    )
    salida = cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"})
    cliente.cerrar()
    assert salida["resultado"] == "ok"  # SC-003: éxito tras 2 fallos transitorios
    assert contador["intentos"] == 3  # 2 fallos + 1 éxito


def test_transitorio_persistente_agota_y_mapea_error_origen(monkeypatch):
    contador: dict = {}
    cliente = _bridge(
        monkeypatch, _sesion_que_falla(99, lambda: httpx.ReadTimeout("corte"), contador), contador
    )
    salida = cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"})
    cliente.cerrar()
    assert salida == {"resultado": "error_origen"}  # SC-007
    assert contador["intentos"] == 4  # 1 inicial + 3 reintentos


def test_no_transitorio_no_reintenta(monkeypatch):
    contador: dict = {}
    cliente = _bridge(
        monkeypatch, _sesion_que_falla(99, lambda: ValueError("4xx-equiv"), contador), contador
    )
    salida = cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"})
    cliente.cerrar()
    assert salida == {"resultado": "error_origen"}
    assert contador["intentos"] == 1  # sin reintentos ante error no transitorio


def test_iserror_de_negocio_no_reintenta(monkeypatch):
    contador: dict = {}

    class _SesionIsError:
        def __init__(self, read, write):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        send_discover = _send_discover_legacy

        async def initialize(self):
            return None

        async def call_tool(self, name, args):
            contador["intentos"] = contador.get("intentos", 0) + 1

            class _R:
                isError = True
                structured_content = None
                content: ClassVar[list] = []

            return _R()

    cliente = _bridge(monkeypatch, _SesionIsError, contador)
    salida = cliente.invocar("consultar_cuentas_tool", {"jwt_usuario": "jwt"})
    cliente.cerrar()
    assert salida == {"resultado": "error_origen"}
    assert contador["intentos"] == 1
