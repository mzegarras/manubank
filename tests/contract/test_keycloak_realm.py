"""Contract test del realm export de Keycloak (`[017]`, contracts/keycloak-realm.md).

Valida la ESTRUCTURA del realm versionado (sin levantar Keycloak): clientes de servicio, scopes por
MCP, audiencias por consumidor y usuario de prueba con la terna. INV-K17..K20.
"""

from __future__ import annotations

import json
import pathlib

import pytest

_REALM = pathlib.Path(__file__).resolve().parents[2] / "keycloak" / "realms" / "manubank-realm.json"


@pytest.fixture(scope="module")
def realm() -> dict:
    return json.loads(_REALM.read_text())


@pytest.fixture(scope="module")
def clientes(realm) -> dict:
    return {c["clientId"]: c for c in realm["clients"]}


def _audiencias(cliente: dict) -> set[str]:
    # [018] Recoge audiencias custom (string) y por-cliente (clientId). app-agente añade el cliente
    # `gateway-manubank` para el guard de audiencia del canje OBO, además del custom `manubank-gateway`.
    aud = set()
    for m in cliente.get("protocolMappers", []):
        if m.get("protocolMapper") == "oidc-audience-mapper":
            cfg = m.get("config", {})
            if "included.custom.audience" in cfg:
                aud.add(cfg["included.custom.audience"])
            if "included.client.audience" in cfg:
                aud.add(cfg["included.client.audience"])
    return aud


def test_inv_k17_clientes_de_servicio_y_usuario(clientes):
    servicio = [
        "agente-manubank",
        "gateway-manubank",
        "mcp-cuentas",
        "mcp-tarjetas",
        "mcp-reclamos",
    ]
    for cid in servicio:
        assert cid in clientes, f"falta cliente de servicio {cid}"
        c = clientes[cid]
        assert c["serviceAccountsEnabled"] is True
        assert c["standardFlowEnabled"] is False
        assert c["publicClient"] is False
    # Cliente de usuario direct-grant.
    assert clientes["app-agente"]["directAccessGrantsEnabled"] is True


def test_inv_k19_scopes_de_vault_minimo_privilegio(clientes):
    # [018] Los scopes de tipo del vault pasan a optionalClientScopes: el MCP los REQUIERE en el
    # canje encadenado MCP→vault (parameterized-scopes), ya no por defecto en todo token.
    # [021] mcp-cuentas gana además los scopes del canje MCP→core (aud-core + capacidades del core),
    # también OPCIONALES (mínimo privilegio: se piden por capacidad, no por defecto).
    assert set(clientes["mcp-cuentas"]["optionalClientScopes"]) == {
        "tokens:cuenta:emitir",
        "tokens:cuenta:resolver",
        "aud-core",
        "core:cuentas:leer",
        "core:cuentas:movimientos:leer",
        "core:pagos:registrar",
        "core:pagos:capturar",
        "core:pagos:cancelar",
    }
    # [031] mcp-tarjetas gana además los scopes del canje MCP→core-tarjetas (aud-core-tarjetas +
    # capacidades de lectura), también OPCIONALES (mínimo privilegio, se piden por capacidad).
    assert set(clientes["mcp-tarjetas"]["optionalClientScopes"]) == {
        "tokens:tarjeta:emitir",
        "tokens:tarjeta:resolver",
        "aud-core-tarjetas",
        "core:tarjetas:leer",
        "core:tarjetas:movimientos:leer",
    }
    # mcp-reclamos NO tokeniza ⇒ sin scopes de vault.
    assert not clientes["mcp-reclamos"].get("optionalClientScopes")


def test_inv_k20_audiencias_por_consumidor(clientes):
    # [018] gateway-manubank ya NO lleva `aud` estática (manubank-mcp): hace token-exchange por
    # target hacia audiencias POR MCP (manubank-mcp-cuentas/-tarjetas/-reclamos). mcp-reclamos pasa
    # de la audiencia compartida a la suya propia (mínimo privilegio por salto).
    assert _audiencias(clientes["agente-manubank"]) == {"manubank-gateway"}
    assert _audiencias(clientes["gateway-manubank"]) == set()
    assert _audiencias(clientes["mcp-cuentas"]) == {"manubank-vault"}
    assert _audiencias(clientes["mcp-tarjetas"]) == {"manubank-vault"}
    assert _audiencias(clientes["mcp-reclamos"]) == {"manubank-mcp-reclamos"}
    # la audiencia compartida 'manubank-mcp' ya no la lleva ningún cliente
    todas = set().union(*(_audiencias(c) for c in clientes.values()))
    assert "manubank-mcp" not in todas


def test_inv_k19_scopes_declarados_en_el_realm(realm):
    nombres = {s["name"] for s in realm["clientScopes"]}
    assert {
        "tokens:cuenta:emitir",
        "tokens:cuenta:resolver",
        "tokens:tarjeta:emitir",
        "tokens:tarjeta:resolver",
    } <= nombres


def test_inv_k18_usuario_de_prueba_con_terna(realm, clientes):
    usuarios = {u["username"]: u for u in realm["users"]}
    assert "cli-001" in usuarios
    u = usuarios["cli-001"]
    assert u["id"] == "cli-001"  # sub alineado con las fixtures del core fake
    assert u["attributes"]["conversacionId"] == ["conv-demo-1"]
    # El cliente app-agente proyecta conversacionId al claim (mapper).
    mappers = {m["name"] for m in clientes["app-agente"].get("protocolMappers", [])}
    assert "conversacionId" in mappers
