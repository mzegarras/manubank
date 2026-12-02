# Contrato — Lado agente: descripción y schema derivados de tools/list

Feature `012`. Invariantes verificables (`INV-A*`) del lado del agente. Aplica a las 4 tools expuestas al
LLM: `consultar_cuentas`, `consultar_tarjetas`, `consultar_movimientos_cuenta`,
`consultar_movimientos_tarjeta`.

## INV-A1 — Descripción desde el MCP

La `description` de cada tool del agente DEBE ser la publicada por el MCP en `tools/list` (normalizada con
dedent/strip), no un texto cableado en `src/agent/tools/`.

- Verificación: construida la tool con el cliente fake (que sourcing del MCP real), `tool.description`
  coincide con `descripcion_desde_docstring(definicion.description)`; no existe constante `_DESCRIPCION`
  en los módulos de tools.

## INV-A2 — Schema desde el MCP, menos la identidad

El `args_schema` de cada tool del agente DEBE ser el `input_schema` del MCP **sin** `jwt_usuario` (ni en
`properties` ni en `required`). Los demás parámetros (p. ej. `tipo`, `anio`, `mes`, `id_ref`, `desde`) y
sus descripciones DEBEN provenir del MCP.

- Verificación: `jwt_usuario not in tool.args`; los parámetros de negocio esperados están presentes con
  su `description`.

## INV-A3 — Identidad no parametrizable por el LLM (Principio IV)

Ninguna tool del agente DEBE exponer un parámetro de identidad del cliente. El JWT se inyecta en el
wrapper desde el contexto seguro de la conversación.

- Verificación: eval estructural `test_principio_iv_identidad` falla si alguna de las 4 tools expone
  `jwt_usuario` (o cualquier nombre de la lista de identidad) en `tool.args`.

## INV-A4 — Salida `{estado, mensaje, datos}` (Principios III/VII)

Invocar la tool DEBE devolver `{estado, mensaje, datos}`; para `consultar_tarjetas`, los flags tri-estado
ya normalizados (`habilitada|deshabilitada|no disponible`). El wrapper transforma el dict interno del MCP
con `a_resultado(capacidad, ...)`.

- Verificación: evals `test_principio_iii_resultados` y `test_principio_vii_flags` siguen verdes;
  `no_autenticado` cuando no hay JWT; `error_origen` con mensaje genérico ante fallo.

## INV-A5 — El wrapper solo inyecta identidad en la entrada

En la entrada, la única responsabilidad del wrapper es construir
`argumentos = {**args_del_llm, "jwt_usuario": jwt or ""}` y delegar en `cliente.invocar(nombre_base, …)`.
No declara parámetros ni descripción propios.

- Verificación: inspección de código; invocación con fake entrega el JWT correcto al handler y respeta el
  resto de argumentos.

## INV-A6 — Nombres de tools del agente estables

El conjunto de nombres expuestos al LLM DEBE ser exactamente
`{consultar_cuentas, consultar_tarjetas, consultar_movimientos_cuenta, consultar_movimientos_tarjeta}`
(4), independientemente del prefijo que el Gateway ponga a los nombres del MCP.

- Verificación: `test_principio_i_prompt` (nombres no aparecen en el prompt) sigue verde; el agente
  registra 4 tools con esos nombres.

## INV-A7 — Fail-fast en construcción

Si `cliente.listar_tools()` falla al construir el agente, la construcción DEBE abortar con error claro,
sin exponer capacidades sin descripción, sin modo degradado ni caché, y sin registrar identidad/datos
sensibles.

- Verificación: con un cliente cuyo `listar_tools()` lanza, `construir_agente(...)` propaga una excepción;
  no se devuelve un agente con tools incompletas.

## INV-A8 — Frontera del Gateway (Principio X)

El código del agente NO DEBE importar el MCP ni el core; obtiene definiciones solo a través del cliente
(Gateway). (Los fakes de test pueden importar el MCP: son el doble del servicio.)

- Verificación: inspección de imports de `src/agent/`.
