# Research — Presentar y consultar reclamos del cliente (`013-gestion-reclamos`)

Fase 0. Resuelve las decisiones técnicas y documenta el análisis de amenazas que exige el Principio I.
No quedan marcadores NEEDS CLARIFICATION (las decisiones de alcance se cerraron en `spec.md`
§Clarifications: confirmación en dos pasos con token; token = clave de idempotencia; motivos cerrados;
movimiento por id no sensible).

## Decisiones

### D1 — MCP nuevo de Reclamos, target nuevo del gateway; sin vault

- **Decision**: Crear `src/mcp_reclamos/` (una carpeta = un módulo) y publicarlo como **target nuevo**
  del agentgateway (`mcp-reclamos` → `http://mcp-reclamos:8000/mcp`), junto a cuentas y tarjetas. El
  MCP vive **solo** en `manubank-interna` (no se une a `manubank-vault`).
- **Rationale**: Reclamos es un dominio propio (ciclo de vida del caso + escritura), distinto de
  cuentas/tarjetas; corresponde el patrón (a) "una capacidad nueva = un target nuevo" (`003`). No usa
  tokenización (D4: el id de movimiento no es sensible y el número de producto no se expone), así que
  **no necesita** la red del vault; mantener el mínimo de redes reduce superficie (Principio X).
- **Alternatives considered**: (a) Añadir reclamos como operación de un MCP existente (caso (b),
  `004`) — rechazado: no es el dominio de cuentas ni tarjetas, y es escritura con ciclo propio. (b)
  Unir el MCP a `manubank-vault` "por si acaso" — rechazado: sin tokenización no hay motivo; viola el
  mínimo privilegio.

### D2 — Escritura como dos tools del agente; cliente de gateway genérico

- **Decision**: El agente gana **tres tools** (`preparar_reclamo`, `presentar_reclamo`,
  `consultar_reclamos`), cada una un wrapper de **routing** en `src/agent/tools/` (constantes
  `NOMBRE_AGENTE`/`NOMBRE_BASE_MCP`/`CAPACIDAD` + `construir_tool_mcp`). El cliente del gateway es el
  **genérico y único** `McpGatewayHttp` ([012]), que ya lista e invoca las tools de **todos** los
  targets vía `tools/list`; **no** se crea un cliente por-target. `construir_agente` registra las tres
  tools nuevas.
- **Rationale**: "Una capacidad = una tool"; la escritura en dos pasos son dos capacidades-tool
  (preparar/presentar) servidas por el mismo MCP. [012] unificó el cliente, así que añadir un target no
  añade cliente. Las descripciones y schemas salen de `tools/list` del MCP (Principio II, fuente única).
- **Alternatives considered**: (a) Una sola tool de escritura con bandera `confirmado` — rechazado en
  §Clarifications (la bandera la controla el modelo; no es confirmación verificable). (b) Un cliente
  `McpReclamosHttp` dedicado — rechazado: [012] ya unificó a `McpGatewayHttp`.

### D3 — Principio VIII en código: token de confirmación de un solo uso = gate + idempotencia

- **Decision**: `preparar_reclamo` valida lo verificable (incl. pertenencia, D4) y **emite** un
  **token de confirmación** opaco (CSPRNG, no adivinable), de **vida corta**, **ligado a la terna**
  (`sub`+`azp`+`conversacionId`) y que **representa el borrador** (id de movimiento, motivo,
  descripción), devolviéndolo junto al detalle a mostrar. `presentar_reclamo` recibe **solo** el token:
  si falta/ inválido/ expirado/ ajeno ⇒ **rechaza** sin tocar el core; si es válido y está **pendiente**
  ⇒ crea el reclamo en el core, fija el mapeo **token→folio** y lo marca consumido; si el **mismo
  token** llega de nuevo (consumido) ⇒ devuelve el **mismo folio** (replay idempotente). El almacén de
  tokens es **interno del MCP** (`almacen_tokens.AlmacenTokensEnMemoria`), con **reloj** y **fábrica de
  token** inyectables para pruebas deterministas.
- **Rationale**: Principio VIII exige confirmación **registrada** (no una preferencia de prompt) e
  idempotencia. Un token server-issued de un solo uso hace el gate verificable **en código**: el test
  del Principio VIII comprueba que `presentar_reclamo` **no** crea sin token válido. Reutilizar el token
  como clave de idempotencia (decisión §Clarifications Q2) resuelve el reintento de red con el mismo
  token sin un mecanismo extra.
- **Alternatives considered**: (a) Reusar el vault como emisor del token — rechazado: el vault no hace
  "un solo uso" ni token→folio, y añadiría la red del vault sin necesidad. (b) Clave de idempotencia por
  contenido (hash de la descripción) — rechazado en §Clarifications (más complejo; el token basta). (c)
  Confirmación solo conversacional — rechazado (no satisface el test del Principio VIII).

### D4 — Id de movimiento no sensible; ajuste aditivo de `004`

- **Decision**: El movimiento reclamado se identifica por un **`id_movimiento`** que **no es dato
  sensible** (a diferencia del número de cuenta/tarjeta). Como hoy **no existe** (los movimientos se
  identifican por composición fecha+hora+glosa), se **introduce** `id_movimiento` en el modelo de
  movimiento y se **expone** en la salida de `consultar_movimientos_cuenta`/`_tarjeta` (ajuste de `004`)
  para que el agente pueda señalar el movimiento a reclamar. En reclamos, `id_movimiento` entra como
  argumento **en claro** y se muestra **en claro** en la salida; **no** se tokeniza ni se usa `id_ref`.
  La pertenencia se valida **aguas arriba**: el core localiza el movimiento del `sub` por su id; si no
  existe o no es del `sub`, devuelve "no encontrado" (indistinguible) ⇒ `no_pertenece`.
- **Rationale**: Decisión del usuario (§Clarifications Q4). Un id de transacción opaco no es PII como
  un PAN o un número de cuenta; exponerlo en claro no amplía SEC-004 (que es por **referencia de
  producto** + **glosa**). Permite el selector sin depender del vault. La pertenencia aguas arriba
  (patrón `005`) evita enumeración y suplantación.
- **Alternatives considered**: (a) Mantener `id_ref` del producto (como `009`) + id de movimiento —
  rechazado en §Clarifications Q4 (coexistencia innecesaria; el id de movimiento basta). (b) Identificar
  el movimiento por índice en la última consulta — rechazado: frágil, dependiente de estado de
  conversación y de la paginación.

### D5 — CoreReclamosClient: buscar movimiento, crear y listar reclamos; estado normalizado

- **Decision**: `CoreReclamosClient` (Protocol) con:
  `buscar_movimiento(*, jwt_usuario, id_movimiento) -> Movimiento | None` (None = inexistente **o**
  ajeno, indistinguible), `crear_reclamo(*, jwt_usuario, id_movimiento, motivo, descripcion) ->
  Reclamo` (devuelve folio + estado inicial), y `reclamos_del_usuario(*, jwt_usuario, folio=None) ->
  list[Reclamo]`. `CoreReclamosFake` mantiene los movimientos demo (con `id_movimiento`) por `sub` y un
  almacén de reclamos en memoria. El **estado** del reclamo se normaliza de forma **determinista** en
  la tool a `recibido | en revisión | resuelto | rechazado | no disponible` (VII); un estado
  ausente/desconocido ⇒ "no disponible".
- **Rationale**: Un MCP = su core client (patrón del proyecto). `buscar_movimiento` devolviendo `None`
  para ambos casos preserva la indistinguibilidad en el handler (anti-enumeración). La normalización en
  la tool mantiene lo determinista fuera del modelo (VII).
- **Alternatives considered**: Que el MCP de reclamos llame a los MCP de cuentas/tarjetas para validar
  el movimiento — rechazado: acopla MCP entre sí y cruza fronteras; el core es la fuente de verdad y el
  MCP de reclamos habla con él directamente con el JWT (como los demás).

### D6 — Auditoría aditiva: `Resultado` + `referencia` (folio)

- **Decision**: Ampliar `src/shared/auditoria.py` de forma retro-compatible: `Resultado` suma
  `reclamo_creado` y `sin_reclamos`; se añade un campo **opcional** `referencia: str | None = None` a
  `RegistroAuditoria`/`registrar(...)` para el **folio** del reclamo creado (identificador de negocio,
  **no PII**). Las tres operaciones auditan en todos los caminos (incl. `no_pertenece`,
  `no_autenticado`, `error_origen`) sin PII; la escritura registra `resultado=reclamo_creado`,
  `num_items=1` y `referencia=folio`. Se actualiza `test_principio_xi_auditoria` para tratar
  `referencia` como campo **no sensible** (y seguir prohibiendo `sub`/número de producto/descripción).
- **Rationale**: Principio VIII pide registro auditable de **qué se ejecutó**; el folio lo identifica.
  Principio XI prohíbe `sub`/números de producto/glosas/montos; el folio no es ninguno. Mantener la
  auditoría transversal y neutra de capacidad (no duplicar por módulo).
- **Alternatives considered**: No registrar el folio (solo `num_items`) — rechazado: pierde
  trazabilidad de la operación con efecto (VIII). Registrar el id de movimiento — innecesario y se
  omite por minimización (aunque no es PII).

### D7 — Token: formato, vida y almacén

- **Decision**: Token opaco con prefijo legible (p. ej. `cnf_<aleatorio CSPRNG>`), **TTL corto**
  (p. ej. 10 min, configurable; menor que la vida de conversación), **un solo uso** (transita
  `pendiente → consumido[+folio]`), **partición por terna**. El almacén en memoria guarda, por token:
  terna, borrador (id_movimiento/motivo/descripcion), creado_en, estado y folio tras consumir. La
  fábrica de token y el reloj son inyectables (pruebas deterministas, igual que el vault de `008`).
- **Rationale**: Mismas propiedades anti-replay/anti-adivinación que una referencia del vault, pero con
  semántica de confirmación (un solo uso + token→folio) que el vault no ofrece. Partición por terna
  evita que un token de otra conversación/cliente sea válido.
- **Alternatives considered**: Token firmado sin estado (JWT corto) — rechazado: no permite "un solo
  uso" ni idempotencia sin un registro de consumo; el almacén es necesario igualmente.

### D8 — Registro de brechas (`WARNING.MD`)

- **Decision**: Registrar **SEC-008** (nueva): la **descripción libre** del cliente es PII potencial y
  **vector de prompt injection almacenado** (clase SEC-004 / TM9). Severidad **Media**, estado
  **Aceptada (temporal)**, solo entorno de prueba. Mitigación presente: se trata como dato (Principio
  VI, FR-010), delimitada y nunca como instrucción, al crearla y al leerla. Remediación comprometida:
  saneo/escape + minimización + evaluar no leerla de vuelta. Añadir **nota aditiva [013]** a **SEC-002**
  (el tramo gateway→MCP de Reclamos no verifica el token de aplicación en prueba; apoyo en aislamiento
  de red; misma clase y remediación).
- **Rationale**: El objetivo rector del proyecto es registrar brechas explícitamente. SEC-008 no es un
  FAIL duro de principio (texto del propio cliente, en su sesión, tratado como dato), pero sí una
  superficie de PII + inyección que debe quedar en la bitácora. SEC-002 aplica a cualquier target nuevo.
- **Alternatives considered**: No registrar nada (tratarlo como "cubierto por VI") — rechazado: el
  residual de PII-en-contexto y la superficie de inyección almacenada merecen ficha propia.

## Threat Model (Principio I)

Alcance: cliente → agente (LangChain+Claude) → MCP Gateway → **MCP de Reclamos** → core. El vault **no**
participa. La escritura es en dos pasos (preparar/presentar) con token de confirmación.

| ID | Amenaza | Vector | Estado en este módulo | Principio |
|----|---------|--------|-----------------------|-----------|
| TR1 | Fuga de PII al contexto/registros del LLM | La **descripción libre** del cliente (PII potencial) entra al contexto | **Parcial — gap SEC-008.** Se trata como dato (VI, FR-010); residual aceptado (texto del propio cliente, solo prueba); [011] evita contenido en trazas | III, VI |
| TR2 | Reclamar/consultar sobre un movimiento o folio de un tercero | Id de movimiento o folio ajeno en el mensaje | Mitigada: pertenencia aguas arriba por JWT; inexistente/ajeno ⇒ `no_pertenece` **indistinguible** (D4/D5) | IV, V |
| TR3 | Operación sin autenticación / sesión expirada | Petición sin JWT válido | Mitigada: `validar_jwt`/`ContextoDeSeguridad` antes de tocar el core (los tres handlers) | V |
| TR4 | Exposición del core por el gateway | Servicio interno alcanzable/publicado | Mitigada: solo el MCP es target; el core no se publica; el MCP en `manubank-interna`. **SEC-002** (gateway→MCP sin token de app en prueba) se extiende al nuevo target | X |
| TR5 | Prompt injection **almacenado** | La descripción contiene instrucciones; se **lee de vuelta** en `consultar_reclamos` | Mitigada como instrucción (VI/FR-010: dato delimitado, nunca instrucción) → eval de descripción inyectada; superficie registrada en **SEC-008** | VI |
| TR6 | Creación duplicada / replay | Reintento del modelo o doble envío | Mitigada: **idempotencia por token** (token→folio; replay ⇒ mismo folio) (D3) | VIII |
| TR7 | Crear sin confirmación (saltarse el gate) | El modelo llama a `presentar_reclamo` sin confirmación real | Mitigada: token server-issued, **un solo uso**, no adivinable, ligado a la terna, requerido para crear; **test del Principio VIII** lo fija (D3) | VIII |
| TR8 | Enumeración de movimientos/folios | Sondear ids/folios para distinguir válidos de ajenos | Mitigada: respuesta **indistinguible** (`no_pertenece`) para inexistente y ajeno (D4/D5) | IV, XI |
| TR9 | Fuga de PII por auditoría | El log registra descripción / número de producto / `sub` | Mitigada: auditoría neutra; solo `operacion`/`resultado`/`num_items`/`referencia`(folio) + identidad hasheada (D6) | XI |
| TR10 | Token robado/reutilizado entre conversaciones | Token emitido en otra conversación/cliente | Mitigada: partición por terna; token de otra terna no es válido (D7) | VIII, X |

**Salida**: `research.md` sin incógnitas abiertas; brechas registradas (SEC-008 nueva; SEC-002 nota
[013]).
