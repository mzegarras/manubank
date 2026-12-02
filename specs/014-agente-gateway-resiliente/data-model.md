# Data Model — Agente ↔ Gateway: cliente singleton y resiliencia

Esta feature **no** añade persistencia ni entidades de dominio. Las "entidades" son de
infraestructura del cliente del agente (estado en memoria de proceso) y parámetros de configuración.

## GatewayMcpBridge *(estado en memoria, por proceso — implementa `ClienteMcp`)*

Cliente del gateway estilo `MultiServerMCPClient` nativo sobre `mcp` 2.x. Encapsula la conexión
reutilizable hacia el Gateway y la expone vía el Protocolo `ClienteMcp` (`listar_tools()`+`invocar()`).
Vive en `src/agent/clients/gateway_bridge.py` y **reemplaza** `McpGatewayHttp`.

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `url` | `str` | URL del Gateway (`.../mcp`), multiplexa los 3 MCP. |
| `app_token` | `str \| None` | App-token del borde (cabecera `Authorization`, **estático**). |
| `conversacion_id` | `str \| None` | `x-conversation-id` (no sensible) para correlación de trazas. |
| `_bucle` | bucle `asyncio` | Bucle de eventos propio en un hilo dedicado; se crea al abrir. |
| `_stack` | `AsyncExitStack` | Mantiene abiertos `httpx.AsyncClient` + `streamable_http_client` + `ClientSession`. |
| `_session` | `ClientSession \| None` | La sesión MCP viva (tras `negotiate_auto`); `None` si cerrada. |
| `_limites` | `httpx.Limits` | Límites del pool HTTP (`max_connections`=200, `max_keepalive_connections`=50 por defecto). `[014#2]` |
| `_defs_cache` | `list[DefinicionTool] \| None` | Memoiza `tools/list` (una vez). |
| `_nombre_cache` | `dict[str,str]` | Memoiza nombre_base → nombre publicado por el gateway. |
| `estado` | enum (ver abajo) | Estado del ciclo de vida. |

**Reglas**:
- La sesión se abre **una vez** por proceso (en el primer `listar_tools`, al construir el agente) y
  se reutiliza en todas las invocaciones. `negotiate_auto` corre **una vez** por apertura, no por
  llamada. Descubre las tools de los **3** MCP en esa única init.
- La identidad del usuario **no** se almacena aquí: viaja en los argumentos de cada `tools/call`
  (resuelta por-petición desde el `ContextVar`, ver abajo). El `Authorization` lleva solo el app-token.
- `invocar()` envuelve `call_tool` con la capa de reintentos + reconexión; `isError`/fallo ⇒ el dict
  `{"resultado": "error_origen"}` (igual que hoy; `fabrica.a_resultado` lo transforma).
- Cierre ordenado al terminar el proceso (REPL: al salir; CLI un-disparo: al terminar).

### Estados y transiciones

```text
CERRADA  --abrir()-->            ABIERTA
ABIERTA  --fallo de sesión/transporte-->  REABRIENDO
REABRIENDO --reapertura ok-->    ABIERTA
REABRIENDO --reapertura falla--> ERRADA        (la invocación devuelve error_origen)
ABIERTA  --cerrar()-->           CERRADA
CERRADA  --abrir() falla (fail-fast FR-010)-->  propaga excepción (no se construye el agente)
```

## PolíticaDeReintentos *(config + constante de proceso)*

Gobierna la capa de reintentos en `src/shared/reintentos.py`.

| Campo | Tipo | Default | Descripción |
|-------|------|---------|-------------|
| `max_reintentos` | `int` | `3` | Reintentos tras el intento inicial (4 intentos en total). `0` desactiva. |
| `backoff_base_seg` | `float` | `0.2` | Espera base antes del primer reintento. |
| `backoff_factor` | `float` | `2.0` | Multiplicador exponencial por reintento. |
| `jitter_seg` | `float` | `0.1` | Jitter máximo aditivo para evitar sincronización. |
| `dormir` | callable | `asyncio.sleep` | Inyectable (tests usan un doble determinista, sin esperas reales). |

**Validación**: `max_reintentos >= 0`; valores de backoff `>= 0`. Configurables por entorno
(`MANUBANK_MCP_MAX_REINTENTOS`, opcionalmente los de backoff) vía `shared/config.py` (ajuste
aditivo a `Config`).

## ClasificadorTransitorio *(función pura)*

`es_transitorio(exc: BaseException) -> bool` — decide si un fallo se reintenta.

| Resultado | Condiciones |
|-----------|-------------|
| `True` (reintentar) | `httpx.ConnectError`, `httpx.ConnectTimeout`, `httpx.ReadTimeout`; `httpx.HTTPStatusError` con `status_code ∈ {502, 503, 504}`. |
| `False` (no reintentar) | 4xx (p. ej. `400/401/403`); `_OrigenMcpError` (isError de negocio); cualquier otra excepción no listada. |

## ContextoDePetición — `ContextVar` de identidad *(efímero, por petición)*

`src/agent/contexto_identidad.py` define un `ContextVar` `jwt_actual: ContextVar[str | None]`. `main`
lo **fija por turno** (token del `ContextVar`) con el JWT del usuario de esa petición; `fabrica._run`
lo **lee** y lo inyecta como argumento `jwt_usuario` del `tools/call` (fallback: el `jwt_usuario`
ligado en construcción, para compatibilidad y tests). Clave de diseño: **no** forma parte del estado
de `GatewayMcpBridge` ni de la `ClientSession` ⇒ la sesión compartida es identidad-agnóstica (FR-011).
Se lee en el **hilo principal** (dentro de `_run`), antes de cruzar al hilo del bucle, por lo que no
hay problemas de propagación de `ContextVar` entre hilos.

## Config (ajuste aditivo a `shared/config.py`)

| Nuevo campo `Config` | Entorno | Default |
|----------------------|---------|---------|
| `mcp_max_reintentos: int` | `MANUBANK_MCP_MAX_REINTENTOS` | `3` |
| `mcp_backoff_base_seg: float` | `MANUBANK_MCP_BACKOFF_BASE_SEG` | `0.2` |
| `mcp_max_connections: int` `[014#2]` | `MANUBANK_MCP_MAX_CONNECTIONS` | `200` |
| `mcp_max_keepalive: int` `[014#2]` | `MANUBANK_MCP_MAX_KEEPALIVE` | `50` |

El resto de parámetros de backoff pueden quedar como constantes del módulo si no se requiere
configurarlos por entorno (decisión menor para `/implement`).
