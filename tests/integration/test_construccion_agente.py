"""Integración — [012] fail-fast al construir el agente (INV-A7 / clarificación Q3).

Si el agente no puede obtener `tools/list` del MCP (Gateway caído o credencial rechazada), la
construcción DEBE fallar de forma explícita y temprana: no se expone ninguna capacidad sin
descripción, sin modo degradado ni caché. Aquí el cliente de cuentas falla al listar; la excepción
se propaga desde `construir_agente`.
"""

from __future__ import annotations

import pytest

from src.agent.app import construir_agente
from tests.conftest import McpTarjetasClientFake, emitir_jwt


class _ClienteSinListado:
    """Cliente cuyo `listar_tools()` falla (Gateway no disponible)."""

    def listar_tools(self):
        raise RuntimeError("gateway no disponible")

    def invocar(self, nombre_base, argumentos):  # pragma: no cover - no debería llegar a invocarse
        raise RuntimeError("gateway no disponible")


def test_construccion_falla_rapido_si_no_hay_tools_list(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    with pytest.raises(RuntimeError):
        construir_agente(
            cliente_cuentas=_ClienteSinListado(),
            cliente_tarjetas=McpTarjetasClientFake(),
            jwt_usuario=emitir_jwt("cli-001"),
        )
