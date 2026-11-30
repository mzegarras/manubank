"""Cliente real del MCP de Tarjetas sobre streamable-http (vía el gateway / agentgateway).

Implementa el protocolo `McpTarjetasClient` llamando a la operación `consultar_tarjetas_tool`
del servidor MCP. `base_url` apunta SIEMPRE al gateway (Principio IV: el agente nunca toca el
MCP ni el core directamente — INV-A1); el agente no conoce la dirección interna del nuevo MCP
(valida 002 FR-010: una capacidad nueva se publica tras el gateway sin recablear el agente).

Frontera de confianza (feature 002): el cliente presenta una **credencial de aplicación** al
gateway como cabecera `Authorization: Bearer <token>`. Es independiente del JWT de usuario, que
sigue viajando como argumento de la tool y se reenvía intacto.

Si la conexión con el gateway falla (gateway caído o credencial rechazada), se mapea a
`error_origen` para que el agente informe indisponibilidad con cortesía (FR-012), en lugar de
propagar una excepción o dar por buena la consulta.
"""

from __future__ import annotations

import asyncio
import contextlib
import json

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from src.agent.clients.resolucion import resolver_nombre_tool


class _OrigenMcpError(Exception):
    """[011] El MCP señaló un fallo de origen a nivel de protocolo (isError) — D-ERR / INV-A9."""


class McpTarjetasHttp:
    def __init__(
        self, base_url: str, *, app_token: str | None = None, conversacion_id: str | None = None
    ) -> None:
        # p. ej. http://agentgateway:3000/mcp (la URL del gateway).
        self._url = base_url
        # Credencial de aplicación agente→gateway (de la config, no del LLM).
        self._app_token = app_token
        # [011] conversacionId para correlación de trazas (cabecera no sensible; nunca el sub).
        self._conversacion_id = conversacion_id

    def consultar_tarjetas(self, *, jwt_usuario: str | None, tipo: str | None) -> dict:
        argumentos: dict[str, str | int] = {"jwt_usuario": jwt_usuario or ""}
        if tipo:
            argumentos["tipo"] = tipo
        try:
            return asyncio.run(self._llamar("consultar_tarjetas_tool", argumentos))
        except Exception:  # noqa: BLE001 — cualquier fallo de transporte con el gateway (caído,
            # no listo o credencial rechazada) se mapea a fallo de origen (FR-012); no se propaga
            # ni se filtra el detalle técnico.
            return {"resultado": "error_origen", "tarjetas": []}

    def consultar_movimientos_tarjeta(
        self,
        *,
        jwt_usuario: str | None,
        anio: int | None,
        mes: int | None,
        tipo: str | None,
        id_ref: str | None = None,
        desde: int = 0,
    ) -> dict:
        """Movimientos de tarjeta vía el mismo gateway (cliente por-MCP, [004] D2).

        `id_ref` ([009]): selector opcional de una tarjeta concreta; la referencia opaca de una
        consulta previa. Se reenvía al MCP, que la resuelve y valida la pertenencia. No altera la
        identidad (viaja en el JWT).
        `desde` ([007]): desplazamiento de paginación; se reenvía solo si es distinto de 0.
        """
        argumentos: dict[str, str | int] = {"jwt_usuario": jwt_usuario or ""}
        if anio is not None:
            argumentos["anio"] = anio
        if mes is not None:
            argumentos["mes"] = mes
        if tipo:
            argumentos["tipo"] = tipo
        if id_ref:
            argumentos["id_ref"] = id_ref
        if desde:
            argumentos["desde"] = desde
        try:
            return asyncio.run(self._llamar("consultar_movimientos_tarjeta_tool", argumentos))
        except Exception:  # noqa: BLE001 — fallo de transporte → error_origen (FR-013).
            return {"resultado": "error_origen", "periodo": None, "movimientos": []}

    async def _llamar(self, nombre_base: str, argumentos: dict) -> dict:
        # Cliente HTTP con la credencial de aplicación y, [011], la cabecera de correlación de
        # trazas `x-conversation-id` (no sensible). El `traceparent` lo inyecta automáticamente la
        # instrumentación httpx cuando el tracing está activo (INV-A5/A6).
        headers: dict[str, str] = {}
        if self._app_token:
            headers["Authorization"] = f"Bearer {self._app_token}"
        if self._conversacion_id:
            headers["x-conversation-id"] = self._conversacion_id
        http_client = httpx.AsyncClient(headers=headers) if headers else None
        try:
            async with (
                streamable_http_client(self._url, http_client=http_client) as (read, write),
                ClientSession(read, write) as session,
            ):
                await session.initialize()
                # El gateway multi-target puede prefijar el nombre; se resuelve el real.
                nombre_tool = await resolver_nombre_tool(session, nombre_base)
                resultado = await session.call_tool(nombre_tool, argumentos)
                # [011] D-ERR: fallo de origen señalado como isError → se trata como error_origen
                # (cada método lo mapea a su forma de resultado). INV-A9.
                if getattr(resultado, "isError", False):
                    raise _OrigenMcpError()
                return _extraer_dict(resultado)
        finally:
            if http_client is not None:
                with contextlib.suppress(Exception):
                    await http_client.aclose()


def _extraer_dict(resultado) -> dict:
    """Obtiene el dict de salida del CallToolResult (structured o texto JSON)."""
    structured = getattr(resultado, "structured_content", None)
    if isinstance(structured, dict):
        return structured
    for bloque in getattr(resultado, "content", []) or []:
        texto = getattr(bloque, "text", None)
        if texto:
            try:
                return json.loads(texto)
            except json.JSONDecodeError:
                continue
    # Si el MCP reportó error de transporte, lo tratamos como fallo de origen.
    return {"resultado": "error_origen", "tarjetas": []}
