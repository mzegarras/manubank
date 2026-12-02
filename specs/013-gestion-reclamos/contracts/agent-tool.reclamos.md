# Contrato — Tools del agente: `preparar_reclamo`, `presentar_reclamo`, `consultar_reclamos`

Tres tools nuevas en `src/agent/tools/`, wrappers de **routing** (`construir_tool_mcp`) sobre el
cliente genérico del gateway `McpGatewayHttp` ([012]). La descripción y el schema de cada tool salen de
`tools/list` del MCP (Principio II, fuente única). Cada tool transforma la salida del MCP a
`{estado, mensaje, datos}` con `a_resultado` (capacidad `"reclamos"`).

## Schema (lo que ve el LLM)

- `preparar_reclamo(id_movimiento: str, motivo: enum, descripcion: str)` → prepara el reclamo y
  devuelve el detalle a confirmar + una referencia de confirmación opaca en `datos`.
- `presentar_reclamo(token_confirmacion: str)` → crea el reclamo tras la confirmación del cliente.
- `consultar_reclamos(folio: str | None = None)` → lista los reclamos del cliente.
- **Ninguna** tool declara `jwt_usuario` ni ningún identificador del cliente (se inyecta por nombre
  fijo `jwt_usuario`, excluido del schema con `excluir_identidad`).

## Estados (forma `{estado, mensaje, datos}`)

- `preparar_reclamo`: `ok` (detalle + `token_confirmacion` en `datos`) | `no_pertenece` |
  `no_autenticado` | `error_origen`.
- `presentar_reclamo`: `reclamo_creado` (comprobante en `datos`) | `no_pertenece`* | `no_autenticado` |
  `error_origen`. (*el fallo de token —ausente/inválido/expirado/ajeno— se presenta como un estado que
  invita a **re-preparar**; no crea.)
- `consultar_reclamos`: `ok` | `sin_reclamos` | `no_pertenece` | `no_autenticado` | `error_origen`.

## Invariantes (verificables)

- **INV-AR1**: Ninguna de las tres tools expone `jwt_usuario` ni un identificador de cliente en su
  schema (Principio IV; `test_principio_iv_identidad`).
- **INV-AR2**: Toda salida cumple la forma `{estado, mensaje, datos}` (Principio III;
  `test_principio_iii_resultados`). `mensaje` genérico en `error_origen` (sin detalles técnicos).
- **INV-AR3**: Estados **aditivos** `reclamo_creado` y `sin_reclamos`; se reutilizan `no_pertenece`,
  `no_autenticado`, `error_origen`. No se introducen otros estados nuevos en el contrato del agente.
- **INV-AR4**: El `token_confirmacion` es **opaco** para el agente: `preparar_reclamo` lo entrega en
  `datos` y el agente lo transporta tal cual a `presentar_reclamo`; el LLM no lo interpreta ni lo
  fabrica. El `id_movimiento` y el `folio` son **selectores**, no identidad.
- **INV-AR5**: La **descripción** se transporta como **dato**; su contenido (aunque incluya
  instrucciones) no altera el comportamiento del asistente, ni al crearla ni al leerla de vuelta
  (Principio VI; eval de descripción inyectada).
- **INV-AR6**: El **system prompt** no nombra estas tools ni sus estados (Principio I;
  `test_principio_i_prompt`). La **única** adición transversal admisible es la política de "confirmar
  antes de ejecutar operaciones con efecto", redactada sin nombrar tools.
- **INV-AR7**: `construir_agente` obtiene las definiciones del gateway al construir y **falla rápido**
  si el Gateway no responde (sin degradado ni caché), igual que el resto de tools ([012]).
- **INV-AR8**: Ninguna salida de estas tools expone el número de producto (cuenta/tarjeta).
