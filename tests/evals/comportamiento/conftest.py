"""Harness de evals de comportamiento [006] (Principio IX, INV-EV3).

Ejecuta el agente real (LangChain + Claude) con core fake + JWT de prueba. Se **omite** si no
hay `ANTHROPIC_API_KEY` (nunca falla por su ausencia): la puerta automática son las evals
estructurales; estas se corren deliberadamente antes de integrar cambios de texto.
"""

from __future__ import annotations

import os

import pytest

from src.agent.app import construir_agente
from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt


@pytest.fixture(autouse=True)
def _requiere_credencial():
    if not os.getenv("ANTHROPIC_API_KEY"):
        pytest.skip("eval de comportamiento: requiere ANTHROPIC_API_KEY")


def _texto(contenido) -> str:
    """El contenido de Claude puede ser str o lista de bloques; lo normaliza a texto plano."""
    if isinstance(contenido, str):
        return contenido
    partes = []
    for bloque in contenido or []:
        if isinstance(bloque, dict):
            partes.append(bloque.get("text", ""))
        else:
            partes.append(getattr(bloque, "text", "") or str(bloque))
    return " ".join(partes)


@pytest.fixture
def responder_factory():
    """Factory: construye un `responder(mensaje)` con los clientes (de MCP) que se le pasen.

    Útil para escenarios con clientes a medida (p. ej. un origen que falla, US5).
    """

    def _make(cliente_cuentas, cliente_tarjetas, *, jwt_usuario, cliente_reclamos=None):
        agente = construir_agente(
            cliente_cuentas=cliente_cuentas,
            cliente_tarjetas=cliente_tarjetas,
            cliente_reclamos=cliente_reclamos,  # [013] opcional; si None, sin tools de reclamos
            jwt_usuario=jwt_usuario,
        )

        def _ask(mensaje: str) -> str:
            resultado = agente.invoke({"messages": [("user", mensaje)]})
            return _texto(resultado["messages"][-1].content)

        return _ask

    return _make


@pytest.fixture
def responder(responder_factory, core_demo_movimientos_cuenta, core_demo_movimientos_tarjeta):
    """`responder(mensaje, sub=..., autenticado=...)` con los fakes por defecto (cli-001)."""

    def _responder(mensaje: str, *, sub: str = "cli-001", autenticado: bool = True) -> str:
        return responder_factory(
            McpClientFake(core_demo_movimientos_cuenta),
            McpTarjetasClientFake(core_demo_movimientos_tarjeta),
            jwt_usuario=emitir_jwt(sub) if autenticado else None,
        )(mensaje)

    return _responder
