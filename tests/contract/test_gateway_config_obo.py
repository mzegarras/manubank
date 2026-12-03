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
    jwt_auth = _mcp()["policies"]["jwtAuth"]
    assert jwt_auth["header"] == "x-user-authorization"
    assert "manubank-gateway" in jwt_auth["audiences"]


def test_inv_g3_g4_cada_target_canjea_con_su_audiencia_y_scopes():
    esperado = {
        "mcp-cuentas": ("manubank-mcp-cuentas", {"cuentas:leer", "cuentas:movimientos:leer"}),
        "mcp-tarjetas": ("manubank-mcp-tarjetas", {"tarjetas:leer", "tarjetas:movimientos:leer"}),
        "mcp-reclamos": (
            "manubank-mcp-reclamos",
            {"reclamos:preparar", "reclamos:presentar", "reclamos:leer"},
        ),
    }
    for t in _mcp()["targets"]:
        aud, scopes = esperado[t["name"]]
        tx = t["backendAuth"]["oauthTokenExchange"]
        assert tx["grantType"] == "tokenExchange"
        assert tx["subjectToken"]["header"] == "x-user-authorization"
        assert tx["clientAuth"]["clientId"] == "gateway-manubank"
        assert tx["audiences"] == [aud]
        assert set(tx["scopes"]) == scopes


def test_inv_g4_ningun_target_recibe_la_audiencia_de_otro():
    auds = [t["backendAuth"]["oauthTokenExchange"]["audiences"][0] for t in _mcp()["targets"]]
    assert len(auds) == len(set(auds)), "audiencias por MCP deben ser únicas (no passthrough)"
