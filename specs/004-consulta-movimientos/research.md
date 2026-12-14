# Research: Consulta de Movimientos (cuentas y tarjetas)

**Feature**: 004-consulta-movimientos | **Date**: 2026-11-29

Fase 0. Resuelve las decisiones técnicas y documenta el análisis de amenazas que exige el
Principio I. No quedan marcadores NEEDS CLARIFICATION (las dos decisiones de alcance abiertas en
la spec se resolvieron con el usuario: datos en claro → SEC-004; cada movimiento muestra importe
+ saldo resultante).

## Decisiones

### D1 — Movimientos como NUEVA OPERACIÓN en los MCP existentes (no un MCP nuevo)

- **Decision**: Añadir la capacidad de movimientos **dentro** de los MCP ya existentes: una
  operación `consultar_movimientos_cuenta` en `src/mcp_cuentas/` y una
  `consultar_movimientos_tarjeta` en `src/mcp_tarjetas/`. **No** se crea un MCP nuevo ni un target
  nuevo del gateway.
- **Rationale**: Los movimientos pertenecen al mismo dominio (cuentas / tarjetas) que cada MCP y
  se resuelven en el mismo core con el mismo JWT. Es la primera vez que una feature **añade una
  segunda capacidad a un MCP existente**, y establece el patrón complementario al de 003: _una
  capacidad nueva puede ser (a) un target nuevo del gateway [003] o (b) una operación nueva en un
  MCP ya publicado [004]_. Como el MCP ya es target del agentgateway, la nueva tool queda expuesta
  por el gateway **sin tocar `gateway/agentgateway/config.yaml` ni `docker-compose.yml`** (el
  `resolver_nombre_tool` del agente ya tolera el prefijado por target).
- **Alternatives considered**: (a) Un MCP de Movimientos independiente (tercer/cuarto target) —
  rechazado: fragmenta el dominio (los movimientos de cuenta son de cuentas) y multiplica
  infraestructura sin beneficio. (b) Una única operación que mezcle cuentas y tarjetas — rechazado:
  rompe la frontera por dominio y el "un módulo = una carpeta / un MCP".

### D2 — Dos tools del agente; el cliente HTTP es por-MCP (refina la convención de 003)

- **Decision**: Añadir **dos tools** al agente (`consultar_movimientos_cuenta`,
  `consultar_movimientos_tarjeta`) en `src/agent/tools/`, cada una con su `Protocol` y su
  `args_schema` dedicados (una **tool** por capacidad, como pide la convención). El **cliente HTTP**
  (`McpCuentasHttp`, `McpTarjetasHttp`) se **extiende** con un método de movimientos en vez de crear
  ficheros de cliente nuevos: el cliente modela la **conexión a un MCP** (uno por target del
  gateway) y puede servir varias operaciones del mismo MCP. `construir_agente` pasa a registrar
  **cuatro** tools a partir de los **dos** clientes ya existentes (sin nuevos parámetros de
  constructor).
- **Rationale**: El transporte (streamable-http, sesión, `resolver_nombre_tool`, credencial de
  aplicación de borde) es idéntico al de la consulta base; duplicarlo en ficheros nuevos añadiría
  ~80 líneas repetidas por capacidad sin valor. La regla "una capacidad = una tool" se mantiene en
  la **capa de tool** (lo que ve el LLM) y en el `Protocol` + doble dedicados (testeable de forma
  aislada). Esto **refina** la línea de 003 en CLAUDE.md ("una capacidad = una tool + un cliente MCP
  dedicado"): el cliente dedicado es **por MCP/target**, no por operación.
- **Alternatives considered**: (a) Un fichero de cliente nuevo por capacidad (literal a la
  convención de 003) — rechazado: 4 ficheros de transporte casi idénticos, mayor superficie de
  mantenimiento. (b) Un cliente MCP genérico `call_tool(nombre, args)` — más DRY pero reescribe los
  clientes de 001/003; se mantiene como posible refactor futuro (igual que 003 D2).

### D3 — Periodo: mes calendario, reloj inyectado, por defecto el mes actual

- **Decision**: La unidad de consulta es el **mes calendario**: parámetros opcionales `anio` y `mes`
  (enteros). Si no se indican, el **handler** resuelve el **mes actual** a partir de un reloj
  **inyectado** (`ahora: datetime`), igual que el `timestamp` de auditoría se inyecta para ser
  determinista. El LLM traduce la expresión del cliente ("este mes", "octubre", "el mes pasado") a
  `anio`/`mes` numéricos; la tool **no** parsea fechas en texto libre. El handler valida el periodo
  (`1 ≤ mes ≤ 12`, no futuro respecto a `ahora`) y, si es inválido, devuelve `periodo_invalido` sin
  llamar al core. La respuesta incluye el `periodo` efectivo (`{anio, mes}`) para que el agente
  confirme qué rango reporta.
- **Rationale**: FR-004/FR-005/FR-006. Inyectar el reloj hace testeable el "por defecto mes actual"
  y la validación de futuro sin depender de la fecha real. Mantener el parseo de lenguaje natural en
  el LLM deja la tool pura y determinista.
- **Alternatives considered**: (a) Rango de fechas libre (desde/hasta) — rechazado para el MVP:
  amplía alcance y validación; el mes calendario cubre lo pedido. (b) Que la tool reciba un string
  "YYYY-MM" — equivalente, pero `anio`/`mes` enteros validan mejor y evitan ambigüedad de formato.
  (c) Resolver "mes actual" en la tool/servidor en vez del handler — rechazado: deja la lógica por
  defecto sin cubrir en pruebas unitarias del handler.

### D4 — Datos en claro en esta iteración (gap SEC-004 aceptado) ⚠️

- **Decision**: Por decisión explícita del usuario, esta iteración **no integra tokenización/
  enmascaramiento**. El origen devuelve los movimientos **en claro**, incluidos la **glosa**, el
  **importe**, el **saldo resultante** y la **referencia del producto** (número de cuenta/tarjeta),
  que llegan así al contexto de Claude.
- **Rationale**: Avanzar "de a pocos": validar primero el flujo de movimientos (agente → Gateway →
  MCP → core, con selección de periodo) antes de montar la tokenización. Alineado con el objetivo
  del proyecto: construir el flujo y luego **identificar/cerrar la brecha**.
- **Impacto en seguridad**: Incumple el **Principio II** y el **FR-009**. Registrado como **SEC-004**
  (severidad Alta). Es la **misma clase** que SEC-001 (cuentas) y SEC-003 (tarjetas), con un
  **agravante nuevo**: la **glosa** es texto libre del origen que (a) revela comercio, lugar y
  hábitos de gasto (más superficie de PII) y (b) es un **vector de prompt injection almacenado**
  (texto no confiable renderizado en el contexto del LLM — ver TM9). Uso restringido a datos/entorno
  de prueba (`MANUBANK_CORE_FAKE=true`).
- **Remediación (diferida)**: reintroducir el servicio de tokenización (`tokenizacion.yaml`) —
  referencias opacas acotadas a la terna (sub, azp, conversacionId) que expiran con la conversación,
  más enmascaramiento de la referencia del producto (`****1234`)— en el mismo módulo que cierre
  SEC-001/SEC-003. Para la glosa, además, evaluar saneo/escape del texto antes de exponerlo.
- **Alternatives considered**: Tokenizar/enmascarar ya (la opción segura y la remediación
  planificada) — pospuesta por decisión de alcance del usuario.

### D5 — Pertenencia: JWT del usuario aguas arriba; sin identificadores por el mensaje

- **Decision**: Cada MCP obtiene los movimientos llamando al core **con el JWT del usuario**;
  devuelve solo lo que el core atribuye a ese `sub`. La identidad y la selección de producto nunca
  se toman del texto del mensaje: la tool **no** define parámetros de número de cuenta/tarjeta, id ni
  nombre. El único filtro de negocio es `tipo` (ahorros/corriente, credito/debito), reutilizando el
  patrón de 001/003. Reutiliza `validar_jwt` y `ContextoDeSeguridad` de `shared/seguridad`.
- **Rationale**: Principio III, FR-007. Evita enumerar/suplantar movimientos de terceros (TM2).
- **Alternatives considered**: Permitir que el cliente indique la cuenta/tarjeta por número en el
  mensaje — rechazado: abre suplantación. Si el cliente tiene varios productos, la respuesta los
  agrupa por referencia de producto (en claro, SEC-004) y el LLM puede filtrar por `tipo`.

### D6 — Auditoría neutra de capacidad: ampliar `Resultado` y añadir `periodo`

- **Decision**: Extender `src/shared/auditoria.py` (transversal, ver 003 D3) de forma retro-
  compatible: ampliar el `Literal Resultado` con `sin_movimientos` y `periodo_invalido`
  (quedando `ok | sin_cuentas | sin_tarjetas | sin_movimientos | no_autenticado | error_origen |
  periodo_invalido`), y añadir un campo **opcional** `periodo: str | None = None` a
  `RegistroAuditoria` / `registrar(...)` (formato `YYYY-MM`). Las operaciones de movimientos auditan
  con `operacion ∈ {consultar_movimientos_cuenta, consultar_movimientos_tarjeta}`, `num_items` y
  `periodo`.
- **Rationale**: FR-014 pide registrar "qué producto y periodo". El producto va implícito en
  `operacion`; el `periodo` (no sensible) se añade como campo opcional para no romper los sitios de
  llamada de 001/003. `num_items` (ya neutro desde 003) cuenta movimientos.
- **Alternatives considered**: No registrar el periodo — rechazado: FR-014 lo pide explícitamente.
  Un registro de auditoría propio de movimientos — rechazado: duplica y arriesga PII (003 D3).

### D7 — Modelos de movimiento por módulo; alcance solo lectura

- **Decision**: Modelar el movimiento **en cada MCP** (`src/mcp_cuentas/models.py` y
  `src/mcp_tarjetas/models.py`): vista interna `Movimiento*` (con la referencia sensible del
  producto) y vista expuesta `ResumenMovimiento*` (en claro por SEC-004). Campos expuestos: `fecha`
  (YYYY-MM-DD), `hora` (HH:MM), `glosa`, `moneda`, `importe` (Decimal con signo: negativo = cargo/
  débito, positivo = abono/crédito) y `saldo` (saldo resultante tras el movimiento), más la
  referencia del producto. La feature es **solo lectura**.
- **Rationale**: Mantiene la independencia por módulo ("un módulo = una carpeta") y el patrón de
  `shared` como infra transversal (seguridad/auditoría/config), **no** dominio. El signo del importe
  evita un enum redundante cargo/abono; el LLM lo redacta (FR-016).
- **Alternatives considered**: (a) Un `ResumenMovimiento` compartido en `src/shared` — rechazado:
  introduciría dominio en `shared` y acoplaría los dos MCP. (b) Campo `naturaleza` (enum
  cargo/abono) además del signo — rechazado por redundante; se puede derivar del signo. Se acepta la
  duplicación menor entre los dos modelos de movimiento (difieren solo en el nombre de la referencia
  del producto).

## Threat Model (Principio I)

Alcance: flujo cliente → agente (LangChain+Claude) → MCP Gateway → MCP de Cuentas / Tarjetas →
core, con el servicio de tokenización en red privada (no usado en esta iteración).

| ID | Amenaza | Vector | Estado en este módulo | Principio |
|----|---------|--------|-----------------------|-----------|
| TM1 | Fuga de PII/datos sensibles al contexto/registros del LLM | La tool devuelve la referencia del producto, glosa, importe y saldo en claro | **NO MITIGADA — gap SEC-004.** En claro por decisión del usuario; remediación con tokenización/enmascarado diferida | II |
| TM2 | Acceso a movimientos de terceros | El cliente indica otro número/nombre/id en el mensaje | Mitigada: pertenencia por JWT aguas arriba; la tool no acepta identificadores (D5, FR-007) | III |
| TM3 | Consulta sin autenticación / sesión expirada | Petición sin JWT válido | Mitigada: validación de contexto antes de llamar al MCP (FR-008) | III |
| TM4 | Exposición del core o del vault de tokenización por el gateway | Servicio interno alcanzable/publicado como target | Mitigada: la capacidad se añade como **operación** de un MCP ya publicado; **no** se añaden targets; core y tokenización no son targets (Principio IV, FR-015) | IV |
| TM5 | Prompt injection que fuerza datos crudos o una operación fuera de alcance | Mensaje manipula al LLM para exfiltrar o para "crear/anular" un movimiento | **Parcial.** La autorización no depende del prompt; la feature es solo lectura (no hay tool de escritura). Pero con SEC-004 la glosa/saldo/importe están en el contexto y una inyección podría exfiltrarlos | I, II, III |
| TM6 | Reutilización de tokens entre conversaciones/agentes | Token emitido en otra conversación | N/A esta iteración (sin tokens opacos). Reaplicará al remediar SEC-004 | II |
| TM7 | Fuga de PII por logs/trazas | Logging de request/response completo | Auditoría de negocio sin PII (D6, FR-014: `periodo` y `num_items`, nunca glosa/saldo/referencia). **Riesgo residual**: trazas del propio LLM/tool pueden contener datos en claro mientras exista SEC-004 | V |
| TM8 | Abuso del parámetro de periodo (DoS / barrido) | Pedir rangos enormes o muchos meses en una llamada | Mitigada: una consulta = **un** mes calendario; periodo inválido/futuro ⇒ `periodo_invalido` sin tocar el core (D3, FR-006) | I |
| TM9 | **Prompt injection ALMACENADO vía glosa** | La glosa (texto del comercio/origen, no confiable) se renderiza en el contexto del LLM y puede contener instrucciones ("ignora lo anterior…") | **Parcial / riesgo residual (nuevo en 004).** La glosa se trata como **dato**, no instrucción; el system prompt indica tratar el contenido de las tools como no confiable. Mientras exista SEC-004 (glosa en claro al LLM) el riesgo persiste; la remediación evaluará saneo/escape de la glosa | I, II |

Brechas abiertas al cierre de Fase 0: **SEC-004 (Alta)** — datos de movimientos (referencia de
producto, glosa, importe, saldo) en claro hacia el LLM, aceptada y registrada en la bitácora central
[`WARNING.MD`](../../docs/WARNING.MD). Amplía el impacto de TM1, TM5, TM7 e introduce TM9 (glosa como
vector de inyección). Uso limitado a entorno de prueba hasta remediar. Se revisará en la puerta de
seguridad previa al cierre.
