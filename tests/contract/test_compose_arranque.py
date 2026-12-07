"""Contrato de orquestación (T008 de la feature 002): arranque y aislamiento de red.

Lectura estática de `docker-compose.yml` (sin levantar contenedores). Verifica el diseño de
red de la feature (FR-006, US1/US2):

- El agente depende del gateway (ordena el arranque; readiness lo cubre el agente — FR-007).
- El MCP de Cuentas NO publica puerto de host y vive solo en la red interna (FR-006).
- El agente vive solo en la red de borde (no comparte red con el MCP) — INV-G1.
- El gateway participa en ambas redes y su destino declarado del agente es el gateway (INV-A1).
"""

from __future__ import annotations

import pathlib

import yaml

_COMPOSE = pathlib.Path(__file__).resolve().parents[2] / "docker-compose.yml"


def _cargar():
    return yaml.safe_load(_COMPOSE.read_text(encoding="utf-8"))


def test_agente_depende_del_gateway_para_ordenar_arranque():
    compose = _cargar()
    agent = compose["services"]["agent"]
    depends = agent["depends_on"]
    assert "agentgateway" in depends
    # depends_on con condición (service_started): el agente parte tras el gateway.
    assert depends["agentgateway"]["condition"] == "service_started"


def test_gateway_expone_readiness_y_puerto_mcp():
    compose = _cargar()
    puertos = compose["services"]["agentgateway"]["ports"]
    publicados = [str(p).split(":")[0] for p in puertos]
    assert "3000" in publicados  # puerto MCP del gateway
    assert "15021" in publicados  # readiness (/healthz/ready) para validación de arranque


def test_mcp_cuentas_aislado_sin_puerto_de_host():
    compose = _cargar()
    mcp = compose["services"]["mcp-cuentas"]
    # FR-006: sin puerto de host.
    assert "ports" not in mcp or not mcp["ports"]
    # [008] En la red interna (gateway→MCP) y en la del vault (MCP→tokenización); [021] además en la
    # del core (MCP→core). Nunca en el borde (el agente no lo alcanza, Principio X).
    assert set(mcp["networks"]) == {"manubank-interna", "manubank-vault", "manubank-core"}
    assert "manubank-borde" not in mcp["networks"]


def test_vault_y_redis_aislados_del_borde():
    # [008] Principio X / SC-006: el vault y Redis solo viven en la red privada manubank-vault,
    # sin puerto de host y sin tocar el borde ni la interna del gateway.
    compose = _cargar()
    for servicio in ("tokenizacion", "redis"):
        svc = compose["services"][servicio]
        assert "ports" not in svc or not svc["ports"], f"{servicio} no debe exponer puerto de host"
        assert svc["networks"] == ["manubank-vault"], f"{servicio} solo en manubank-vault"


def test_gateway_no_toca_la_red_del_vault():
    # El Gateway no alcanza el vault (no comparte su red) — refuerza Principio X.
    compose = _cargar()
    assert "manubank-vault" not in compose["services"]["agentgateway"]["networks"]
    assert "manubank-vault" not in compose["services"]["agent"]["networks"]


def test_agente_solo_en_red_de_borde_y_apunta_al_gateway():
    compose = _cargar()
    agent = compose["services"]["agent"]
    assert agent["networks"] == ["manubank-borde"]  # INV-G1: no está en la interna
    assert "manubank-interna" not in agent["networks"]
    assert agent["environment"]["MANUBANK_MCP_GATEWAY_URL"] == "http://agentgateway:3000/mcp"


def test_gateway_en_borde_interna_y_observabilidad():
    # [011] El gateway suma la red de observabilidad (exporta trazas a Jaeger) además de borde e
    # interna. Sigue SIN tocar la red del vault (Principio X; ver test_gateway_no_toca_la_red_del_vault).
    compose = _cargar()
    redes = set(compose["services"]["agentgateway"]["networks"])
    assert redes == {"manubank-borde", "manubank-interna", "manubank-observabilidad"}


def test_jaeger_solo_en_observabilidad_y_ui_al_host():
    # [011] FR-013/SEC-006: Jaeger vive solo en la red de observabilidad (con el gateway); su UI
    # (16686) se publica al host para pruebas, pero el receptor OTLP (4317) NO se publica.
    compose = _cargar()
    jaeger = compose["services"]["jaeger"]
    assert jaeger["networks"] == ["manubank-observabilidad"]
    publicados = {str(p).split(":")[0] for p in jaeger.get("ports", [])}
    assert "16686" in publicados  # UI
    assert "4317" not in publicados  # OTLP no se expone al host


def test_agente_no_esta_en_observabilidad():
    # [011] INV-A3/FR-013: añadir Jaeger NO mete al agente en la red de observabilidad; el agente
    # no alcanza Jaeger ni, por su medio, a MCP/vault.
    compose = _cargar()
    assert "manubank-observabilidad" not in compose["services"]["agent"]["networks"]


def test_llm_gateway_clave_del_proveedor_solo_en_el_gateway():
    # [011] FR-002/INV-A2: el agente sale al modelo por el gateway y NO custodia la clave del
    # proveedor; el gateway sí la recibe (desde el .env del host).
    compose = _cargar()
    agent = compose["services"]["agent"]
    gateway = compose["services"]["agentgateway"]
    # El bloque llm del gateway escucha en su propio bind (:4000), distinto del MCP (:3000).
    assert agent["environment"]["MANUBANK_LLM_GATEWAY_URL"] == "http://agentgateway:4000"
    # El agente anula la clave del proveedor (aunque el .env la defina para el gateway).
    assert agent["environment"]["ANTHROPIC_API_KEY"] == ""
    # El gateway sí la referencia (inyectada desde el entorno del host).
    assert "ANTHROPIC_API_KEY" in gateway["environment"]
