"""US2 / INV-A14 / SC-002 / FR-011 [014]: identidad por-petición vía ContextVar, sin cruce.

El agente (y sus tools) se construyen UNA vez, pero la identidad del usuario cambia por petición.
Verifica que `fabrica` inyecta como argumento `jwt_usuario` el valor del `ContextVar` de la petición
en curso (no uno fijo), que dos peticiones con JWT distintos no se filtran entre sí, y que sin
`ContextVar` cae al JWT de construcción (compatibilidad).
"""

from __future__ import annotations

from src.agent.contexto_identidad import fijar, reset
from src.agent.tools.fabrica import construir_tool_mcp
from tests.conftest import definiciones_cuentas


class _ClienteRegistrador:
    """ClienteMcp mínimo que registra el `jwt_usuario` recibido en cada invocación."""

    def __init__(self):
        self.vistos: list[str | None] = []

    def listar_tools(self):
        return definiciones_cuentas()  # schema real (incluye jwt_usuario, que fabrica excluye)

    def invocar(self, nombre_base, argumentos):
        self.vistos.append(argumentos.get("jwt_usuario"))
        return {"resultado": "ok", "cuentas": []}


def _tool(cliente, *, jwt_usuario):
    return construir_tool_mcp(
        cliente,
        nombre_base="consultar_cuentas_tool",
        capacidad="cuentas",
        nombre_agente="consultar_cuentas",
        jwt_usuario=jwt_usuario,
    )


def test_identidad_por_peticion_no_se_cruza():
    cliente = _ClienteRegistrador()
    tool = _tool(cliente, jwt_usuario="jwt-de-construccion")

    token = fijar("jwt-usuario-A")
    try:
        tool.invoke({})
    finally:
        reset(token)

    token = fijar("jwt-usuario-B")
    try:
        tool.invoke({})
    finally:
        reset(token)

    # Cada invocación llevó su propio JWT (la misma tool/sesión no "recuerda" el anterior).
    assert cliente.vistos == ["jwt-usuario-A", "jwt-usuario-B"]
    # El JWT nunca aparece como parámetro visible del LLM (sigue excluido del schema).
    assert "jwt_usuario" not in set(tool.args)


def test_sin_contextvar_cae_al_jwt_de_construccion():
    cliente = _ClienteRegistrador()
    tool = _tool(cliente, jwt_usuario="jwt-de-construccion")
    tool.invoke({})  # sin fijar el ContextVar
    assert cliente.vistos == ["jwt-de-construccion"]
