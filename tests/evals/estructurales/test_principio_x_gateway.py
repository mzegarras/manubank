"""Eval estructural — Principio X: frontera de confianza del Gateway [006] (INV-EV7).

Fija el estado actual conforme (no cambia nada): el Gateway publica solo los MCP destinados al
agente; los servicios internos (core, tokenización) NO son targets; el borde exige credencial.
Hereda SEC-002 (el tramo gateway→MCP se apoya en aislamiento de red), que no es objeto de 006.
"""

from __future__ import annotations

import pathlib

import yaml

_CFG = pathlib.Path("gateway/agentgateway/config.yaml")
_TARGETS_PERMITIDOS = {"mcp-cuentas", "mcp-tarjetas", "mcp-reclamos"}  # [013] +reclamos


def _config() -> dict:
    return yaml.safe_load(_CFG.read_text(encoding="utf-8"))


def test_servicios_internos_no_se_publican_como_target():
    targets = _config()["mcp"]["targets"]
    hosts = [t["mcp"]["host"] for t in targets]
    for host in hosts:
        assert "tokeniz" not in host.lower(), f"se publica tokenización: {host}"
        assert "core" not in host.lower(), f"se publica el core: {host}"
    nombres = {t["name"] for t in targets}
    assert nombres <= _TARGETS_PERMITIDOS, f"targets inesperados: {nombres - _TARGETS_PERMITIDOS}"


def test_borde_exige_credencial_de_aplicacion():
    apikey = _config()["mcp"]["policies"]["apiKey"]
    assert apikey["mode"] == "strict"


def test_core_tarjetas_no_es_target_del_gateway():
    """[031] El core de tarjetas es servicio interno: NO se publica como target (FR-013, Principio X)."""
    targets = _config()["mcp"]["targets"]
    nombres = {t["name"] for t in targets}
    hosts = [t["mcp"]["host"] for t in targets]
    assert "core-tarjetas" not in nombres
    assert all("core-tarjetas" not in h for h in hosts)
