"""Contrato del gateway (T010 de la feature 002; actualizado en 003): solo capacidades del
agente, ningún servicio interno (INV-G4 / SC-004).

Lectura estática de `gateway/agentgateway/config.yaml`. Verifica que:

- Solo se publican capacidades destinadas al agente: `mcp-cuentas` (001) y `mcp-tarjetas`
  (003). Añadir una capacidad = añadir un target (002 FR-010 / 003 FR-014).
- No se referencia el core ni la tokenización (0 servicios internos accesibles — FR-005/SC-004).
- El borde exige credencial de aplicación (apiKey, mode: strict) — FR-011.
- El puerto MCP del gateway es 3000.
"""

from __future__ import annotations

import pathlib

import yaml

_CONFIG = pathlib.Path(__file__).resolve().parents[2] / "gateway" / "agentgateway" / "config.yaml"


def _cargar():
    return yaml.safe_load(_CONFIG.read_text(encoding="utf-8"))


def test_targets_son_capacidades_del_agente():
    mcp = _cargar()["mcp"]
    targets = mcp["targets"]
    nombres = {t["name"] for t in targets}
    hosts = {t["mcp"]["host"] for t in targets}
    # Capacidades destinadas al agente: cuentas (001), tarjetas (003) y reclamos (013).
    assert nombres == {"mcp-cuentas", "mcp-tarjetas", "mcp-reclamos"}
    assert hosts == {
        "http://mcp-cuentas:8000/mcp",
        "http://mcp-tarjetas:8000/mcp",
        "http://mcp-reclamos:8000/mcp",
    }


def test_no_publica_servicios_internos():
    # Ningún target/ruta hacia core o tokenización (SC-004 = 0 servicios internos).
    # Se inspecciona la estructura publicada (hosts de los targets), no los comentarios.
    mcp = _cargar()["mcp"]
    hosts = [t["mcp"]["host"].lower() for t in mcp["targets"]]
    for host in hosts:
        assert "tokeniz" not in host
        assert "core" not in host
    # Solo se publican capacidades del agente (cuentas, tarjetas y reclamos), nada interno.
    assert set(hosts) == {
        "http://mcp-cuentas:8000/mcp",
        "http://mcp-tarjetas:8000/mcp",
        "http://mcp-reclamos:8000/mcp",
    }


def test_borde_exige_credencial_de_aplicacion():
    mcp = _cargar()["mcp"]
    apikey = mcp["policies"]["apiKey"]
    assert apikey["mode"] == "strict"  # una credencial válida DEBE estar presente
    assert apikey["keys"], "debe declararse al menos una clave esperada"
    # La clave viene por entorno (referencia $VAR), nunca una clave real inline.
    assert str(apikey["keys"][0]["key"]).startswith("$")


def test_puerto_mcp_3000():
    assert _cargar()["mcp"]["port"] == 3000


def test_modo_stateless():
    # [014] Sin gestión de Mcp-Session-Id → sin 404 al reiniciar el gateway; escalable sin estado.
    assert _cargar()["mcp"]["statefulMode"] == "stateless"


def test_inv_024_6_as_stepup_no_es_target_ni_mcp_expone_puerto():
    """[024] El AS de step-up es un AS de borde, NO una capacidad del agente: no es target del
    gateway. Y el MCP de cuentas sigue sin puerto de host (polling saliente, sin callback)."""
    mcp = _cargar()["mcp"]
    nombres = {t["name"] for t in mcp["targets"]}
    assert "pago-stepup-as" not in nombres
    for t in mcp["targets"]:
        assert "stepup" not in t["mcp"]["host"].lower()
    compose = yaml.safe_load(
        (_CONFIG.resolve().parents[2] / "docker-compose.yml").read_text(encoding="utf-8")
    )
    assert (
        "ports" not in compose["services"]["mcp-cuentas"]
    ), "mcp-cuentas no debe exponer puerto de host (Principio X)"
