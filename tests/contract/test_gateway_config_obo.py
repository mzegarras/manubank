"""[018] Contrato de la config del gateway para la delegación OBO (INV-G1..G4).

Valida estructuralmente (parseo YAML) que: el borde conserva el app-token (apiKey), hay validación
route-level del JWT de usuario desde `x-user-authorization`, y cada target declara token-exchange
con SU audiencia y SUS scopes (mínimo privilegio por salto). No levanta el gateway.
"""

from __future__ import annotations

import pathlib

import yaml

_CFG = pathlib.Path("gateway/agentgateway/config.yaml")


def _mcp() -> dict:
    return yaml.safe_load(_CFG.read_text(encoding="utf-8"))["mcp"]


def test_inv_g2_borde_conserva_app_token_en_authorization():
    assert _mcp()["policies"]["apiKey"]["mode"] == "strict"


def test_inv_g1_jwt_auth_route_level_desde_cabecera_dedicada():
    # [018] Forma de agentgateway v1.7.0: el JWT de usuario se lee de la cabecera custom vía
    # `location.header.name` (no un `header:` plano), y la audiencia de borde es `manubank-gateway`.
    jwt_auth = _mcp()["policies"]["jwtAuth"]
    assert jwt_auth["location"]["header"]["name"] == "x-user-authorization"
    assert "manubank-gateway" in jwt_auth["audiences"]


def test_inv_g3_g4_cada_target_canjea_con_su_audiencia_y_scopes():
    # [018] La audiencia por-MCP NO va como parámetro `audience` (Keycloak lo trataría como clientId):
    # se pide como scope `aud-mcp-<x>` cuyo audience-mapper fija `aud=manubank-mcp-<x>`. El
    # `backendAuth` cuelga de `policies` (v1.7.0) y el subject token se lee de `subjectToken.source`.
    esperado = {
        "mcp-cuentas": ("aud-mcp-cuentas", {"cuentas:leer", "cuentas:movimientos:leer"}),
        "mcp-tarjetas": ("aud-mcp-tarjetas", {"tarjetas:leer", "tarjetas:movimientos:leer"}),
        "mcp-reclamos": (
            "aud-mcp-reclamos",
            {"reclamos:preparar", "reclamos:presentar", "reclamos:leer"},
        ),
    }
    for t in _mcp()["targets"]:
        aud_scope, caps = esperado[t["name"]]
        tx = t["policies"]["backendAuth"]["oauthTokenExchange"]
        assert tx["grantType"] == "tokenExchange"
        assert tx["subjectToken"]["source"]["header"]["name"] == "x-user-authorization"
        assert tx["clientAuth"]["clientId"] == "gateway-manubank"
        scopes = set(tx["scopes"])
        assert aud_scope in scopes  # audiencia por-MCP pedida como scope
        assert caps <= scopes  # scopes de capacidad downscopeados


def test_inv_g4_ningun_target_recibe_la_audiencia_de_otro():
    # cada target pide EXACTAMENTE un scope de audiencia `aud-mcp-<x>`, único por target (no passthrough)
    aud_scopes = []
    for t in _mcp()["targets"]:
        tx = t["policies"]["backendAuth"]["oauthTokenExchange"]
        auds = [s for s in tx["scopes"] if s.startswith("aud-mcp-")]
        assert len(auds) == 1, t["name"]
        aud_scopes.append(auds[0])
    assert len(aud_scopes) == len(set(aud_scopes)), "audiencia por MCP única (no passthrough)"
