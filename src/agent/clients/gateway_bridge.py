"""Bridge del Gateway estilo `MultiServerMCPClient`, nativo sobre `mcp` 2.x [014].

**Reemplaza** `McpGatewayHttp`. Mantiene **una** sesión MCP viva por proceso (singleton, RF-01) sobre
la **única** URL del Gateway —que multiplexa los 3 MCP (cuentas/tarjetas/reclamos)—, evitando repetir
el handshake (`negotiate_auto`) en cada `tools/call`. El descubrimiento (`tools/list`) ocurre en una
sola init y mapea las tools de los 3 targets (RF-04).

El SDK `mcp` es **async** y el agente invoca tools de forma **síncrona** (`create_agent` + `invoke`).
Por eso el bridge corre un *event loop* en un **hilo dedicado** que mantiene viva la `ClientSession`;
los métodos sync (`listar_tools`/`invocar`) despachan corutinas a ese bucle con
`asyncio.run_coroutine_threadsafe(...).result()`. Así el Protocolo `ClienteMcp` **sigue siendo sync**
y no hay ripple en `fabrica`, `main` ni en los dobles de pruebas.

Se expone detrás del Protocolo `ClienteMcp` (`src/agent/clients/definicion.py`), de modo que `fabrica`
sigue excluyendo la identidad (Principio IV) y transformando el resultado a `{estado,mensaje,datos}`
(III/VII). NO se autogeneran tools (eso expondría `jwt_usuario` al LLM).

Identidad: el JWT **no** viaja aquí; va como argumento `jwt_usuario` del `tools/call` (lo arma
`fabrica` desde el `ContextVar`). `Authorization` lleva el **app-token estático** (frontera, X).

Resiliencia [014]: `invocar()` reintenta ante errores **transitorios** (`shared/reintentos`) y
**reabre** la sesión si cae (reconexión, p. ej. reinicio del Gateway). Agotados los reintentos ⇒
`{"resultado": "error_origen"}` (sin propagar excepción ni filtrar detalle técnico). `listar_tools()`
en cambio **propaga** el fallo de apertura: lo usa la construcción del agente, que debe **fallar
rápido** si el Gateway no responde (INV-A16 / [012] INV-A7).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
from collections.abc import Awaitable
from contextlib import AsyncExitStack
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client._probe import negotiate_auto
from mcp.client.streamable_http import streamable_http_client

from src.agent.clients.definicion import DefinicionTool
from src.shared.reintentos import ejecutar_con_reintentos, es_transitorio


class _OrigenMcpError(Exception):
    """[011] El MCP señaló un fallo de origen a nivel de protocolo (isError) — D-ERR / INV-A9."""


class ConexionGatewayError(RuntimeError):
    """No se pudo abrir la sesión MCP con el Gateway (handshake fallido).

    Lo lanza `listar_tools()` (fail-fast al construir el agente, INV-A16) envolviendo la causa real,
    porque el *teardown* de los task groups de anyio del transporte suele enmascarar el fallo como un
    `CancelledError` opaco. Causas típicas: el Gateway no responde, o rechaza en el borde (p. ej. la
    política `jwtAuth` de [018] exige el JWT de usuario en `x-user-authorization` también para el
    handshake)."""


def _emparejar_nombre(nombres: list[str], base: str) -> str:
    """Elige el nombre publicado por el gateway que corresponde a `base`, tolerando el prefijo del
    target (gateway multi-target). Misma lógica que la del cliente anterior, sobre una lista ya
    obtenida (sin volver a pedir `tools/list`)."""
    if base in nombres:  # 1) exacto (target único, sin prefijo)
        return base
    for nombre in nombres:  # 2) prefijado por target: '<target><sep><base>'
        if nombre.endswith(base):
            return nombre
    for nombre in nombres:  # 3) último recurso: subcadena
        if base in nombre:
            return nombre
    return base  # 4) no se encontró: el gateway responderá el error correspondiente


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


class GatewayMcpBridge:
    """Cliente del Gateway con sesión persistente, reintentos y reconexión (implementa `ClienteMcp`)."""

    def __init__(
        self,
        base_url: str,
        *,
        app_token: str | None = None,
        conversacion_id: str | None = None,
        jwt_usuario: str | None = None,
        max_reintentos: int = 3,
        backoff_base_seg: float = 0.2,
        max_connections: int = 200,
        max_keepalive: int = 50,
    ) -> None:
        # p. ej. http://agentgateway:3000/mcp (la URL del gateway; multiplexa los 3 MCP).
        self._url = base_url
        # Credencial de aplicación agente→gateway (de la config, no del LLM). Cabecera estática.
        self._app_token = app_token
        # [011] conversacionId para correlación de trazas (cabecera no sensible; nunca el sub).
        self._conversacion_id = conversacion_id
        # [018] JWT de USUARIO (subject token del canje OBO). La política `jwtAuth` de borde del
        # gateway lo exige en la cabecera `x-user-authorization` para TODA petición de la ruta MCP,
        # incluido el handshake (`initialize`/`tools/list`): sin él el gateway rechaza en el borde y
        # el bridge ni siquiera puede descubrir las tools (de ahí el crash al construir el agente).
        # Como el handshake ocurre al construir —antes de cualquier identidad por-petición— y el
        # modo CLI/REPL sirve a UN usuario por proceso, aquí va el JWT de construcción como cabecera
        # ESTÁTICA del pool. Un servidor multi-usuario requeriría cabecera por-petición (ver nota
        # [018] en CLAUDE.md: tensión con la sesión identidad-agnóstica de [014]).
        self._jwt_usuario = jwt_usuario
        # [014] Política de reintentos (de la config).
        self._max_reintentos = max_reintentos
        self._backoff_base_seg = backoff_base_seg
        # [014] Límites del pool HTTP a nivel de proceso: mantiene sockets TCP/TLS calientes y
        # reutilizados entre peticiones y a través de reconexiones (ahorro de latencia a escala).
        self._limites = httpx.Limits(
            max_connections=max_connections, max_keepalive_connections=max_keepalive
        )
        # Memoización de `tools/list` y de la resolución de nombres (se consultan una vez).
        self._defs_cache: list[DefinicionTool] | None = None
        self._nombre_cache: dict[str, str] = {}
        # Infra del bucle dedicado que sostiene la sesión persistente.
        self._loop: asyncio.AbstractEventLoop | None = None
        self._hilo: threading.Thread | None = None
        self._stack: AsyncExitStack | None = None
        self._http: httpx.AsyncClient | None = None
        self._session: ClientSession | None = None
        # Serializa apertura/reapertura (una sola init concurrente).
        self._lock = threading.Lock()

    # ---- Protocolo ClienteMcp (sync) ----

    def listar_tools(self) -> list[DefinicionTool]:
        """Definiciones de las tools publicadas por el gateway (memoizado). **Propaga** si falla
        (fail-fast al construir el agente — INV-A16), pero traduciendo el fallo de handshake a un
        `ConexionGatewayError` legible (el `CancelledError` crudo del *teardown* de anyio no dice
        nada accionable al operador)."""
        if self._defs_cache is None:
            try:
                self._defs_cache = self._ejecutar(self._listar())
            except Exception as exc:  # incluye el CancelledError opaco del teardown de anyio
                raise ConexionGatewayError(
                    f"no se pudo abrir la sesión MCP con el Gateway en {self._url!r}: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
        return self._defs_cache

    def invocar(self, nombre_base: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta la tool cuyo nombre publicado termina en `nombre_base`, reutilizando la sesión y
        con reintentos+reconexión. Cualquier fallo (tras agotar reintentos) ⇒ `error_origen`."""
        try:
            nombre_tool = self._nombre_publicado(nombre_base)
            return self._ejecutar(self._invocar_resiliente(nombre_tool, argumentos))
        # Cualquier fallo de transporte/origen (tras agotar reintentos) ⇒ error_origen (FR-008/INV-A12).
        except Exception:  # noqa: BLE001
            return {"resultado": "error_origen"}

    def cerrar(self) -> None:
        """Cierra la sesión y el pool HTTP, y detiene el bucle dedicado (cierre ordenado del proceso)."""
        if self._loop is not None:
            with contextlib.suppress(Exception):
                self._ejecutar(self._cerrar_todo())
            self._loop.call_soon_threadsafe(self._loop.stop)
            if self._hilo is not None:
                self._hilo.join(timeout=5)
            with contextlib.suppress(Exception):
                self._loop.close()
            self._loop = None
            self._hilo = None

    # ---- Resolución de nombre ----

    def _nombre_publicado(self, nombre_base: str) -> str:
        """Nombre real publicado por el gateway para `nombre_base` (memoizado, sin red extra)."""
        if nombre_base not in self._nombre_cache:
            nombres = [d.name for d in self.listar_tools()]  # memoizado por `_defs_cache`
            self._nombre_cache[nombre_base] = _emparejar_nombre(nombres, nombre_base)
        return self._nombre_cache[nombre_base]

    # ---- Bucle dedicado (sync → async) ----

    def _asegurar_bucle(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                self._hilo = threading.Thread(
                    target=self._loop.run_forever, name="mcp-bridge-loop", daemon=True
                )
                self._hilo.start()
            return self._loop

    def _ejecutar(self, coro: Awaitable):
        loop = self._asegurar_bucle()
        return asyncio.run_coroutine_threadsafe(coro, loop).result()

    # ---- Ciclo de vida de la sesión (corre en el bucle dedicado) ----

    def _asegurar_http(self) -> httpx.AsyncClient:
        """Pool HTTP a nivel de proceso: se crea UNA vez (con límites) y **sobrevive** a las
        reconexiones de la sesión MCP para mantener los sockets TCP/TLS calientes. Solo se cierra en
        `cerrar()`. El SDK `mcp` NO cierra el `http_client` que se le pasa (lo gestionamos aquí)."""
        if self._http is None:
            self._http = httpx.AsyncClient(headers=self._cabeceras(), limits=self._limites)
        return self._http

    async def _abrir(self) -> None:
        http_client = self._asegurar_http()  # reutiliza el pool existente (no lo recrea)
        stack = AsyncExitStack()
        # [014] stateless: no hay `Mcp-Session-Id` que terminar ⇒ sin DELETE de cierre de sesión.
        streams = await stack.enter_async_context(
            streamable_http_client(self._url, http_client=http_client, terminate_on_close=False)
        )
        read, write = streams[0], streams[1]
        session = await stack.enter_async_context(ClientSession(read, write))
        # Negocia la última versión del protocolo MCP (degrada a `initialize` si el gateway es legacy).
        await negotiate_auto(session)
        self._stack = stack
        self._session = session

    async def _cerrar_sesion(self) -> None:
        """Cierra SOLO la sesión MCP (streams + ClientSession); **conserva** el pool HTTP caliente."""
        if self._stack is not None:
            with contextlib.suppress(Exception):
                await self._stack.aclose()
        self._stack = None
        self._session = None

    async def _cerrar_todo(self) -> None:
        """Cierra la sesión y también el pool HTTP (cierre del proceso)."""
        await self._cerrar_sesion()
        if self._http is not None:
            with contextlib.suppress(Exception):
                await self._http.aclose()
        self._http = None

    async def _reabrir(self) -> None:
        """Reconexión: cierra la sesión caída y abre una nueva, **reutilizando** el pool HTTP (sin
        tocar el bucle ni rehacer el handshake TCP/TLS del pool)."""
        await self._cerrar_sesion()
        await self._abrir()

    async def _asegurar_sesion(self) -> None:
        if self._session is None:
            await self._abrir()

    async def _listar(self) -> list[DefinicionTool]:
        await self._asegurar_sesion()
        listado = await self._session.list_tools()  # type: ignore[union-attr]
        return [
            DefinicionTool(
                name=t.name,
                description=t.description or "",
                # El modelo `Tool` del SDK `mcp` 2.x expone `input_schema` (snake_case).
                input_schema=t.input_schema,
            )
            for t in listado.tools
        ]

    async def _invocar_resiliente(self, nombre_tool: str, argumentos: dict) -> dict:
        async def intento() -> dict:
            await self._asegurar_sesion()
            try:
                resultado = await self._session.call_tool(nombre_tool, argumentos)  # type: ignore[union-attr]
            except Exception as exc:
                # Ante caída de sesión/transporte transitoria, reabrir para el próximo intento.
                if es_transitorio(exc):
                    with contextlib.suppress(Exception):
                        await self._reabrir()
                raise
            # [011] D-ERR: fallo de origen señalado como isError → error_origen (no es transitorio).
            if getattr(resultado, "isError", False):
                raise _OrigenMcpError()
            return _extraer_dict(resultado)

        return await ejecutar_con_reintentos(
            intento,
            es_transitorio=es_transitorio,
            max_reintentos=self._max_reintentos,
            backoff_base_seg=self._backoff_base_seg,
        )

    # ---- HTTP ----

    def _cabeceras(self) -> dict[str, str]:
        """Cabeceras del pool: app-token (frontera, X) + x-conversation-id (no sensible) +
        [018] x-user-authorization (JWT de usuario, subject token del canje OBO).

        `Authorization` lleva SIEMPRE el app-token del borde (frontera, X); nunca el JWT de usuario.
        El JWT de usuario viaja aparte en `x-user-authorization` (raw, sin prefijo `Bearer`): es lo
        que la política `jwtAuth` del gateway valida y lo que su `oauthTokenExchange` toma como
        `subjectToken` (RFC 8693, token sin prefijo). Sigue excluido del schema que ve el LLM
        (Principio IV): el modelo nunca lo ve; solo viaja en esta cabecera de transporte y como
        argumento `jwt_usuario` del `tools/call`."""
        headers: dict[str, str] = {}
        if self._app_token:
            headers["Authorization"] = f"Bearer {self._app_token}"
        if self._conversacion_id:
            headers["x-conversation-id"] = self._conversacion_id
        if self._jwt_usuario:
            headers["x-user-authorization"] = self._jwt_usuario
        return headers
