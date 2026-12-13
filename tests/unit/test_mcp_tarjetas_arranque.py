"""FR-018 / SC-003 [031]: el arranque del MCP de tarjetas NO instancia el doble en memoria.

Verificación por inspección del código fuente + del constructor: `src/mcp_tarjetas/server.py` no
**instancia** ni **importa** `CoreTarjetasFake`, y `_construir_core()` devuelve siempre un
`CoreTarjetasHttp` (research D6). Se comprueba la instanciación (`CoreTarjetasFake(`) y el símbolo en el
espacio de nombres del módulo, no la mera aparición del nombre en un comentario.
"""

from __future__ import annotations

from pathlib import Path


def test_server_no_instancia_ni_importa_core_fake():
    fuente = Path("src/mcp_tarjetas/server.py").read_text(encoding="utf-8")
    assert "CoreTarjetasFake(" not in fuente  # no se instancia en el camino del producto (FR-018)

    from src.mcp_tarjetas import server

    assert not hasattr(server, "CoreTarjetasFake")  # ni siquiera se importa al namespace del server


def test_construir_core_devuelve_http():
    from src.mcp_tarjetas import server
    from src.mcp_tarjetas.clients.core_tarjetas import CoreTarjetasHttp

    core = server._construir_core()
    assert isinstance(core, CoreTarjetasHttp)
