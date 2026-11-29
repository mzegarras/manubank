"""Contrato del gateway (T010 de la feature 002): solo publica cuentas (INV-G4 / SC-004).

Lectura estática de `gateway/agentgateway/config.yaml`. Verifica que:

- Hay exactamente UN target y es `mcp-cuentas` (ningún servicio interno publicado — FR-005).
- No se referencia el core ni la tokenización (0 servicios internos accesibles — SC-004).
- El borde exige credencial de aplicación (apiKey, mode: strict) — FR-011.
- El puerto MCP del gateway es 3000.
"""

from __future__ import annotations

import pathlib

import yaml

_CONFIG = pathlib.Path(__file__).resolve().parents[2] / "gateway" / "agentgateway" / "config.yaml"


def _cargar():
    return yaml.safe_load(_CONFIG.read_text(encoding="utf-8"))


def test_un_unico_target_mcp_cuentas():
    mcp = _cargar()["mcp"]
    targets = mcp["targets"]
    assert len(targets) == 1
    assert targets[0]["name"] == "mcp-cuentas"
    assert targets[0]["mcp"]["host"] == "http://mcp-cuentas:8000/mcp"


def test_no_publica_servicios_internos():
    # Ningún target/ruta hacia core o tokenización (SC-004 = 0 servicios internos).
    # Se inspecciona la estructura publicada (hosts de los targets), no los comentarios.
    mcp = _cargar()["mcp"]
    hosts = [t["mcp"]["host"].lower() for t in mcp["targets"]]
    for host in hosts:
        assert "tokeniz" not in host
        assert "core" not in host
    # El único host publicado es el MCP de Cuentas.
    assert hosts == ["http://mcp-cuentas:8000/mcp"]


def test_borde_exige_credencial_de_aplicacion():
    mcp = _cargar()["mcp"]
    apikey = mcp["policies"]["apiKey"]
    assert apikey["mode"] == "strict"  # una credencial válida DEBE estar presente
    assert apikey["keys"], "debe declararse al menos una clave esperada"
    # La clave viene por entorno (referencia $VAR), nunca una clave real inline.
    assert str(apikey["keys"][0]["key"]).startswith("$")


def test_puerto_mcp_3000():
    assert _cargar()["mcp"]["port"] == 3000
