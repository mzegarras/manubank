"""Pruebas de configuración del modo de datos del MCP de cuentas [023].

Fijan como invariante que el **core real** es el valor por defecto del producto y que el doble en
memoria (`CoreCuentasFake`) requiere opt-in explícito (confinado a pruebas). Ver
`specs/023-mcp-cuentas-core-real/contracts/core-modo-datos.md` (INV-023-1, INV-023-2) y
`data-model.md` §1 (`core_fake`, `core_cuentas_url`).
"""

from __future__ import annotations

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake, CoreCuentasHttp
from src.shared.config import cargar_config

_VARS_CORE = (
    "MANUBANK_CORE_FAKE",
    "MANUBANK_CORE_CUENTAS_URL",
    "MANUBANK_CORE_OBO",
)


def _limpiar_entorno(monkeypatch):
    for var in _VARS_CORE:
        monkeypatch.delenv(var, raising=False)


def test_inv_023_1_core_real_por_defecto(monkeypatch):
    """Sin variables de entorno MANUBANK_CORE_*, el producto usa el core real por defecto."""
    _limpiar_entorno(monkeypatch)
    config = cargar_config()
    assert config.core_fake is False
    assert config.core_cuentas_url.endswith(":9004")


def test_inv_023_1_fake_requiere_opt_in_explicito(monkeypatch):
    """El doble en memoria solo se activa con MANUBANK_CORE_FAKE=true explícito."""
    _limpiar_entorno(monkeypatch)
    monkeypatch.setenv("MANUBANK_CORE_FAKE", "true")
    assert cargar_config().core_fake is True


def test_inv_023_2_construir_core_devuelve_http_por_defecto(monkeypatch):
    """Con el default (modo real), `_construir_core()` devuelve el cliente HTTP (no el doble).

    No hace red: `CoreCuentasHttp.__init__` es perezoso (solo guarda la URL).
    """
    from src.mcp_cuentas import server

    _limpiar_entorno(monkeypatch)
    monkeypatch.setattr(server, "_config", cargar_config())
    assert isinstance(server._construir_core(), CoreCuentasHttp)


def test_inv_023_2_construir_core_fake_con_opt_in(monkeypatch):
    """Con MANUBANK_CORE_FAKE=true explícito, `_construir_core()` devuelve el doble en memoria."""
    from src.mcp_cuentas import server

    _limpiar_entorno(monkeypatch)
    monkeypatch.setenv("MANUBANK_CORE_FAKE", "true")
    monkeypatch.setattr(server, "_config", cargar_config())
    assert isinstance(server._construir_core(), CoreCuentasFake)


# ---- [031] Core de tarjetas: real por defecto; el MCP de tarjetas nunca ramifica a fake ----


def test_inv_031_core_tarjetas_url_por_defecto(monkeypatch):
    """Sin variables MANUBANK_CORE_*, `core_tarjetas_url` apunta al core real (:9001)."""
    _limpiar_entorno(monkeypatch)
    monkeypatch.delenv("MANUBANK_CORE_TARJETAS_URL", raising=False)
    config = cargar_config()
    assert config.core_fake is False
    assert config.core_tarjetas_url.endswith(":9001")


def test_inv_031_construir_core_tarjetas_siempre_http(monkeypatch):
    """`_construir_core()` del MCP de tarjetas devuelve el cliente HTTP incluso con
    MANUBANK_CORE_FAKE=true (el fake quedó confinado a pruebas; no hay rama de producto, FR-018)."""
    from src.mcp_tarjetas import server
    from src.mcp_tarjetas.clients.core_tarjetas import CoreTarjetasHttp

    _limpiar_entorno(monkeypatch)
    monkeypatch.setenv("MANUBANK_CORE_FAKE", "true")
    monkeypatch.setattr(server, "_config", cargar_config())
    assert isinstance(server._construir_core(), CoreTarjetasHttp)
