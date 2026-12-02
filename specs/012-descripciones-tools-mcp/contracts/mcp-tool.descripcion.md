# Contrato — Lado MCP: la tool publica su descripción y schema (tools/list)

Feature `012`. Invariantes verificables (`INV-M*`) del lado de los servidores MCP (Cuentas y Tarjetas).
Aplica a las 4 tools: `consultar_cuentas_tool`, `consultar_tarjetas_tool`,
`consultar_movimientos_cuenta_tool`, `consultar_movimientos_tarjeta_tool`.

## INV-M1 — La descripción describe el contrato final (no el formato interno)

El docstring de cada `@mcp.tool()` DEBE describir el resultado **que recibe el agente** —la forma
`{estado, mensaje, datos}`— y enumerar sus **estados** aplicables. NO DEBE describir el formato de cable
interno (`resultado`, listas crudas) como lo que el consumidor recibe.

- Verificación: inspección + eval estructural que comprueba que la descripción menciona los estados de la
  capacidad (al menos `ok` y `error_origen`, y los propios: `sin_cuentas`/`sin_tarjetas`/`sin_movimientos`,
  `no_pertenece`/`periodo_invalido` donde aplique).

## INV-M2 — Nivel Principio II

Cada descripción DEBE incluir: qué devuelve y de quién (siempre el cliente autenticado), cuándo usarla y
cuándo no (si hay otra tool parecida), y los estados. Los **parámetros visibles** (no identidad) DEBEN
llevar descripción vía `Annotated[T, Field(description=...)]`, con su valor por defecto y rango cuando
aplique (p. ej. `mes` 1–12).

- Verificación: el `input_schema` de cada parámetro no-identidad contiene `description` no vacía.

## INV-M3 — La descripción no documenta la identidad ni filtra PII

El docstring NO DEBE documentar `jwt_usuario` (el LLM leería la descripción completa) ni contener PII,
secretos, nombres de sistemas internos o códigos técnicos del origen.

- Verificación: la `description` no contiene la subcadena `jwt_usuario` ni términos internos
  (p. ej. `traceback`, `http`, nombres de host).

## INV-M4 — La identidad sigue siendo un parámetro requerido llamado `jwt_usuario`

Cada tool que necesita identidad DEBE declarar el parámetro `jwt_usuario: str` y DEBE aparecer en
`required` del `input_schema`. Es la convención que el agente usa para excluirlo (ver contrato del agente).

- Verificación: `input_schema.properties` contiene `jwt_usuario` y `input_schema.required` lo incluye.

## INV-M5 — Sin cambios de contrato funcional

El conjunto de parámetros de negocio, estados y la salida de datos NO cambian respecto a las features
previas (003/004/005/007/008/009/010). En particular la salida de movimientos sigue en claro (SEC-004
intacta; esta feature no la toca).

- Verificación: las pruebas de contrato del MCP (`INV-M*` de features previas) siguen verdes.

## INV-M6 — Normalización determinista permanece fuera del modelo

La normalización de flags tri-estado y los mensajes por estado NO se resuelven en el MCP ni se delegan al
modelo: siguen en la tool del agente (`shared/resultado.a_resultado`). El MCP conserva su formato interno.
