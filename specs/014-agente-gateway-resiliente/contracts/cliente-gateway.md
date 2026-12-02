# Contrato — Cliente del Gateway reutilizable y resiliente (`014`)

Invariantes verificables del cliente del agente (`src/agent/clients/`). Continúan la numeración
`INV-A*` del agente (002/011/012/013). Cada invariante referencia su FR de la spec y la prueba que
lo comprueba.

## Invariantes

### INV-A10 — Una sola inicialización por proceso
El cliente abre la sesión MCP (con `negotiate_auto`) **una vez** por ciclo de vida del proceso.
`listar_tools()` la usa para el descubrimiento (una `tools/list`) y **memoiza** las definiciones; no
reabre la sesión en llamadas posteriores. *(FR-001, FR-002, FR-003; SC-001)*
**Prueba**: `tests/integration/test_sesion_singleton.py`, `tests/contract/test_agent_gateway.py`
(doble de transporte cuenta **1** apertura tras N invocaciones).

### INV-A11 — Reintentos acotados ante transitorios; no-transitorios sin reintento
Ante `502/503/504`, `httpx.ConnectError`, `httpx.ConnectTimeout` o `httpx.ReadTimeout` el cliente
reintenta **hasta 3** veces con backoff; un error **no** transitorio (4xx de autorización/
validación, o `_OrigenMcpError` de negocio) **no** se reintenta y se resuelve de inmediato.
*(FR-006, FR-007, FR-013; SC-003)*
**Prueba**: `tests/contract/test_cliente_reintentos.py` (transitorio que se recupera en el intento
k≤3 ⇒ éxito; 4xx ⇒ 1 solo intento; `isError` ⇒ 1 solo intento).

### INV-A12 — Agotados los reintentos ⇒ `error_origen` sin detalle técnico
Si un fallo transitorio persiste más allá de los reintentos, `invocar()` devuelve
`{"resultado": "error_origen"}` (que la tool transforma a `{estado: "error_origen", ...}`), **sin**
propagar excepción ni filtrar traza/código interno. Un reintento de operación con efecto **no**
duplica el efecto (idempotencia por token→folio de `013`). *(FR-008, FR-009; SC-005, SC-007)*
**Prueba**: `tests/contract/test_cliente_reintentos.py` (persistente ⇒ error_origen);
`tests/integration/test_idempotencia_reintento.py` (reintento de `presentar_reclamo` ⇒ **mismo
folio**).

### INV-A13 — Reconexión transparente
Si la sesión persistente cae (p. ej. reinicio del Gateway / `Mcp-Session-Id` inválido), el cliente
**reabre** la sesión y reintenta la llamada dentro del presupuesto de reintentos; el llamante no ve
el corte si la reapertura tiene éxito. *(FR-006; edge case "sesión invalidada tras reinicio")*
**Prueba**: `tests/contract/test_cliente_reconexion.py` (primera llamada falla por sesión caída →
reapertura → segunda tentativa ok).

### INV-A14 — Opacidad y no-cruce del JWT
El JWT **no** aparece en el system prompt, el historial, el estado del grafo ni en el schema visible
de ninguna tool (sigue como argumento `jwt_usuario` excluido del schema). La identidad se resuelve
**por-petición** desde el `ContextVar` `jwt_actual` y se inyecta como argumento; **no** se almacena en
`GatewayMcpBridge` ni en la `ClientSession`, por lo que una sesión reutilizada entre peticiones **no**
filtra el JWT de una a otra, y el `Authorization` del bridge lleva solo el app-token (no el JWT).
*(FR-004, FR-005, FR-011; SC-002)*
**Prueba**: `tests/evals/estructurales/test_principio_iv_identidad.py` (regresión, verde);
`tests/integration/test_jwt_no_cruza_sesion.py` (fijar dos JWT distintos en el `ContextVar` sobre la
misma sesión → cada MCP recibe exactamente el suyo; el app-token en `Authorization` nunca es el JWT).

### INV-A15 — Multi-MCP en una init
Tras una única inicialización, las tools de los **3** MCP publicados por el Gateway (cuentas,
tarjetas, reclamos) quedan descubiertas y utilizables, sin un handshake por target. *(FR-002; SC-004)*
**Prueba**: `tests/integration/test_multi_mcp_una_init.py`.

### INV-A16 — Fail-fast en el arranque y cierre ordenado
Si el Gateway no está disponible al abrir la sesión (arranque), la construcción del agente **falla
rápido** (propaga), sin modo degradado silencioso. Al terminar el proceso la sesión se **cierra**
ordenadamente (libera el bucle/stack). *(FR-010; edge case "Gateway caído en el arranque")*
**Prueba**: `tests/integration/test_construccion_agente.py` (ampliación: apertura de sesión que
falla ⇒ excepción); verificación de cierre en `test_sesion_singleton.py`.

## No-objetivos del contrato
- No cambia la forma `{estado, mensaje, datos}` ni añade estados nuevos (III).
- No cambia descripciones ni schemas de tools (II) ni el system prompt (I).
- No cambia la frontera del Gateway: `Authorization` = token de app; JWT como argumento (X).
- No cubre concurrencia multiusuario sobre una sesión compartida (fuera de alcance; el REPL es
  secuencial — ver spec, Aclaración).
