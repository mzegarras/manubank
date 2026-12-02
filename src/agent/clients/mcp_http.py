"""Cliente HTTP genérico del Gateway (agentgateway) sobre streamable-http [012].

Un **único** cliente sirve TODAS las capacidades publicadas tras el Gateway (no hay un cliente
por-target: el agente ve una sola URL de Gateway). Expone:

- `listar_tools()`: las definiciones de `tools/list` (nombre + descripción + schema), memoizadas por
  instancia. De aquí el agente deriva descripción y schema de cada tool (fuente única, Principio II).
  Un fallo se **propaga**: lo usa la construcción del agente, que debe fallar rápido si no puede
  obtener el contrato de las tools (INV-A7 / [012] Q3).
- `invocar(nombre_base, argumentos)`: ejecuta la tool cuyo nombre publicado termina en `nombre_base`
  (tolera el prefijo del Gateway multi-target vía `resolver_nombre_tool`). Al invocar, el wrapper del
  agente solo añade `jwt_usuario`; el cliente no conoce capacidades concretas. Si el Gateway falla
  (caído o credencial rechazada) o el MCP señala `isError` (fallo de origen a nivel de protocolo,
  D-ERR [011]), se mapea a `{"resultado": "error_origen"}` (FR-008/INV-A9), sin propagar la excepción
  ni filtrar detalle técnico.

`base_url` apunta SIEMPRE al Gateway (Principio IV/X: el agente nunca toca el MCP ni el core
directamente — INV-A1/A8). Frontera de confianza (feature 002): el cliente presenta una **credencial
de aplicación** como `Authorization: Bearer <token>` (FR-011 / INV-A2), independiente del JWT de
usuario que viaja como argumento `jwt_usuario` de la tool (INV-G3); la credencial no se registra ni se
devuelve. [011] `x-conversation-id` (no sensible) para correlación de trazas; el `traceparent` lo
inyecta la instrumentación httpx cuando el tracing está activo (INV-A5/A6).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client._probe import negotiate_auto
from mcp.client.streamable_http import streamable_http_client

from src.agent.clients.definicion import DefinicionTool


async def _abrir_sesion(session: ClientSession) -> None:
    """Negocia la **última** versión del protocolo MCP soportada por ambos extremos.

    `negotiate_auto` sondea `server/discover` a la versión moderna más reciente que conoce el SDK
    (p. ej. 2026-07-28) y, si el gateway no la soporta, **cae con elegancia** al handshake legacy
    (`initialize`). Reemplaza al `session.initialize()` directo, que quedaba fijado a versiones
    legacy. Solo errores de transporte se propagan; la incompatibilidad real es la única excepción
    de protocolo que no se degrada (lo gestiona el SDK)."""
    await negotiate_auto(session)


class _OrigenMcpError(Exception):
    """[011] El MCP señaló un fallo de origen a nivel de protocolo (isError) — D-ERR / INV-A9."""


def _emparejar_nombre(nombres: list[str], base: str) -> str:
    """Elige el nombre publicado por el gateway que corresponde a `base`, tolerando el prefijo del
    target. Misma lógica que `resolucion.resolver_nombre_tool`, pero sobre una lista ya obtenida (sin
    volver a pedir `tools/list`)."""
    if base in nombres:  # 1) exacto (target único, sin prefijo)
        return base
    for nombre in nombres:  # 2) prefijado por target: '<target><sep><base>'
        if nombre.endswith(base):
            return nombre
    for nombre in nombres:  # 3) último recurso: subcadena
        if base in nombre:
            return nombre
    return base  # 4) no se encontró: el gateway responderá el error correspondiente


class McpGatewayHttp:
    def __init__(
        self, base_url: str, *, app_token: str | None = None, conversacion_id: str | None = None
    ) -> None:
        # p. ej. http://agentgateway:3000/mcp (la URL del gateway).
        self._url = base_url
        # Credencial de aplicación agente→gateway (de la config, no del LLM).
        self._app_token = app_token
        # [011] conversacionId para correlación de trazas (cabecera no sensible; nunca el sub).
        self._conversacion_id = conversacion_id
        # [012] Memoiza las definiciones de `tools/list` por instancia (se consultan una vez).
        self._defs_cache: list[DefinicionTool] | None = None
        # [013] Memoiza la resolución nombre_base → nombre publicado por el gateway, para NO volver a
        # pedir `tools/list` en cada invocación (la resolución es estable mientras viva el cliente).
        self._nombre_cache: dict[str, str] = {}

    def listar_tools(self) -> list[DefinicionTool]:
        """Definiciones de las tools publicadas por el gateway (memoizado). Propaga si falla."""
        if self._defs_cache is None:
            self._defs_cache = asyncio.run(self._listar())
        return self._defs_cache

    def invocar(self, nombre_base: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta la tool cuyo nombre publicado termina en `nombre_base`. Fallo ⇒ error_origen."""
        try:
            # [013] Resuelve el nombre publicado una sola vez (memoizado) usando las definiciones ya
            # obtenidas; así la invocación NO vuelve a pedir `tools/list` al gateway.
            nombre_tool = self._nombre_publicado(nombre_base)
            return asyncio.run(self._llamar(nombre_tool, argumentos))
        except Exception:  # noqa: BLE001 — cualquier fallo de transporte/origen (gateway caído, no
            # listo, credencial rechazada o isError) se mapea a fallo de origen (FR-008); no se
            # propaga ni se filtra el detalle técnico.
            return {"resultado": "error_origen"}

    def _nombre_publicado(self, nombre_base: str) -> str:
        """Nombre real publicado por el gateway para `nombre_base` (memoizado, sin red extra)."""
        if nombre_base not in self._nombre_cache:
            nombres = [d.name for d in self.listar_tools()]  # memoizado por `_defs_cache`
            self._nombre_cache[nombre_base] = _emparejar_nombre(nombres, nombre_base)
        return self._nombre_cache[nombre_base]

    async def _listar(self) -> list[DefinicionTool]:
        http_client = self._http_client()
        try:
            async with (
                streamable_http_client(self._url, http_client=http_client) as (read, write),
                ClientSession(read, write) as session,
            ):
                await _abrir_sesion(session)
                listado = await session.list_tools()
                return [
                    DefinicionTool(
                        name=t.name,
                        description=t.description or "",
                        # El modelo `Tool` del SDK `mcp` expone `input_schema` (snake_case).
                        input_schema=t.input_schema,
                    )
                    for t in listado.tools
                ]
        finally:
            if http_client is not None:
                with contextlib.suppress(Exception):
                    await http_client.aclose()

    async def _llamar(self, nombre_tool: str, argumentos: dict) -> dict:
        http_client = self._http_client()
        try:
            async with (
                streamable_http_client(self._url, http_client=http_client) as (read, write),
                ClientSession(read, write) as session,
            ):
                await _abrir_sesion(session)
                # [013] El nombre ya viene resuelto (memoizado en `invocar`): no se pide `tools/list`.
                resultado = await session.call_tool(nombre_tool, argumentos)
                # [011] D-ERR: fallo de origen señalado como isError → se trata como error_origen.
                if getattr(resultado, "isError", False):
                    raise _OrigenMcpError()
                return _extraer_dict(resultado)
        finally:
            if http_client is not None:
                with contextlib.suppress(Exception):
                    await http_client.aclose()

    def _http_client(self) -> httpx.AsyncClient | None:
        headers: dict[str, str] = {}
        if self._app_token:
            headers["Authorization"] = f"Bearer {self._app_token}"
        if self._conversacion_id:
            headers["x-conversation-id"] = self._conversacion_id
        return httpx.AsyncClient(headers=headers) if headers else None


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
    return {"resultado": "error_origen"}
