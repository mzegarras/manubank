"""[014] #3: la aplicación (agente + puente MCP) se construye UNA sola vez por proceso.

`obtener_app(constructor)` memoiza la construcción: el grafo y el descubrimiento de tools ocurren una
vez; llamadas posteriores devuelven la misma instancia sin reconstruir.
"""

from __future__ import annotations

from src.agent import aplicacion


def test_obtener_app_construye_una_sola_vez():
    aplicacion.reiniciar()
    llamadas = {"n": 0}

    def constructor():
        llamadas["n"] += 1
        return ("agente", "bridge", "jwt")

    primera = aplicacion.obtener_app(constructor)
    segunda = aplicacion.obtener_app(constructor)

    assert primera is segunda  # misma instancia (singleton)
    assert llamadas["n"] == 1  # el constructor corre una sola vez
    aplicacion.reiniciar()
