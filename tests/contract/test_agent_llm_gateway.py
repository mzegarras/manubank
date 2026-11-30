"""Contrato LLM Gateway del agente ([011]).

Verifica `contracts/propagacion-agente.md` sobre la construcción del modelo:
- INV-A1: con `llm_gateway_url`, `ChatAnthropic` sale por el gateway (`base_url`) y antepone
  `anthropic/` al modelo.
- INV-A2: se presenta el **token de aplicación** como credencial (no la clave del proveedor).
- INV-A6: se adjunta el `conversacionId` como cabecera `x-conversation-id` (nunca el `sub`).
- Sin `llm_gateway_url` se conserva el comportamiento previo (SDK por defecto, modelo sin prefijo).

No hace llamadas de red: solo inspecciona el objeto `ChatAnthropic` construido.
"""

from __future__ import annotations

import dataclasses

from src.agent.app import _construir_llm
from src.shared.config import cargar_config
from tests.conftest import emitir_jwt


def _config(**overrides):
    base = cargar_config()
    return dataclasses.replace(base, **overrides)


def test_modelo_sale_por_el_gateway_con_token_de_app_y_cabecera_de_conversacion():
    config = _config(
        llm_gateway_url="http://agentgateway:3000",
        gateway_app_token="tok-app-123",
        modelo_claude="claude-opus-4-8",
        jwt_secret=None,
    )
    jwt_usuario = emitir_jwt("cli-001", conversacion_id="conv-xyz")

    llm = _construir_llm(config, jwt_usuario)

    # INV-A1: base_url del gateway y modelo con prefijo anthropic/.
    assert llm.anthropic_api_url == "http://agentgateway:3000"
    assert llm.model == "anthropic/claude-opus-4-8"
    # INV-A2: credencial = token de aplicación del borde (no la clave del proveedor).
    assert llm.anthropic_api_key.get_secret_value() == "tok-app-123"
    # INV-A6: conversacionId como cabecera no sensible; nunca el sub.
    assert llm.default_headers == {"x-conversation-id": "conv-xyz"}
    assert "cli-001" not in str(llm.default_headers)


def test_sin_gateway_conserva_comportamiento_previo():
    config = _config(llm_gateway_url=None, modelo_claude="claude-opus-4-8")

    llm = _construir_llm(config, jwt_usuario=None)

    # Modelo sin prefijo y sin base_url del gateway (SDK por defecto, apunta a Anthropic).
    assert llm.model == "claude-opus-4-8"
    assert llm.anthropic_api_url != "http://agentgateway:3000"


def test_jwt_ilegible_omite_la_cabecera_sin_fallar():
    config = _config(llm_gateway_url="http://agentgateway:3000", gateway_app_token="tok")

    llm = _construir_llm(config, jwt_usuario="esto-no-es-un-jwt")

    # La cabecera de correlación es best-effort: si el JWT no es legible, no se añade.
    assert not llm.default_headers
