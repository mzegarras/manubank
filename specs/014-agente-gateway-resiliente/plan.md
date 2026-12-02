# Implementation Plan: Agente ↔ Gateway — cliente singleton, opacidad de JWT y resiliencia

**Branch**: `014-agente-gateway-resiliente` | **Date**: 2026-12-02 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/014-agente-gateway-resiliente/spec.md`

## Summary

Hoy el cliente del Gateway (`src/agent/clients/mcp_http.py`, `McpGatewayHttp`) **abre y cierra una
sesión MCP nueva en cada `invocar()` y en `listar_tools()`** (nuevo `httpx.AsyncClient` +
`streamable_http_client` + `ClientSession` + `negotiate_auto` por llamada, vía `asyncio.run`), y
**no tiene reintentos**: cualquier fallo se mapea a `error_origen` de inmediato. Esta feature
**reemplaza `McpGatewayHttp` por un bridge nativo estilo `MultiServerMCPClient`** (decisión del
usuario), construido **sobre `mcp` 2.x** (NO con `langchain-mcp-adapters`, que fija `mcp<2.0.0` y
degradaría toda la plataforma — ver `research.md` D1). El nuevo `GatewayMcpBridge` vive **detrás del
mismo Protocolo `ClienteMcp`** (`listar_tools()` + `invocar()`), de modo que `fabrica.py` y los
wrappers **no cambian** y la maquinaria de constitución (excluir identidad, transform
`{estado,mensaje,datos}`, normalización) queda intacta. Aporta:

1. **Sesión persistente reutilizable (singleton por proceso)** — una sola apertura/handshake
   (`negotiate_auto`) al arranque; el descubrimiento de las tools de los 3 MCP (ya multiplexados
   tras una única URL de Gateway, `tools/list`) y todas las invocaciones sucesivas reutilizan esa
   sesión. **Reconexión transparente** si la sesión cae (p. ej. reinicio del Gateway).
2. **Capa de reintentos transversal** — ante errores transitorios (`502`/`503`/`504`,
   `httpx.ConnectError`/`ConnectTimeout`/`ReadTimeout`, error de sesión cerrada) reintenta hasta 3
   veces con backoff + reconexión; los errores **no** transitorios (4xx, `isError` de negocio) no
   se reintentan; agotados los reintentos ⇒ `error_origen` sin detalle técnico.
3. **Puente sync↔async por bucle dedicado** — el SDK `mcp` es async y el agente invoca tools de
   forma **síncrona**; el bridge mantiene la `ClientSession` viva en un **event loop en un hilo
   propio** y `invocar()`/`listar_tools()` despachan corutinas con `run_coroutine_threadsafe`. Así
   el Protocolo `ClienteMcp` **sigue siendo sync** y no hay ripple en `fabrica`, `main` ni los dobles
   de tests.

**JWT opaco al LLM, por-petición vía `ContextVar`** — el JWT viaja como argumento `jwt_usuario` del
`tools/call`, **excluido del schema visible** (`excluir_identidad`, Principio IV). **No** va en
`Authorization` (reservado al app-token del borde — `apiKey: strict`; además el gateway **no**
reenvía cabeceras al MCP, SEC-002). Para que el **singleton** de tools sirva a cualquier usuario sin
re-construirse, el JWT se resuelve **por-petición** desde un `ContextVar`
(`src/agent/contexto_identidad.py`) que `main` fija en cada turno y que `fabrica._run` lee al
inyectar `jwt_usuario`. Esto habilita FR-011 **por diseño**: como la identidad va en los
**argumentos de cada llamada** (no en la conexión), la sesión compartida **no porta identidad** y no
puede filtrar el JWT de una petición a otra. (Se descarta `DynamicJWTAuth`/JWT-en-header del sketch
inicial por el choque con el borde del gateway.) `Authorization` sigue llevando el app-token estático.

**Alcance de runtime** (Aclaración de la spec): se entrega la **capa reutilizable** y se demuestra
en el **REPL/CLI actual** (abrir sesión una vez al arranque, reusarla en los turnos, cerrarla al
terminar). **No** se construye un servicio HTTP multiusuario; la capa queda lista para montarse en
uno (de ahí la atención a FR-011 y a la concurrencia como consideración futura).

En `gateway/agentgateway/config.yaml` el **único** cambio es activar **`statefulMode: stateless`**
en el bloque `mcp` (ver *Ampliación* abajo); `docker-compose.yml` no cambia (no es un target nuevo
ni cambia la topología). **Sin dependencias nuevas** (la capa de reintentos se implementa a mano en
`src/shared`, sin `tenacity`). **Sin nuevas brechas de seguridad**; preserva SEC-002/004/005/008.

**Ampliación `[014]` (3 refinamientos, misma rama)**: (1) **Gateway stateless** — `statefulMode:
stateless` elimina `Mcp-Session-Id`, así un reinicio del gateway no produce 404 y se escala sin
estado (refuerza RF-05; el cliente sigue haciendo `initialize`, que responde 200 sin session id). (2)
**Pool HTTP a nivel de proceso** — `GatewayMcpBridge` mantiene un `httpx.AsyncClient` con
`httpx.Limits(max_connections=200, max_keepalive_connections=50)` que **sobrevive** a las
reconexiones (sockets calientes; refuerza RF-01). (3) **Singleton de aplicación** —
`src/agent/aplicacion.py:obtener_app` memoiza agente+puente por proceso (tools descubiertas una vez;
formaliza RF-01), lista para el *lifespan* de un servidor.

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos con prefijo `src.`).

**Primary Dependencies**: LangChain 1.x (`create_agent`, `StructuredTool`); `langchain-anthropic` +
Claude; MCP `mcp` 2.x (`streamable_http_client` → **2-tupla** `(read, write)` con `http_client=`;
`ClientSession`; `mcp.client._probe.negotiate_auto`; `Tool.input_schema` snake_case); `httpx` (tipos
de excepción de transporte: `ConnectError`, `ConnectTimeout`, `ReadTimeout`, `HTTPStatusError`);
`pyjwt`; `contextvars` (stdlib). **Sin dependencias nuevas** — se construye un bridge **nativo** sobre
`mcp` 2.x; **NO** se añade `langchain-mcp-adapters` (fija `mcp<2.0.0`, degradaría los 3 MCP servers y
`negotiate_auto` — verificado) ni `tenacity`. Reutiliza `src/shared` (config, esquema_tool, resultado).

**Storage**: N/A (sin persistencia nueva). El único estado nuevo es **en memoria y de proceso**: la
sesión MCP persistente y su bucle de eventos propio.

**Testing**: pytest (contract + integration) con dobles existentes (`_TransporteCM`/`_SesionFake`
de `tests/contract/test_agent_gateway.py`, `McpClientFake`/`McpReclamosClientFake` de
`tests/conftest.py`) + evals estructurales. Se añaden dobles de sesión que simulan fallos
transitorios, caída/reconexión y multiplexado de 3 targets. No requiere Claude ni red.

**Target Platform**: Proceso del agente (CLI un-disparo / REPL) en Linux vía Docker Compose, en la
red `manubank-borde`, apuntando solo a la URL del Gateway. Sin puerto de host nuevo.

**Project Type**: Servicio backend agéntico (agente LangChain tras el MCP Gateway). Cambio
**acotado al cliente del agente** (`src/agent/clients/`) + un helper transversal en `src/shared/` +
pequeño ajuste del ciclo de vida en `src/agent/main.py`. **No** toca MCP servers, gateway ni compose.

**Performance Goals**: eliminar el handshake repetido por tool-call ⇒ **1 handshake por proceso**
(no uno por invocación). p95 de una invocación reutilizando la sesión (gateway→MCP, sin el LLM) por
debajo del baseline actual; reintentos con backoff acotado (p. ej. base 0.2 s, factor 2, jitter) de
modo que 3 reintentos no excedan unos pocos segundos.

**Constraints** (constitución v1.1.0, **sin suspensiones**): system prompt intacto (I); descripción
y schema de tools intactos (II); forma `{estado,mensaje,datos}` intacta, `error_origen` sin detalle
técnico al agotar reintentos (III); JWT fuera del schema y por-petición, nunca en estado/prompt/
historial (IV); controles en código (V); normalización intacta (VII); **idempotencia de escritura
preservada** vía el token de confirmación de `013` (VIII); frontera del Gateway intacta,
`Authorization` = token de app (X); reintentos y reconexión **no** registran PII (XI).

**Scale/Scope**: 1 refactor de cliente (`mcp_http.py`) + 1 helper transversal nuevo
(`src/shared/reintentos.py`) + 1 gestor de sesión persistente (dentro de `clients/`) + ajuste de
ciclo de vida en `main.py` + 1–2 campos de config + pruebas (contract/integration) y regresión de
evals. Volumen de piloto; cambio localizado en el borde del agente.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Evaluado contra `.specify/memory/constitution.md` **v1.1.0** (11 principios).

| Principio | Estado | Cómo se cumple / nota |
|-----------|--------|------------------------|
| I. System prompt mínimo | **PASS** | Singleton y reintentos son infraestructura del cliente; el system prompt **no** se toca (no nombra tools ni estados). |
| II. Tools autodescriptivas | **PASS** | Descripciones y schemas (de `tools/list`) intactos; no se añaden ni cambian tools. |
| III. Resultados `{estado,mensaje,datos}` | **PASS** | Forma intacta. Agotados los reintentos ⇒ `error_origen` **genérico** (sin traza/código interno). Sin estados nuevos. |
| IV. Identidad desde la sesión | **PASS (reforzado)** | JWT sigue como `jwt_usuario`, excluido del schema (`excluir_identidad`), ahora resuelto **por-petición** desde un `ContextVar` (identidad desde el contexto, no parametrizable por el LLM). La sesión compartida **no** porta identidad ⇒ sin cruce entre peticiones (FR-011). Eval `test_principio_iv_identidad` permanece verde. |
| V. Controles fuera del modelo | **PASS** | Reintentos/reconexión en código del cliente, nunca en el prompt. |
| VI. Datos no confiables | **PASS** | No cambia el tratamiento de glosas/descripciones. |
| VII. Normalización determinista | **PASS** | La normalización vive en la tool/MCP; no se toca. |
| VIII. Operaciones con efecto | **PASS** | Un reintento de `presentar_reclamo` reusa el **mismo token** ⇒ mismo folio (idempotencia por token→folio, `013`), **no** duplica. Un reintento de `preparar_reclamo` podría emitir un token extra **no usado** (inocuo); el efecto real está gateado por `presentar`. Se añade prueba de idempotencia bajo reintento. |
| IX. Evals obligatorias | **PASS** | No cambian prompt/descripciones/forma de resultado ⇒ el gate automático no se dispara por cambio de texto, pero se **mantienen verdes** las evals estructurales y se **añaden** pruebas de la nueva conducta (reuso, reintentos, reconexión, idempotencia, opacidad bajo sesión compartida). |
| X. Frontera de confianza del Gateway | **PASS** | El agente sigue hablando **solo** con el Gateway; `Authorization` = token de app; JWT como argumento. Sin target nuevo, sin cambio de red. SEC-002 sin cambios. |
| XI. Auditoría sin PII | **PASS** | La auditoría vive en los handlers del MCP (aguas abajo). El cliente del agente **no** registra el JWT ni los argumentos en los reintentos; solo contadores/tipo de error no sensible. Nota: un reintento tras respuesta perdida puede producir **doble auditoría** del mismo intento (at-least-once), sin PII — aceptable. |

**Resultado del gate (pre-investigación): PASS**, sin suspensiones ni violaciones. No se requiere
sección *Complexity Tracking*.

**Re-check post-diseño (Fase 1)**: el diseño de abajo **no introduce violaciones nuevas** ni
suspende ningún principio. El riesgo residual (doble auditoría at-least-once bajo reintento) es sin
PII y se documenta; no abre brecha. **PASS**.

## Project Structure

### Documentation (this feature)

```text
specs/014-agente-gateway-resiliente/
├── plan.md              # Este archivo
├── research.md          # Fase 0: decisiones (cliente, sesión persistente, reintentos, JWT)
├── data-model.md        # Fase 1: entidades (sesión, política de reintentos, estados)
├── quickstart.md        # Fase 1: validación end-to-end (reuso, reconexión, reintentos)
├── contracts/
│   └── cliente-gateway.md   # Invariantes verificables INV-A10..A16
└── tasks.md             # Fase 2 (/speckit-tasks — NO lo crea /speckit-plan)
```

### Source Code (repository root)

```text
src/
├── agent/
│   ├── clients/
│   │   ├── gateway_bridge.py    # NUEVO: GatewayMcpBridge (ClienteMcp) — sesión persistente estilo
│   │   │                        #        MultiServerMCPClient sobre mcp 2.x + bucle dedicado + reconexión
│   │   ├── mcp_http.py          # SE RETIRA (reemplazado por gateway_bridge.py)
│   │   └── definicion.py        # sin cambios (Protocolo ClienteMcp)
│   ├── tools/
│   │   ├── fabrica.py           # AJUSTE mínimo: _run resuelve jwt_usuario del ContextVar (fallback al de construcción)
│   │   └── *.py                 # wrappers sin cambios
│   ├── contexto_identidad.py    # NUEVO: ContextVar `jwt_actual` (identidad por-petición, transversal)
│   ├── aplicacion.py            # NUEVO [014#3]: obtener_app(constructor) — singleton de app por proceso
│   ├── app.py                   # sin cambios (construir_agente ya construye una vez)
│   └── main.py                  # AJUSTE: abrir bridge al arranque (vía obtener_app), ContextVar por turno, cerrar al salir
├── shared/
│   ├── config.py                # AJUSTE aditivo: reintentos + [014#2] límites del pool HTTP
│   └── reintentos.py            # NUEVO: helper transversal de reintentos + clasificador transitorio (tipado)
└── (gateway/agentgateway/config.yaml  # AJUSTE [014#1]: mcp.statefulMode: stateless)

tests/
├── contract/
│   ├── test_agent_gateway.py            # AMPLÍA/ADAPTA: dobles de transporte sobre GatewayMcpBridge; reuso de una sola sesión
│   ├── test_cliente_reintentos.py       # NUEVO: transitorio→éxito, persistente→error_origen, no-transitorio→sin reintento
│   ├── test_cliente_reconexion.py       # NUEVO: sesión caída → reapertura transparente
│   ├── test_cliente_pool_http.py        # NUEVO [014#2]: el pool HTTP sobrevive a la reconexión
│   └── test_gateway_config.py           # AMPLÍA [014#1]: assert mcp.statefulMode == stateless
├── unit/
│   └── test_app_singleton.py            # NUEVO [014#3]: obtener_app construye una sola vez
├── integration/
│   ├── test_sesion_singleton.py         # NUEVO: 2 consultas = 1 handshake (RF-01/SC-001)
│   ├── test_multi_mcp_una_init.py       # NUEVO: 3 targets descubiertos en una init (RF-04/SC-004)
│   ├── test_idempotencia_reintento.py   # NUEVO: reintento de presentar_reclamo → mismo folio (VIII/SC-005)
│   └── test_jwt_no_cruza_sesion.py      # NUEVO: dos JWT (ContextVar) sobre la misma sesión no se filtran (FR-011/SC-002)
└── evals/estructurales/
    └── test_principio_iv_identidad.py   # REGRESIÓN: sigue verde (JWT opaco)
```

**Structure Decision**: proyecto único (`src/`). El cambio se concentra en `src/agent/clients/`
(nuevo `GatewayMcpBridge` que **reemplaza** `McpGatewayHttp` detrás del Protocolo `ClienteMcp`, con
sesión persistente + bucle dedicado + reconexión), más: un `ContextVar` transversal
(`src/agent/contexto_identidad.py`) para la identidad por-petición, un helper de reintentos
(`src/shared/reintentos.py`), ajustes mínimos en `fabrica.py` (leer el ContextVar) y `main.py`
(ciclo de vida + fijar el ContextVar por turno). La *Ampliación* añade `src/agent/aplicacion.py`
(singleton de app), el pool HTTP en el bridge (config de límites) y **una línea** en
`gateway/agentgateway/config.yaml` (`statefulMode: stateless`). No se crean módulos MCP, no cambia
`docker-compose.yml` ni se añaden dependencias.

## Phases

### Fase 0 — Research (`research.md`)
Consolidar las decisiones: (D1) bridge nativo estilo `MultiServerMCPClient` sobre `mcp` 2.x
reemplazando `McpGatewayHttp` (y por qué NO `langchain-mcp-adapters`); (D2) JWT por-petición en
argumentos vía `ContextVar` (no header); (D3) mecánica de la sesión persistente con código sync del
agente (bucle de eventos propio en un hilo); (D4) política y clasificación de reintentos sin
dependencia nueva; (D5) reconexión e idempotencia bajo reintento. Todas resueltas (ver `research.md`).

### Fase 1 — Design & Contracts
- `data-model.md`: entidades `SesiónMcpPersistente` (estados CERRADA→ABIERTA→REABRIENDO→ERRADA),
  `PolíticaDeReintentos` (máx. intentos, backoff, jitter), `ClasificadorTransitorio`,
  `ContextoDePetición` (JWT + conversacionId por-petición), y los campos de config nuevos.
- `contracts/cliente-gateway.md`: invariantes verificables INV-A10..A16 (una init, reuso, reintentos
  ≤3, no-transitorio sin reintento, error_origen al agotar, reconexión, opacidad/no-cruce de JWT,
  cierre ordenado) con su mapeo a pruebas.
- `quickstart.md`: guía de validación (REPL con una sola init; simular reinicio del Gateway y ver
  recuperación; correr las pruebas nuevas).

### Fase final — Mantenimiento
Actualizar `CLAUDE.md` con las decisiones de diseño y convenciones nuevas de esta feature, una línea
por decisión, con referencia a la spec (p. ej. "[014] ..."). No incluyas entradas por incluir;
asegúrate de que es información transversal y relevante para el proyecto que puedan aprovechar
futuras features (p. ej.: `GatewayMcpBridge` — cliente del gateway estilo `MultiServerMCPClient`
nativo sobre `mcp` 2.x con sesión persistente de proceso, bucle dedicado y reconexión, detrás del
Protocolo `ClienteMcp`; por qué NO `langchain-mcp-adapters` — fija `mcp<2.0.0`; helper transversal de
reintentos `shared/reintentos.py` con su clasificador de transitorios tipado; identidad por-petición
vía `ContextVar` en `agent/contexto_identidad.py` inyectada como argumento por `fabrica` — la sesión
compartida es identidad-agnóstica, habilita reuso seguro entre peticiones, FR-011).
```
