"""Integración — ruta agente → gateway → MCP (T004 de la feature 002): E1, E2, E3.

Modela el gateway con un doble (`GatewayFake`) que exige credencial de aplicación y, cuando la
tiene, delega en el MCP real doblado (`McpClientFake`, que ejecuta el handler con core en
memoria). Así se valida, sin red ni gateway real:

- E1: ruta feliz con credencial válida → el cliente ve sus cuentas (pertenencia aguas arriba).
- E2/E3: sin credencial válida (gateway rechaza o está caído) → `error_origen`.
- INV-G3: el JWT de usuario cruza intacto (cli-002 sin cuentas ⇒ sólo ve lo suyo).
"""

from __future__ import annotations

from src.agent.tools.consultar_cuentas import construir_tool
from tests.conftest import McpClientFake, emitir_jwt


class GatewayFake:
    """Doble de la frontera: sin credencial de aplicación válida, no enruta al MCP."""

    def __init__(self, backend: McpClientFake, *, app_token: str | None) -> None:
        self._backend = backend
        self._app_token = app_token

    def listar_tools(self):
        # [012] El contrato de las tools lo publica el MCP detrás del gateway.
        return self._backend.listar_tools()

    def invocar(self, nombre_base, argumentos):
        if not self._app_token:
            # Rechazo de borde (apiKey mode strict) o gateway no disponible → fallo de origen.
            return {"resultado": "error_origen", "cuentas": []}
        return self._backend.invocar(nombre_base, argumentos)


def test_e1_ruta_feliz_via_gateway(core_demo):
    gateway = GatewayFake(McpClientFake(core_demo), app_token="tok-valido")
    tool = construir_tool(gateway, jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    assert salida["estado"] == "ok"
    assert len(salida["datos"]["cuentas"]) == 1


def test_e3_sin_credencial_el_gateway_rechaza(core_demo):
    gateway = GatewayFake(McpClientFake(core_demo), app_token=None)
    tool = construir_tool(gateway, jwt_usuario=emitir_jwt("cli-001"))
    salida = tool.invoke({})
    # La petición no llega al MCP: el agente lo trata como indisponibilidad (FR-008 / SC-007).
    assert salida["estado"] == "error_origen"
    assert salida["datos"]["cuentas"] == []


def test_jwt_de_usuario_cruza_intacto(core_demo):
    # Con credencial válida, la pertenencia la sigue resolviendo el MCP con el JWT (INV-G3):
    # cli-002 no tiene cuentas, así que no ve las de nadie más.
    gateway = GatewayFake(McpClientFake(core_demo), app_token="tok-valido")
    tool = construir_tool(gateway, jwt_usuario=emitir_jwt("cli-002"))
    salida = tool.invoke({})
    assert salida["estado"] == "sin_cuentas"
    assert salida["datos"]["cuentas"] == []
