# Research — Agente ↔ Gateway: cliente singleton, opacidad de JWT y resiliencia

Threat model y decisiones de diseño de la feature `014`. Las brechas se referencian por ID a
`WARNING.MD` (no se duplican fichas aquí).

## Hallazgos del estado actual (evidencia)

- `src/agent/clients/mcp_http.py`: `_listar()` (L111-132) y `_llamar()` (L134-151) crean un
  `httpx.AsyncClient` + `streamable_http_client` + `ClientSession` + `negotiate_auto` **nuevos por
  llamada**, dentro de `asyncio.run()` (L89, L98). Solo se memoizan las **definiciones**
  (`_defs_cache`, L81) y la **resolución de nombres** (`_nombre_cache`, L84); **no** la conexión.
- Sin reintentos en todo `src/`: cualquier excepción en `invocar()` ⇒ `{"resultado":
  "error_origen"}` (L99-102). `httpx.AsyncClient` se crea sin `retries=`.
- JWT de usuario: viaja como **argumento `jwt_usuario`** del `tools/call` (servers
  `mcp_*/server.py`), validado en los handlers con `shared/seguridad/contexto.validar_jwt`. El
  `Authorization: Bearer` lo ocupa el **token de aplicación** (`_http_client`, L154-156). El schema
  visible al LLM excluye `jwt_usuario` (`shared/esquema_tool.excluir_identidad`), inyectado en
  `agent/tools/fabrica._run`. Eval `tests/evals/estructurales/test_principio_iv_identidad.py`.
- Gateway (`gateway/agentgateway/config.yaml`): `mcp.policies.apiKey: strict` exige el token de app
  en el borde; **no** valida JWT. 3 targets (cuentas, tarjetas, reclamos) tras **una** URL. Tramo
  gateway→MCP sin token de app (SEC-002, aislamiento de red).

## Decisiones

### D1 — Bridge nativo estilo `MultiServerMCPClient` sobre `mcp` 2.x (reemplaza `McpGatewayHttp`; NO `langchain-mcp-adapters`)
**Decisión**: sustituir `McpGatewayHttp` por `GatewayMcpBridge`, un cliente **propio** del gateway
construido **sobre el SDK `mcp` 2.x** que replica el patrón de `MultiServerMCPClient` (una conexión a
la única URL del gateway que multiplexa los 3 MCP; descubrimiento por `tools/list`; sesión
persistente reutilizable). Se expone detrás del Protocolo `ClienteMcp` (`listar_tools()`+`invocar()`).
**Rationale**:
- **`langchain-mcp-adapters` (la lib de `MultiServerMCPClient`) es incompatible**: todas sus
  versiones (≤0.3.2) fijan **`mcp<2.0.0`**; instalarlo degrada `mcp` 2.3.0→1.30.0 y rompe los **3**
  MCP servers (`mcp.server.mcpserver.MCPServer` deja de existir) y el handshake
  (`mcp.client._probe.negotiate_auto`) — **verificado** instalando/revirtiendo. Contradice la
  disciplina de stack de `CLAUDE.md`.
- Un bridge nativo da **lo mismo que pedía `MultiServerMCPClient`** (singleton, una init multi-MCP,
  resiliencia) **sin** dependencia nueva y **sin** perder `negotiate_auto` (última versión del
  protocolo).
- Al vivir detrás de `ClienteMcp`, **no** se tocan `fabrica.py` ni los wrappers: `excluir_identidad`
  (IV), transform `{estado,mensaje,datos}` (`a_resultado`, III) y normalización (VII) se conservan.
  Sus tools **no** se autogeneran (eso expondría `jwt_usuario`); las sigue armando `fabrica`.
**Alternativas descartadas**: (a) `langchain-mcp-adapters` puro — incompatible con `mcp` 2.x; (b)
degradar todo a `mcp` 1.x — reescribir 3 servers + perder `negotiate_auto`, alcance enorme; (c)
aislar el agente en `mcp` 1.x (procesos separados) — rompe el `pyproject` único y pierde el handshake
moderno. **Confirmada por el usuario** (bridge nativo mcp 2.x).

### D2 — JWT por-petición en argumentos vía `ContextVar` (NO cabecera `Authorization`)
**Decisión**: el JWT viaja como argumento `jwt_usuario` del `tools/call`, excluido del schema
visible, y se resuelve **por-petición** desde un `ContextVar` (`src/agent/contexto_identidad.py`,
`jwt_actual`) que `main` fija en cada turno y `fabrica._run` lee al inyectar la identidad. El
`Authorization` del bridge lleva el **app-token estático**.
**Rationale**: el borde del Gateway reserva `Authorization: Bearer` para el **app-token**
(`apiKey: strict`); poner ahí el JWT lo haría **rechazar** (X/SEC-002). Además el gateway **no
reenvía** cabeceras a los backends, así que un header de usuario no llegaría al MCP; el **argumento
sí** (es la carga del `tools/call`, y los handlers leen `jwt_usuario` de los argumentos). El
`ContextVar` permite que el **singleton** de tools (construidas una vez) sirva identidades distintas
sin re-construirse. Beneficio de seguridad: la identidad va en cada llamada, no en la conexión ⇒ la
**sesión compartida es identidad-agnóstica** y habilita FR-011 por diseño.
**Alternativas descartadas**: `DynamicJWTAuth` poniendo el JWT en `Authorization` (sketch inicial) —
lo rechaza el borde y no llega al MCP; header dedicado — inútil sin reenvío; reconfigurar la frontera
(JWT en `Authorization`, app-token a otra cabecera, validación/forward en el gateway + leer header en
los 3 servers) — cambio grande a X/SEC-002, fuera de alcance. **Confirmada por el usuario**.

### D3 — Sesión persistente con bucle de eventos propio en un hilo (ClienteMcp sigue sync)
**Decisión**: `GatewayMcpBridge` crea **un** bucle `asyncio` en un **hilo dedicado** al abrir;
mantiene un `AsyncExitStack` con `httpx.AsyncClient` (app-token + `x-conversation-id` estáticos) +
`streamable_http_client` (2-tupla `(read, write)`, `http_client=`) + `ClientSession` abiertos, con un
solo `negotiate_auto`. Los métodos **sync** (`listar_tools`/`invocar`) despachan corutinas al bucle
con `asyncio.run_coroutine_threadsafe(...).result()`.
**Rationale**: el agente invoca tools de forma **síncrona** (`agente.invoke`, `StructuredTool` con
`func=` sync). Mantener `ClienteMcp` **sync** evita ripple en `fabrica`, `main` y **todos** los dobles
de `conftest`/contract tests (que llaman `invocar()` sync). El `ContextVar` se lee en el **hilo
principal** dentro de `fabrica._run` (antes de llamar a `invocar`), así que el JWT ya va en los
argumentos cuando cruza al hilo del bucle — sin problemas de propagación de contexto entre hilos. El
primer `listar_tools` (en `construir_agente`) **abre** la sesión y sirve de **fail-fast** (FR-010).
**Alternativas descartadas**: (a) `asyncio.run` por llamada (estado actual) — no reutiliza; (b) async
de punta a punta (`ainvoke`, tools corutina, `ClienteMcp.invocar` async) — más moderno pero obliga a
volver async todos los dobles y tests (ripple grande); (c) `nest_asyncio` — frágil. **(b) descartada
por el usuario** a favor del bucle dedicado.
**Correcciones de API respecto del sketch inicial** (verificadas en `mcp` 2.3.0): `streamable_http_client`
(no `streamablehttp_client`), `http_client=` (no `httpx_client_factory=`), transporte **2-tupla** (no
3-tupla), `Tool.input_schema` (no `.inputSchema`), y `negotiate_auto(session)` (no `session.initialize()`).
**Concurrencia**: en el REPL las llamadas son **secuenciales**; una única `ClientSession` basta. Para
un servicio multiusuario futuro habría que evaluar un *pool* o serialización — fuera de alcance.

### D4 — Reintentos sin dependencia nueva (`src/shared/reintentos.py`)
**Decisión**: helper transversal `ejecutar_con_reintentos(fabrica_corutina, es_transitorio,
max_intentos, backoff)` + clasificador `es_transitorio(exc) -> bool`. Por defecto `max_intentos=3`
reintentos (4 intentos en total) con backoff exponencial + jitter acotado.
**Clasificación de transitorios**: `httpx.ConnectError`, `httpx.ReadTimeout` (y
`httpx.ConnectTimeout`), y `httpx.HTTPStatusError` con `status_code ∈ {502, 503, 504}`. **No**
transitorios (sin reintento): 4xx (p. ej. 400/401/403), `_OrigenMcpError` (isError de origen: fallo
de negocio, no de transporte) y cualquier otra excepción no listada.
**Rationale**: evitar `tenacity` (política "sin dependencias nuevas", como `013`); la lógica es
pequeña y testeable con un reloj/` sleep` inyectable para determinismo. El clasificador es
transversal y reutilizable por futuros clientes.
**Alternativas descartadas**: `tenacity` (dep nueva); retries del transporte de `httpx` (solo
cubren fallos de conexión, **no** códigos 5xx ni la reapertura de sesión MCP).

### D5 — Reconexión e idempotencia bajo reintento
**Decisión**: si una invocación falla por un error de **sesión/transporte** (sesión caída tras
reinicio del Gateway, `Mcp-Session-Id` inválido), el gestor **reabre** la sesión (cierra el stack y
vuelve a abrir + `negotiate_auto`) y el helper reintenta la llamada. Agotados los reintentos ⇒ el
cliente devuelve `error_origen` (mapeo actual en `invocar`).
**Idempotencia (VIII)**: un reintento repite la **misma** llamada con los **mismos** argumentos.
Para `presentar_reclamo` el `token_confirmacion` es clave de idempotencia (token→folio, `013`): un
reintento devuelve el **mismo folio**, no duplica. `preparar_reclamo` reintentado puede emitir un
token extra **no usado** (inocuo; el efecto real lo gatea `presentar`). Las lecturas son
naturalmente idempotentes.
**Rationale**: la resiliencia no debe crear efectos duplicados; el mecanismo de `013` ya lo
garantiza para la única escritura existente, sin añadir nada nuevo.

### D6 — Gateway en modo stateless (`statefulMode: stateless`)
**Decisión**: activar `mcp.statefulMode: stateless` en `gateway/agentgateway/config.yaml`.
**Rationale**: en stateless el gateway **no** emite `Mcp-Session-Id`; el cliente igual hace
`initialize` (responde HTTP 200 sin session id — verificado en la doc de solo.io). Beneficios: un
**reinicio** del gateway no invalida sesiones (sin 404 por session id perdido) y se escalan réplicas
**sin estado** en memoria. No rompe el bridge (el handshake sigue igual); complementa la reconexión.
Se añade `terminate_on_close=False` al `streamable_http_client` (no hay sesión que terminar con un
DELETE). **Alternativas descartadas**: stateful (default) — ata el cliente a una réplica y el
`Mcp-Session-Id` perdido tras reinicio causa 404, justo lo que RF-05 quiere evitar.
*Validación live pendiente (quickstart), como T027.*

### D7 — Pool HTTP a nivel de proceso (sockets calientes)
**Decisión**: el bridge mantiene **un** `httpx.AsyncClient` con
`httpx.Limits(max_connections=200, max_keepalive_connections=50)` (config
`MANUBANK_MCP_MAX_CONNECTIONS`/`MANUBANK_MCP_MAX_KEEPALIVE`) creado **una vez** y que **sobrevive** a
las reconexiones de la sesión MCP (`_reabrir` reusa el pool; solo `cerrar()` lo cierra).
**Rationale**: mantener abiertos los sockets TCP/TLS ahorra el *handshake* de red por petición a
escala (miles de usuarios). El SDK `mcp` **no** cierra el `http_client` que se le pasa (lo gestiona
el bridge), por eso reutilizarlo entre reaperturas es seguro. El JWT **no** va en el pool (cabeceras
estáticas: app-token + x-conversation-id), lo que mantiene el pool identidad-agnóstico (FR-011).
**Alternativas descartadas**: crear/cerrar el `AsyncClient` por reapertura (estado previo) — perdía
los sockets calientes en cada reconexión.

### D8 — Singleton de aplicación (`obtener_app`)
**Decisión**: `src/agent/aplicacion.py:obtener_app(constructor)` memoiza (doble-chequeo con lock) la
construcción de **agente + puente**, de modo que el grafo LangGraph y el descubrimiento de las tools
de los 3 MCP ocurren **una vez** por proceso; `main` la usa.
**Rationale**: formaliza RF-01 ("instanciar una sola vez al arrancar") y deja el patrón listo para el
*lifespan* de un servidor de larga vida. En el CLI/REPL equivale a una construcción por proceso.
**Alternativas descartadas**: construir por invocación (coste de handshake + grafo repetido).

## Threat model (incremental)

| # | Amenaza | Vector | Mitigación en esta feature |
|---|---------|--------|----------------------------|
| T-14.1 | Fuga del JWT al contexto del LLM | Exponerlo en schema/estado/historial al reusar sesión | JWT por-argumento excluido del schema (D2); sesión identidad-agnóstica; eval IV verde (INV-A14) |
| T-14.2 | Cruce de identidad entre peticiones | Sesión compartida que "recuerde" un JWT | La sesión **no** porta identidad; cada llamada lleva su `jwt_usuario` (FR-011/INV-A14) |
| T-14.3 | Efecto duplicado por reintento | Reintentar una escritura | Idempotencia por token→folio de `013` (D5/INV-A12-nota) |
| T-14.4 | Reintentos como amplificador (DoS/tormenta) | Backoff nulo o reintento de no-transitorios | Máx. 3 reintentos, backoff+jitter, clasificador estricto (D4/INV-A11) |
| T-14.5 | Fuga de detalle técnico del origen | Propagar traza/código al agotar reintentos | Mapeo a `error_origen` genérico (III/INV-A12) |
| T-14.6 | PII en logs de reintento/reconexión | Registrar argumentos o el JWT | El cliente no registra JWT ni argumentos; solo tipo de error/contadores no sensibles (XI) |

**Brechas**: esta feature **no abre** brechas nuevas y **no cierra** las abiertas (SEC-004/008 de
movimientos/descripción en claro siguen igual; SEC-002/005 de la frontera/vault sin cambios).
Riesgo residual documentado: **doble auditoría at-least-once** si un reintento repite una llamada
que ya alcanzó el MCP pero cuya respuesta se perdió — sin PII, aceptable, no es SEC nueva.

## NEEDS CLARIFICATION
Ninguna. Las dos decisiones de mayor impacto (D1, D2) fueron confirmadas por el usuario; el resto
tiene defaults razonables documentados.
