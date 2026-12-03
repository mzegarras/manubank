"""[018] Contrato del realm de Keycloak para la delegación OBO (INV-R1..R3).

Valida estructuralmente el JSON del realm: audiencias por MCP (no la compartida en cuentas/tarjetas),
`aud=manubank-gateway` del JWT de usuario, scopes de capacidad y token-exchange habilitado en los
clientes que canjean. No levanta Keycloak.
"""

from __future__ import annotations

import json
import pathlib

_REALM = json.loads(pathlib.Path("keycloak/realms/manubank-realm.json").read_text(encoding="utf-8"))
_SCOPES = {cs["name"] for cs in _REALM["clientScopes"]}
_CLIENTES = {c["clientId"]: c for c in _REALM["clients"]}


def _audiencias(cliente: dict) -> set[str]:
    """Audiencias que el cliente añade: custom (string) y/o por-cliente (clientId). [018] el canje
    OBO estándar exige que el cliente que canjea esté en la `aud` del subject token como CLIENTE, por
    eso app-agente añade también `gateway-manubank` (por-cliente) además del custom `manubank-gateway`.
    """
    out = set()
    for m in cliente.get("protocolMappers", []):
        if m.get("protocolMapper") == "oidc-audience-mapper":
            cfg = m.get("config", {})
            if "included.custom.audience" in cfg:
                out.add(cfg["included.custom.audience"])
            if "included.client.audience" in cfg:
                out.add(cfg["included.client.audience"])
    return out


def test_inv_r3_existen_los_scopes_de_capacidad():
    requeridos = {
        "cuentas:leer",
        "cuentas:movimientos:leer",
        "tarjetas:leer",
        "tarjetas:movimientos:leer",
        "reclamos:preparar",
        "reclamos:presentar",
        "reclamos:leer",
    }
    assert requeridos <= _SCOPES


def test_inv_r2_jwt_de_usuario_tiene_aud_gateway():
    # [018] `manubank-gateway` (custom, lo valida la jwtAuth del borde) + `gateway-manubank` (cliente,
    # lo exige el guard de audiencia del canje OBO estándar de Keycloak para que el gateway canjee).
    assert _audiencias(_CLIENTES["app-agente"]) == {"manubank-gateway", "gateway-manubank"}


def test_inv_r1_audiencias_por_mcp_y_sin_la_compartida():
    # reclamos deja de usar la audiencia compartida 'manubank-mcp'
    assert _audiencias(_CLIENTES["mcp-reclamos"]) == {"manubank-mcp-reclamos"}
    # cuentas/tarjetas solo apuntan al vault (su app-token de servicio), no a 'manubank-mcp'
    assert _audiencias(_CLIENTES["mcp-cuentas"]) == {"manubank-vault"}
    assert _audiencias(_CLIENTES["mcp-tarjetas"]) == {"manubank-vault"}
    # la audiencia compartida ya no aparece en ningún cliente
    todas = set().union(*(_audiencias(c) for c in _CLIENTES.values()))
    assert "manubank-mcp" not in todas


def test_inv_r3_token_exchange_habilitado_en_los_que_canjean():
    for cid in ("gateway-manubank", "mcp-cuentas", "mcp-tarjetas"):
        attrs = _CLIENTES[cid].get("attributes", {})
        assert attrs.get("standard.token.exchange.enabled") == "true", cid
