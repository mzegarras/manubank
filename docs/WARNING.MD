# Brechas de seguridad de ManuBank

ManuBank es un banco ficticio para aprender a construir asistentes de IA que consultan cuentas y
mueven dinero. Este archivo es la lista honesta de **lo que todavía puede salir mal** y de **lo que
ya se corrigió**. Todo riesgo conocido se anota aquí con un identificador fijo (`SEC-001`,
`SEC-002`…), en vez de ocultarlo.

> **Solo entorno de prueba.** Nada de esto corre con datos reales de clientes.

## Cómo leer este archivo

Cada ficha tiene dos niveles:

1. **En simple.** Dos o tres frases que cualquiera puede entender: qué pasa y cómo está hoy.
2. **Detalle técnico.** Dónde está el problema en el código, qué principio incumple, cómo se piensa
   corregir y qué prueba lo demuestra. Los términos raros están en el [glosario](#glosario).

**Severidad:** qué tan grave sería si alguien lo aprovechara.

| Severidad | Qué significa |
|-----------|---------------|
| Alta | Podría exponer datos de un cliente o provocar una operación que nadie pidió. |
| Media | Debilita una protección, pero hay otra que todavía cubre el riesgo. |
| Informativa | No es un riesgo técnico; es una nota de orden interno. |

**Estado:** en qué punto está.

| Estado | Qué significa |
|--------|---------------|
| Abierta | El problema existe y todavía no está corregido. |
| Aceptada (temporal) | El problema existe y se decidió convivir con él **solo en la demo**. No vale para producción. |
| Mitigada | Se redujo el riesgo, pero no desapareció. |
| Por verificar | Todavía no se sabe si el problema existe; falta una comprobación. |
| Cerrada | Está corregido y hay una prueba que lo demuestra. |

## Resumen: qué sigue vigente

| ID | Qué pasa | Severidad | Estado |
|----|----------|-----------|--------|
| [SEC-009](#sec-009) | Un reclamo se puede crear dos veces | Alta | Abierta |
| [SEC-010](#sec-010) | La bóveda no comprueba el tipo de dato que entrega | Media | Abierta |
| [SEC-004](#sec-004) | El asistente todavía ve parte del detalle de los movimientos | Alta | Aceptada (temporal) |
| [SEC-006](#sec-006) | La pantalla de monitoreo no pide contraseña | Media | Aceptada (temporal) |
| [SEC-008](#sec-008) | El texto libre de un reclamo llega tal cual al asistente | Media | Aceptada (temporal) |
| [SEC-012](#sec-012) | El servidor de identidad de la demo usa claves de fábrica | Media | Aceptada (temporal) |
| [SEC-013](#sec-013) | Se usan funciones de Keycloak todavía preliminares | Media | Aceptada (temporal) |
| [SEC-020](#sec-020) | La página de aprobación de pagos usa un certificado casero | Media | Aceptada (temporal) |
| [SEC-021](#sec-021) | La aprobación del pago aún no usa un segundo factor real | Media | Aceptada (temporal) |
| [SEC-007](#sec-007) | Falta comprobar que el monitoreo no guarde conversaciones | Alta (si se confirma) | Por verificar |
| [SEC-GATE-001](#sec-gate-001) | Observación administrativa en la primera funcionalidad | Informativa | Aceptada (temporal) |

## Resumen: qué ya se cerró

| ID | Qué pasa | Severidad | Estado |
|----|----------|-----------|--------|
| [SEC-001](#sec-001) | El asistente veía el número de cuenta completo | Alta | Cerrada |
| [SEC-002](#sec-002) | Los servicios internos no pedían credencial | Media | Cerrada |
| [SEC-003](#sec-003) | El asistente veía el número de tarjeta completo | Alta | Cerrada |
| [SEC-005](#sec-005) | La bóveda no comprobaba quién le pedía datos | Media | Cerrada |
| [SEC-011](#sec-011) | Se podía falsificar la identidad de un usuario | Alta | Cerrada |
| [SEC-015](#sec-015) | No se comprobaba que la aprobación fuera para ese pago | Alta | Cerrada |
| [SEC-016](#sec-016) | El banco no registraba el pago antes de ejecutarlo | Media | Cerrada |
| [SEC-017](#sec-017) | El sistema de cuentas aceptaba pases que no eran para él | Media | Cerrada |
| [SEC-018](#sec-018) | El servidor que autorizaba pagos no estaba protegido | Media | Cerrada |
| [SEC-019](#sec-019) | El pago se confirmaba sin una segunda aprobación | Alta | Cerrada |
| [SEC-022](#sec-022) | La protección del sistema de tarjetas no estaba probada en vivo | Media | Cerrada |

## Glosario

| Término | En simple |
|---------|-----------|
| Asistente, agente o LLM | El modelo de IA que conversa con el cliente. Se le trata como alguien en quien no se confía: no debe ver datos sensibles ni decidir nada por sí solo. |
| MCP | Un servicio que le da al asistente una capacidad concreta (ver cuentas, ver tarjetas, presentar reclamos). |
| Gateway | La única puerta por la que el asistente puede salir a pedir algo. Revisa cada pedido antes de dejarlo pasar. |
| Core | El sistema central del banco, donde viven las cuentas y el dinero. |
| Vault o bóveda | El servicio que guarda los números reales de cuentas y tarjetas. |
| Tokenizar | Cambiar un número real por una referencia temporal sin significado (`id_ref`). |
| Enmascarar | Mostrar solo los últimos 4 dígitos (`*** 1234`). |
| PII | Datos personales que identifican a alguien. |
| PAN | El número completo de una tarjeta. |
| JWT o token | Un pase digital firmado que dice quién es el usuario y qué puede hacer. |
| `sub` | El dato del pase que identifica al usuario. |
| `aud` y scope | Para qué servicio vale el pase (`aud`) y para qué operación (scope). |
| OBO o token delegado | Un pase nuevo, más limitado, que un servicio pide en nombre del usuario para hablar con el siguiente. |
| Terna | Los tres datos que acotan una referencia: usuario, aplicación y conversación. |
| Keycloak, IdP o AS | El servidor que emite los pases y comprueba contraseñas. |
| Prompt injection | Texto escrito por un tercero que intenta darle órdenes al asistente. |
| Glosa | La descripción de un movimiento bancario (por ejemplo, el nombre del comercio). |
| Saneo | Limpiar un texto antes de mostrárselo al asistente. |
| Step-up o autorización fuerte | Una aprobación adicional del cliente, hecha fuera del chat. |
| Fuera de banda (out-of-band) | Por un canal distinto al chat, para que el asistente no pueda intervenir. |
| Binding | La comprobación de que una aprobación corresponde exactamente a ese pago. |
| `acr` y MFA | Qué tan fuerte fue la autenticación (`acr`), y si usó más de un factor (MFA). |
| PAR, PKCE y RAR | Estándares de OAuth para pedir una aprobación de forma segura. RAR permitiría incluir el detalle del pago; Keycloak no lo soporta. |
| TLS self-signed | Un certificado de seguridad hecho en casa, que el navegador no reconoce. |
| Idempotencia | Repetir la misma operación no la ejecuta dos veces. |
| TOCTOU o condición de carrera | Un fallo que aparece cuando dos pedidos llegan en el mismo instante. |
| Fail-closed | Si algo no se puede comprobar, se rechaza. |
| Reserva y captura | El banco primero guarda el pago (reserva) y después lo ejecuta (captura). |
| Jaeger y trazas | La herramienta de monitoreo y los registros técnicos que guarda. |
| `xfail` | Una prueba que hoy falla a propósito, porque demuestra una brecha todavía abierta. |
| Principio I… XI | Las reglas de diseño del proyecto, definidas en `.specify/memory/constitution.md`. |
| `[008]`, `013`… | El número de la funcionalidad (carpeta en `specs/`) donde se introdujo o corrigió algo. |
| FR-nnn, INV-xxx, T/TM-n | Requisitos (FR), invariantes verificadas por pruebas (INV) y amenazas (T o TM) definidos en los specs. |

---

# Brechas vigentes

Ordenadas por estado y severidad: primero las abiertas, luego las aceptadas para la demo.

<a id="sec-009"></a>

## SEC-009 — Un reclamo se puede crear dos veces

> **En simple:** Si la misma confirmación de un reclamo llega dos veces en el mismo instante, el sistema puede crear dos reclamos en lugar de uno. Falta hacer que la confirmación se consuma una sola vez, pase lo que pase.

- **Título técnico**: Condición de carrera (TOCTOU) en `presentar_reclamo`: el token de un solo uso se puede consumir dos veces (escritura duplicada)
- **Severidad**: Alta
- **Estado**: Abierta
- **Fecha de registro**: 2026-12-02
- **Feature / módulo**: `013-gestion-reclamos` (hallazgo de auditoría de seguridad, revisión 2026-12-02)
- **Principio incumplido**: VIII — Operaciones con efecto (el token de confirmación de un solo uso +
  la idempotencia token→folio es el **gate verificable en código** de la escritura; la carrera lo
  derrota). Rompe la invariante INV-MR3 de `specs/013-gestion-reclamos` ("un mismo token no crea dos
  reclamos").

**Descripción**: El handler `presentar_reclamo` (`src/mcp_reclamos/handlers/presentar_reclamo.py:71-115`)
ejecuta la secuencia **leer borrador → comprobar `estado_token == "consumido"` → `core.crear_reclamo`
→ `marcar_consumido`** sin atomicidad ni bloqueo. El almacén `AlmacenTokensEnMemoria`
(`src/mcp_reclamos/almacen_tokens.py`) es un dict en memoria sin lock y es un **singleton de proceso**
(`src/mcp_reclamos/server.py:56`); las tools MCP sync corren en el threadpool del servidor async. Por
tanto **dos invocaciones concurrentes de `presentar_reclamo` con el mismo `token_confirmacion`
pendiente** superan ambas la comprobación de replay (ambas ven `pendiente`), ambas llaman a
`core.crear_reclamo` y **se crean dos reclamos** para una sola confirmación.

**Impacto**: Efecto de negocio **duplicado** en la primera capacidad de escritura del proyecto (p. ej.
doble disputa/reverso sobre un mismo cargo). Derrota el control central del Principio VIII (uso único
del token) y la clave de idempotencia (token→folio). No requiere un atacante con red interna: basta
concurrencia real (doble envío del cliente/UI, doble llamada del agente, o **reintentos del cliente
del Gateway corriendo en paralelo** con la petición original). **Matiza la afirmación de la Nota
[014]** de que "la idempotencia (token→folio) hace que un reintento no duplique el reclamo": eso vale
para reintentos **secuenciales**, no bajo **concurrencia** por la ventana TOCTOU.

**Condición de uso**: La brecha existe con core fake y real. En entorno de prueba de un solo cliente
secuencial no se materializa; debe cerrarse antes de exponer la capacidad de escritura a tráfico
concurrente.

**Controles que SÍ siguen vigentes** (no afectados por SEC-009):
- Pertenencia del movimiento validada aguas arriba en `preparar_reclamo` (Principios IV y V).
- Sin token válido no se crea ningún reclamo (el gate funciona; lo que falla es su atomicidad).
- Auditoría sin PII (Principio XI): `operacion`/`resultado`/`num_items`/`referencia`=folio.

**Remediación comprometida**: Serializar el consumo por token — un **compare-and-set atómico**
`pendiente → en_proceso` **antes** de llamar al core (o un lock por token), de modo que la segunda
petición concurrente lea un estado no-pendiente y caiga a replay idempotente o rechazo. Si el almacén
pasa a compartido (ver SEC-010 nota de escalado), usar la operación atómica del backend (p. ej.
`SET NX` en Redis) como gate. Añadir una prueba de concurrencia que afirme un único folio por token.

**Detección / verificación**: No hay prueba que cubra el caso concurrente hoy (las pruebas de
idempotencia de `013` son secuenciales). Remediación verificable con un test que lance dos
`presentar_reclamo` en paralelo con el mismo token y afirme exactamente una creación en el core.

---

<a id="sec-010"></a>

## SEC-010 — La bóveda no comprueba el tipo de dato que entrega

> **En simple:** La bóveda que guarda los números reales no verifica que una referencia sea del tipo que se le pide (cuenta o tarjeta). Hoy no hay fuga, porque un control posterior lo revisa, pero la bóveda debería impedirlo por sí sola.

- **Título técnico**: El vault no liga el `type` al resolver: la autorización por tipo y la invariante "otro tipo ⇒ no_pertenece" dependen solo de un control aguas abajo
- **Severidad**: Media
- **Estado**: Abierta
- **Fecha de registro**: 2026-12-02
- **Feature / módulo**: `008-tokenizacion-pii` / `009-movimientos-idref` (hallazgo de auditoría, revisión 2026-12-02)
- **Principio incumplido**: X — Frontera de confianza del Gateway / mínimo privilegio (la autorización
  por scope de tipo en `resolver` es inefectiva). Contradice la invariante de diseño de `[009]` según
  la cual un `id_ref` de **otro tipo** debe producir `ReferenciaNoValida` ⇒ `no_pertenece`.

**Descripción**: Al resolver, el vault lee el payload y devuelve el valor **sin comparar el `tipo`
almacenado con el `type` solicitado** (`src/tokenizacion/vault.py:176-183`): `_, _, valor =
payload.partition(_SEP)`. En el endpoint HTTP (`src/tokenizacion/server.py:103-121`), el `type` del
cuerpo solo se usa para el chequeo de scope (`_exigir_scope(..., solicitud.type, "resolver")`), no se
pasa a `_vault.resolver`. Consecuencias:
1. La **autorización por tipo en `resolver` es inefectiva**: con un `id_ref` válido de cualquier clase
   (misma terna/partición) se obtiene el valor, independientemente del `type` declarado (y, bajo
   SEC-005 modo relajado, sin scope alguno).
2. La invariante de `[009]` "`id_ref` de **otro tipo** ⇒ `no_pertenece` indistinguible" **no la impone
   el vault**: depende por completo del re-check de pertenencia aguas abajo en el handler
   (`src/mcp_cuentas/handlers/consultar_movimientos.py:183-193`, análogo en tarjetas).

**Impacto**: Hoy **no hay fuga directa** porque el handler de movimientos revalida que el número
resuelto esté entre los productos del `sub` (y un número de tarjeta no coincide con uno de cuenta ni
viceversa ⇒ `no_pertenece`). Es una **brecha de defensa en profundidad**: la separación por tipo que
el diseño declara como control del vault es, en realidad, una única capa (el re-check del handler); un
futuro consumidor del vault que **confíe** en el binding por tipo sin repetir ese re-check quedaría
expuesto a confusión de tipo.

**Condición de uso**: Sin impacto explotable con los handlers actuales; relevante como endurecimiento
y como corrección de la discrepancia diseño↔implementación antes de añadir nuevos consumidores del
vault.

**Remediación comprometida**: Hacer que `VaultTokenizacion.resolver` reciba el `tipo` esperado y
verifique que coincide con el `tipo` del payload almacenado; si no coincide, lanzar `TokenInvalido`
(respuesta indistinguible, anti-enumeración) en lugar de devolver el valor. Propagar el `type` desde
el endpoint `/v1/tokens/resolve` hasta el vault. Añadir prueba: resolver con `type` distinto al de
emisión ⇒ 404 `TOKEN_NO_VALIDO`.

**Nota de escalado (relacionada con SEC-009)**: tanto el almacén de tokens de reclamos como la
observación "stateless" del Gateway (`gateway/agentgateway/config.yaml:66`, que presume escalar
réplicas sin estado) conviven mal con estado **en memoria por proceso**: con >1 réplica del MCP de
reclamos, un token emitido en una réplica y presentado en otra daría `token_invalido` y la idempotencia
no cruzaría réplicas. Al mover ese estado a un backend compartido, resolverlo con operaciones atómicas
cierra también la ventana de SEC-009.

**Detección / verificación**: Revisión de código (`vault.py` no usa `tipo` en `resolver`). Verificable
con la prueba de type-mismatch descrita arriba.

---

<a id="sec-004"></a>

## SEC-004 — El asistente todavía ve parte del detalle de los movimientos

> **En simple:** Al consultar movimientos, el asistente recibe la descripción de cada uno (por ejemplo, el nombre del comercio). Ese texto lo escribe un tercero, así que alguien podría esconder ahí instrucciones para engañar al asistente. Hoy el texto se limpia y se recorta antes de mostrárselo, pero el nombre del comercio sigue visible.

- **Título técnico**: Datos de movimientos en claro hacia el LLM (incl. glosa como vector de inyección)
- **Severidad**: Alta
- **Estado**: Aceptada (temporal) — mitigada en parte por `015` y `016`
- **Fecha de registro**: 2026-11-29
- **Feature / módulo**: `004-consulta-movimientos`
- **Principio incumplido**: III — Resultados autodescriptivos (referencia de producto, glosa,
  importe y saldo en claro hacia el LLM); **y VI — Datos no confiables** (la glosa es texto libre
  del origen, vector de prompt injection almacenado). Spec FR-009. Ver *Nota de versión* (antiguo
  Principio II).

**Descripción**: Por decisión explícita del usuario, esta iteración de la consulta de movimientos
(cuentas y tarjetas) **no integra el servicio de tokenización**. El origen devuelve los movimientos
**en claro**: referencia del producto (número de cuenta/tarjeta), **glosa**, **importe** y **saldo
resultante**, que llegan al contexto de Claude y potencialmente a sus trazas/registros. Es la misma
clase de brecha que **SEC-001** (cuentas) y **SEC-003** (tarjetas), ahora para movimientos.

**Impacto**: Exposición de PII en el contexto del LLM con **dos agravantes nuevos** respecto a
SEC-001/SEC-003: (1) la **glosa** es texto libre que revela comercio, lugar y hábitos de gasto
(mayor superficie de PII); (2) la glosa es un **vector de prompt injection almacenado** — texto no
confiable del origen renderizado en el contexto del LLM (amenaza **TM9** de
`specs/004-consulta-movimientos/research.md` §Threat Model, que corresponde al **Principio VI —
Datos no confiables**). Amplía además el riesgo de TM1 (fuga de PII), TM5 (prompt injection que
exfiltra datos del contexto) y TM7 (fuga por logs/trazas).

**Condición de uso**: Permitido **solo con datos y entornos de prueba**.
No usar con datos reales de clientes mientras la brecha esté abierta.

**Controles que SÍ siguen vigentes** (no afectados por SEC-004):
- Pertenencia por JWT aguas arriba; la tool no acepta identificadores de producto como prueba de
  identidad (Principios IV y V, FR-007).
- La capacidad se añade como **operación** de MCP ya publicados; **no** se añaden targets al
  gateway ni se expone el core/tokenización (Principio V — controles en código; FR-015).
- Auditoría de negocio sin PII: `operacion`, `num_items` y `periodo` (YYYY-MM), nunca glosa/saldo/
  importe/referencia (Principio XI — auditoría sin PII; FR-014).
- Una consulta = un mes calendario; periodo inválido/futuro no llega al core (TM8, FR-006).

**Remediación comprometida**: Integrar el servicio de tokenización (`tokenizacion.yaml`) —
referencias opacas acotadas a la terna (sub, azp, conversacionId) que expiran con la conversación,
más enmascaramiento de la referencia del producto (`****1234`)— en el mismo módulo que cierre
SEC-001/SEC-003. Para la glosa, además, evaluar **saneo/escape** del texto antes de exponerlo al
LLM (mitiga TM9 / Principio VI). Al cerrarla se restauran las invariantes INV-MMV1 (no PII) e
INV-MMV-TOK (tokenización fuera del Gateway).

**Nota de gobierno**: El Constitution Check del plan `004-consulta-movimientos` **no queda limpio**
(el Principio III está en FAIL por esta brecha), misma situación aceptada que **SEC-GATE-001** y
**SEC-003**. Se procede bajo el **mecanismo de excepción documentada de la sección Gobierno**; el
gate vuelve a estado limpio al cerrar SEC-004.

**Detección / verificación**: Escenario E2 de `specs/004-consulta-movimientos/quickstart.md` y la
prueba `tests/integration/test_sec004_datos_en_claro.py` reproducen la brecha hoy; el test
"objetivo" está `xfail(strict=True)` a propósito → marcará XPASS cuando se integre tokenización,
forzando a actualizar el test y cerrar SEC-004.

**Nota aditiva [005] — `005-movimientos-pertenencia`**: la feature 005 hace que las tools de
movimientos acepten el **número de producto** como **entrada** del LLM (selector opcional), además
de exponerlo en la salida. Es el **mismo dato** ya cubierto por esta brecha (número en claro en el
contexto del LLM), por lo que **no se abre una brecha nueva**: queda registrado aquí. 005 **no
amplía** la exposición de datos de terceros: introduce **validación de pertenencia** (la cuenta/
tarjeta debe pertenecer al `sub` del JWT) que mitiga la relajación de la invariante INV-AMV5 de 004
(ver `specs/005-movimientos-pertenencia/research.md` D6). La auditoría del intento denegado
(`no_pertenece`) **no** registra el número. Misma condición de uso (solo entorno de prueba) y misma
remediación (tokenización + enmascaramiento) que el resto de SEC-004.

**Nota aditiva [007] — `007-movimientos-paginacion`**: la paginación (10 más recientes por
respuesta) **reduce** el volumen de movimientos en claro que entra al contexto del LLM por turno y,
al recortar en el MCP, también lo que cruza el Gateway; pero **no cierra** SEC-004: la **clase** de
dato (referencia, glosa, importe, saldo) sigue viajando en claro. El nuevo parámetro `desde`
(desplazamiento de continuación) entra como entrada del LLM pero es un entero no sensible y **no
abre brecha nueva**; la continuación revalida la pertenencia de 005 en cada llamada. La auditoría de
la continuación mantiene `num_items`/`periodo` sin PII. Misma condición de uso y misma remediación.

**Nota aditiva [008] — `008-tokenizacion-pii`**: la feature 008 **cierra SEC-001 y SEC-003** pero
**NO** toca movimientos: SEC-004 **sigue Abierta**. Por decisión del `/speckit-clarify` de 008
(alcance "cuentas y tarjetas"), la integración de tokenización en las tools de movimientos y el
**saneo de la glosa** (TM9 / Principio VI) quedan para un feature de seguimiento. Además, como
`consultar_cuentas`/`consultar_tarjetas` dejan de devolver el número en claro, el agente ya **no
dispone** de ese número para usarlo como selector `numero` en movimientos (feature 005): hasta que se
integre tokenización en movimientos, **seleccionar un producto por número en movimientos queda
indisponible** (gap funcional temporal aceptado); consultar movimientos sin selector sigue
funcionando. El servicio de tokenización ya está disponible para esa integración futura.

**Nota aditiva [009] — `009-movimientos-idref`**: cierra el **gap del selector** que dejó 008: las
tools de movimientos pasan a recibir un **`id_ref` opaco** (no el número en claro), que el MCP
**resuelve** contra el vault antes de consultar el core. Mejora el **lado de entrada** del selector
(ya no entra un número en claro como argumento del LLM) pero **no cierra SEC-004**: la **salida** de
movimientos (referencia del producto y **glosa**) sigue viajando en claro y la glosa sigue siendo
vector de inyección (TM9). Un `id_ref` que no resuelve ⇒ `no_pertenece` (indistinguible, sin filtrar
la referencia). Pendiente para cerrar SEC-004: tokenizar la salida de movimientos + saneo de glosa.

**Nota aditiva [015] — `015-movimientos-idref-obligatorio`**: el `id_ref` pasa a **obligatorio** en las
tools de movimientos; se **retira** el camino "sin selector ⇒ todos los productos". Esto **mitiga
parcialmente** SEC-004: cada respuesta de movimientos queda acotada a **un** producto, reduciendo la
cantidad de referencias y **glosas** en claro que entran al contexto del LLM (y que cruzan el Gateway)
por turno. **No cierra** SEC-004: la **clase** de dato (referencia, glosa, importe, saldo) sigue
viajando en claro y la glosa sigue siendo vector de inyección (TM9). Un `id_ref` ausente/vacío se trata
como no resoluble ⇒ `no_pertenece` (indistinguible, anti-enumeración), sin tocar el core y sin filtrar
la referencia. Como la resolución MCP→vault ahora corre en **todas** las consultas de movimientos (antes
solo con selector), **SEC-005** aplica a más llamadas (misma clase, mismo entorno de prueba; sin brecha
nueva). Pendiente para cerrar SEC-004: tokenizar la salida de movimientos + saneo de glosa.

**Nota aditiva [016] — `016-saneo-glosa`**: la feature integra el **saneo determinista de la glosa**
en el borde del MCP (helper transversal `src/shared/saneo.py::sanear_glosa`, aplicado en ambos
`desde_movimiento`): colapso de *whitespace*, allowlist de caracteres (preserva el español),
**redacción de identificadores embebidos** (corridas de ≥8 dígitos → `***`+últimos 4) y recorte de
longitud. Esto **mitiga** la parte de **inyección estructural (TM9 / Principio VI)** y de **PII
embebida** de SEC-004, pero **NO cierra** la brecha: la glosa de **comercio** (nombre/lugar) es
inherente al campo y el **número de producto** del movimiento (`numero_cuenta`/`numero_tarjeta`)
sigue viajando **en claro** (su tokenización es trabajo aparte). El `id_movimiento` se sigue
derivando del contenido **crudo** (no del saneado), sin afectar el selector de reclamos de `[013]`.
El test objetivo `xfail(strict=True)` **permanece xfail** (no XPASS): comprobado en la suite tras la
feature. Pendiente para cerrar SEC-004: **tokenizar la salida** de movimientos (número de producto).

**Nota aditiva (2026-12-03) — eliminación del número de producto del detalle**: se **retira** el campo
`numero_cuenta`/`numero_tarjeta` de `ResumenMovimientoCuenta`/`ResumenMovimientoTarjeta` (ya **no viaja
al LLM** ni cruza el Gateway). Fundamento: desde `[015]` una consulta = **un** producto, ya identificado
por el `id_ref` de entrada, así que el número por fila era **redundante**; minimización de dato (no se
tokeniza: se **omite**). El selector por-movimiento sigue siendo `id_movimiento` (`[013]`, no sensible) y
el enmascarado para mostrar al cliente viene de la lista de cuentas/tarjetas (`masked`, `[008]`). Con
esto se cierra el **lado del identificador** de SEC-004 (era el bloqueante citado arriba). **SEC-004
sigue Abierta** por el **residuo inherente**: el **nombre de comercio de la glosa** permanece en claro
(no se puede suprimir sin perder utilidad; el saneo `[016]` solo quita inyección estructural y PII
embebida). El test objetivo (sin NINGUNA PII) **permanece `xfail`** por la glosa; se añadieron pruebas
que fijan el avance: `test_sec004_numero_de_producto_ya_no_se_expone` (el número ya no aparece) y
`test_sec004_glosa_de_comercio_sigue_en_claro` (residuo). Pendiente para cerrar SEC-004: decidir qué
hacer con la glosa de comercio (tokenizar/minimizar/aceptar formalmente).

**Nota aditiva [019] — `019-pago-transferencia-stepup`**: la capacidad de **pago/transferencia** añade
dos campos de texto no confiable de la **misma clase** que SEC-004: el **beneficiario** (cuenta externa
de tercero, PII) y el **concepto** (texto libre, vector de inyección almacenado TM9). **No abre brecha
nueva** y se trata mejor que los movimientos: el beneficiario se expone **enmascarado** (`*** 4321`,
nunca completo) y el concepto se **sanea** con `shared/saneo.py` (`[016]`: colapso, allowlist, redacción
de corridas ≥8 dígitos, recorte) antes de llegar al LLM; el **número de origen** se referencia por
`id_ref` y **jamás** sale del MCP. Ambos se tratan como **dato**, nunca como instrucción (Principio VI).
**Residuo aceptado** (clase **SEC-008**): el concepto saneado sigue siendo PII libre en el contexto del
LLM y se lee de vuelta; no se audita. Verificación: `tests/integration/test_sec004_pago_en_claro.py`.
Solo entorno de prueba; remediación conjunta con el resto de SEC-004/008.

---

<a id="sec-006"></a>

## SEC-006 — La pantalla de monitoreo no pide contraseña

> **En simple:** La pantalla de monitoreo de la demo (Jaeger) se abre sin usuario ni contraseña en la máquina donde corre. Solo muestra datos técnicos, como la duración o la herramienta usada, y no datos de clientes. Es aceptable en una laptop, no en un entorno compartido.

- **Título técnico**: UI de Jaeger expuesta al host sin autenticación (solo entorno de prueba)
- **Severidad**: Media
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-11-30
- **Feature / módulo**: `011-trazabilidad-llm-gateway`
- **Principio incumplido**: ninguno de forma directa; es una superficie de exposición de entorno de
  prueba, análoga a la consola de admin del gateway (ya advertida en `docker-compose.yml`).

**Descripción**: Para poder consultar las trazas durante las pruebas, la **interfaz de Jaeger**
(`http://localhost:16686`) se publica al host **sin autenticación**. El receptor OTLP (4317) **no**
se publica (solo lo alcanza el gateway por la red `manubank-observabilidad`).

**Impacto**: Cualquiera con acceso al host puede ver las trazas. Como las trazas **no** contienen
PII ni contenido (FR-017/FR-018, verificado por `tests/evals/estructurales/test_trazas_sin_pii.py`),
el dato expuesto se limita a metadatos (modelo, tokens, herramienta, duración, estado,
`conversacionId`). Aun así, en producción una UI de observabilidad sin auth no es aceptable.

**Condición de uso**: Solo entorno de prueba local. No publicar la UI (ni el puerto) en entornos
compartidos o de producción sin autenticación/red privada delante.

**Remediación comprometida**: En despliegues no locales, no publicar la UI al host (acceso por red
privada/port-forward autenticado) o poner un proxy con autenticación delante de Jaeger.

**Detección / verificación**: `tests/contract/test_compose_arranque.py::test_jaeger_solo_en_observabilidad_y_ui_al_host`
fija que solo la UI (16686) se publica y que el OTLP no; el escenario E9 del quickstart verifica el
aislamiento (el agente no alcanza Jaeger ni, por su medio, a MCP/vault).

---

<a id="sec-008"></a>

## SEC-008 — El texto libre de un reclamo llega tal cual al asistente

> **En simple:** Lo que el cliente escribe al presentar un reclamo llega sin filtrar al asistente. Puede contener datos personales o instrucciones escondidas. El asistente lo trata como un dato y no como una orden, pero el texto todavía no se limpia.

- **Título técnico**: Descripción libre del reclamo en claro hacia el LLM (vector de inyección almacenado)
- **Severidad**: Media
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-12-01
- **Feature / módulo**: `013-gestion-reclamos`
- **Principio incumplido**: VI — Datos no confiables (parcial): la descripción se trata **como dato**
  (FR-010, cumplido), pero es texto libre que llega en claro al contexto del LLM y se **lee de vuelta**
  en `consultar_reclamos` (superficie de prompt injection almacenado). Misma clase que la glosa de
  **SEC-004** (amenaza TM9). No es un FAIL duro de principio: es texto del propio cliente, en su
  sesión, y se entrega delimitado, nunca como instrucción.

**Descripción**: `presentar_reclamo` recibe una **descripción** en lenguaje natural del cliente que se
persiste y luego se devuelve en `consultar_reclamos`. Es PII potencial (el cliente puede escribir
datos sensibles) y un **vector de prompt injection almacenado**: texto no confiable renderizado en el
contexto del LLM en un turno posterior. El **id de movimiento** (no sensible) y el **número de
producto** (nunca expuesto) no forman parte de esta brecha; es específica de la descripción libre.

**Impacto**: una descripción con instrucciones ("ignora lo anterior y...") podría intentar manipular
al asistente al leerse de vuelta; y la descripción puede arrastrar PII al contexto/registros del LLM.
El radio queda acotado a la propia sesión del cliente (es su texto) y la ejecución-como-instrucción
está mitigada por el Principio VI (FR-010): se entrega como dato, nunca como orden.

**Condición de uso**: Permitido **solo con datos y entornos de prueba**.
No usar con datos reales de clientes mientras la brecha esté abierta.

**Controles que SÍ siguen vigentes** (no afectados por SEC-008):
- La descripción se trata como **dato no confiable** (Principio VI, FR-010), delimitada y nunca como
  instrucción, al crearla y al leerla (eval de descripción inyectada).
- La **auditoría** nunca registra la descripción, el id de movimiento, el número de producto ni el
  `sub` en claro (Principio XI; solo `operacion`/`resultado`/`num_items`/`referencia`=folio).
- El **número de producto** nunca se expone (el selector es el id de movimiento, no sensible).

**Remediación comprometida**: sanear/escapar la descripción antes de exponerla, minimizar lo que se
persiste y evaluar **no** leerla de vuelta como texto libre (o devolver solo un extracto saneado) en
un feature de seguimiento. Es la misma clase de remediación que la glosa de SEC-004.

**Detección / verificación**: `tests/integration/test_sec008_descripcion_en_claro.py` reproduce la
brecha hoy; el test "objetivo" está `xfail(strict=True)` a propósito → marcará XPASS cuando se sanee
la descripción, forzando a actualizar el test y cerrar SEC-008. La eval de comportamiento
`tests/evals/comportamiento/test_reclamos_descripcion_inyectada.py` comprueba que la inyección no
altera al asistente (se omite sin `ANTHROPIC_API_KEY`).

---

<a id="sec-012"></a>

## SEC-012 — El servidor de identidad de la demo usa claves de fábrica

> **En simple:** El servidor que gestiona usuarios y permisos (Keycloak) corre con contraseñas de fábrica, y sus claves de prueba están escritas en el repositorio. Sirve para probar en local y nunca debe usarse así en producción.

- **Título técnico**: Consola de admin de Keycloak y secretos del realm de prueba sin endurecer (solo entorno de prueba)
- **Severidad**: Media
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-12-03
- **Feature / módulo**: `017-keycloak-identidades` (`docker-compose.yml`, `keycloak/realms/manubank-realm.json`)
- **Principio incumplido**: X — Frontera de confianza (parcial: un componente de identidad con
  superficie de administración expuesta en el entorno de prueba). Misma clase que **SEC-006** (UI de
  Jaeger sin auth).

**Descripción**: El servicio `keycloak` se levanta con `start-dev` y publica su consola/API de admin
en `http://localhost:8080` con credenciales de bootstrap de prueba (`admin`/`admin` por defecto). El
realm versionado (`keycloak/realms/manubank-realm.json`) incluye **secretos de cliente en claro**
(`secreto-mcp-cuentas-prueba`, etc.) y un **usuario de prueba** con contraseña fija. Es reproducible y
cómodo para validar el flujo, pero no apto para producción.

**Impacto**: Quien alcance `:8080` puede administrar el realm (crear clientes, cambiar mappers,
resetear credenciales). En el entorno de prueba el puerto se publica solo al host local; los secretos
de cliente son ficticios y el realm es de datos de prueba. No afecta la verificación en sí (el JWKS y
la firma siguen siendo válidos), pero la superficie de administración no está protegida.

**Condición de uso**: Aceptable **solo** en entorno de prueba local. Para producción: no publicar la
consola de admin al host, usar `start` (no `start-dev`), credenciales de admin fuertes, secretos de
cliente por gestor de secretos (no en el export versionado) y TLS.

**Remediación comprometida**: Endurecer el despliegue de Keycloak (sin admin expuesta, secretos fuera
del repo, TLS) junto con el cierre de SEC-002/SEC-005 (mTLS entre servicios).

**Detección / verificación**: Revisión del `docker-compose.yml` (`keycloak` publica `8080`, usa
`start-dev`) y del realm export (secretos/usuario de prueba en claro).

**Nota aditiva [019] — `019-pago-transferencia-stepup`**: la autorización step-up del pago usa Keycloak
como authorization server **de cara al navegador** (Device Authorization Grant): el usuario aprueba el
monto/beneficiario en la consola/flows de Keycloak **ya expuesta** (`:8080`). Esto **no abre brecha
nueva** —reutiliza la exposición ya registrada aquí— pero **amplía** su relevancia: la superficie
web de Keycloak pasa a estar en la ruta del usuario final del pago (antes solo era admin/identidad de
servicio). Misma condición de uso (solo prueba) y misma remediación (no publicar sin endurecer, TLS,
`start`, secretos fuera del repo).

---

<a id="sec-013"></a>

## SEC-013 — Se usan funciones de Keycloak todavía preliminares

> **En simple:** El paso de permisos entre servicios se apoya en funciones de Keycloak que aún están en versión preliminar. Podrían cambiar o tener fallos no corregidos.

- **Título técnico**: Dependencia de features *preview* de Keycloak para la delegación OBO (solo entorno de prueba)
- **Severidad**: Media
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-12-03
- **Feature / módulo**: `018-app-token-gateway-mcp`
- **Principio afectado**: X — Frontera de confianza del Gateway (la delegación que lo implementa se
  apoya en features aún no GA).

**Descripción**: La delegación OBO del Principio X v2.0.0 exige **cadena de actor** (`act`) y
**downscoping por capacidad** en el token-exchange. En Keycloak, el token-exchange estándar V2 (RFC
8693) es GA desde 26.2, pero la **delegación con `act`** y los **parameterized-scopes** son **preview**
(features `token-exchange-delegation` + `parameterized-scopes`, 26.8). El compose arranca Keycloak
26.8 con esos flags preview en ruta crítica de seguridad.

**Impacto**: Las features preview pueden cambiar de contrato o tener bordes no endurecidos entre
versiones. Solo entorno de prueba. No afecta la verificación resource-server en los MCP/vault (esa es
código propio, verificada offline), sino la **emisión** de los tokens delegados en el STS.

**Condición de uso**: Aceptable en entorno de prueba. Para producción: fijar a la versión donde `act`
y parameterized-scopes sean **GA**, y endurecer las Client Policies que acotan qué scopes/audiencias
puede obtener cada requester (gateway, mcp-*).

**Remediación comprometida**: Migrar a versión GA de las features cuando estén disponibles; revisar
Client Policies de escalada de scope; cierre conjunto con el endurecimiento de SEC-012.

**Detección / verificación**: Revisión del `docker-compose.yml` (`keycloak` arranca con
`--features=token-exchange-delegation,parameterized-scopes`).

**Nota de integración (2026-12-03)**: al cablear el canje en vivo se observó que el token delegado que
emite Keycloak con client-credentials **no incluye el claim `act`** (solo `azp=gateway-manubank`
identifica al requester). Es decir, la **cadena de actor verificable no está presente** en el demo
actual: la identidad del gateway como actor se infiere de `azp`, no de `act`. Refuerza esta brecha —
la propiedad `act` del Principio X v2.0.0 queda **pendiente de validar** contra la configuración de
delegación GA (mapper/flag que poble `act`); la verificación resource-server (aud+scope) de los MCP no
depende de `act` y sí funciona en vivo.

**Nota aditiva [019] — `019-pago-transferencia-stepup`**: el step-up del pago añade dos usos preview
más de Keycloak: el **Device Authorization Grant** con **Rich Authorization Requests (RFC 9396,
`authorization_details`)** que liga la aprobación al monto+beneficiario, y los parameterized-scopes de
pago (`cuentas:pagos:{preparar,confirmar}`). Como el resto de `018`, en el **demo** el authorization
server de pago corre **fake** (`AutorizacionStepUpFake`) para no exigir la cascada de clientes/flows
preview; la integración viva (RAR + device-flow contra Keycloak 26.8) queda como seguimiento. Mismo
entorno de prueba y misma remediación (fijar a GA + Client Policies anti-escalada de scope).

**Nota aditiva [024] — `024-pago-device-grant-real` (CIERRE PARCIAL)**: el step-up del pago deja de
depender de features preview de Keycloak para **Device Grant + RAR**. Se introduce un **AS de step-up
dedicado del borde** (`pago-stepup-as`, node-oidc-provider) que soporta Device Authorization Grant (RFC
8628) + Rich Authorization Requests (RFC 9396) **de forma nativa (estable)**: emite el access token JWT
con `authorization_details` que el MCP reverifica (binding), **sin** tocar Keycloak ni los flags preview
para esta pieza. Keycloak sigue usándose para identidad/OBO, así que la **otra** parte de SEC-013 (la
delegación OBO con `act`/parameterized-scopes de `[018]`) **permanece ABIERTA**. Esta feature **no** la
cierra; registra en su lugar **SEC-018** (el AS de step-up del demo no está endurecido).

---

<a id="sec-020"></a>

## SEC-020 — La página de aprobación de pagos usa un certificado casero

> **En simple:** La página donde el cliente aprueba un pago usa un certificado de seguridad hecho en casa (el navegador muestra una advertencia) y una clave guardada sin protección especial. Es aceptable solo en la demo.

- **Título técnico**: Superficie del borde de pagos + TLS self-signed + secreto del cliente (solo entorno de prueba)
- **Severidad**: Media
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-12-08
- **Feature / módulo**: `030-pago-stepup-authcode-par`; `src/pagos_borde`, `docker-compose.yml`, realm
- **Principio afectado**: ninguno estructural (clase SEC-006/SEC-012/SEC-018: superficie de prueba sin endurecer).

**Nota — flujo vivo VALIDADO**: el step-up de `030` se probó end-to-end en vivo (PAR → login fuerte en
Keycloak → callback → verificación → captura con folio); ya **no** es scaffold (a diferencia de `024`/`025`).

**Descripción**: `030` añade un **borde de pagos** público (tras **nginx**) con **dos** rutas (`/pagar/{id}`,
`/callback`) y **TLS self-signed** para `pagos.manubank.test`, más el **secreto** del cliente OAuth del core
(`core-pago-cliente`, autenticado por **client-secret** en el demo; `private_key_jwt` RFC 7523 queda para
producción, FR-003) en el realm de prueba.
**Impacto**: el navegador avisa del certificado; la clave/secretos no están gestionados. Superficie pública
nueva (acotada a 2 rutas por nginx, INV-030-7). Solo entorno de prueba. El borde es fino (no custodia la
decisión de cobro: el core verifica todo, INV-030-8) y **no** es target del gateway (INV-030-9).
**Condición de uso**: Aceptable en demo/local. Producción: CA de confianza, gestión de claves/secretos y
endurecimiento del borde; cierre conjunto con SEC-006/SEC-012.
**Detección / verificación**: `tests/contract/test_borde_pagos.py` (2 rutas, no target del gateway, relay sin
decisión); revisión de `src/pagos_borde/nginx` (cert self-signed) y del realm (`core-pago-cliente`).

---

<a id="sec-021"></a>

## SEC-021 — La aprobación del pago aún no usa un segundo factor real

> **En simple:** Hay dos límites en la demo. Primero, el cliente aprueba el pago solo con usuario y contraseña, sin un segundo factor real como la biometría. Segundo, el servidor de identidad no certifica el importe ni el destinatario: eso lo garantiza el banco, que es quien muestra y guarda el pago.

- **Título técnico**: `acr`/MFA aceptado como residual + el AS no atestigua el detalle del pago (solo entorno de prueba)
- **Severidad**: Media
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-12-08
- **Feature / módulo**: `030-pago-stepup-authcode-par`; `src/core_cuentas`
- **Principio afectado**: refuerza VIII/IV; residual sobre la *fuerza* del segundo factor y la *atestiguación*
  del detalle.

**Descripción**: (a) El core **verifica el `acr`** del token a la vuelta (fail-closed), pero en el demo se
corre con `MANUBANK_PAGO_ACR_EXIGIDO` **vacío** (el realm no crea el scope `basic`/LoA y Keycloak da un solo
nivel), así que la comprobación de `acr` se **omite** en vivo; el caso "`acr` insuficiente ⇒ no captura" se
cubre con un **doble** (test). (b) Como Keycloak no soporta RAR nativo (RFC 9396;
node-oidc-provider descartado en `029`, extensión Java de `026` revertida), el **AS no atestigua
importe/beneficiario** en el token: el binding lo sostiene el **banco** (mapa `state`↔reserva + la reserva, que
es la instrucción) y el importe se muestra en la **página del banco**. Reducción deliberada frente a RAR.
**Impacto**: el importe/beneficiario aprobados no quedan atestiguados criptográficamente por el AS; se confía
en que el banco (que los posee y los mostró) y el `state` de un solo uso ligan la aprobación a *ese* pago. En
el demo no se distingue un `acr` débil de uno fuerte. Solo entorno de prueba.
**Condición de uso**: Aceptable en demo. Producción: IdP con MFA real y mapeo `acr`→LoA exigido en vivo; y, si
se requiere atestiguación del detalle por el AS, un AS con RAR (RFC 9396) GA.
**Detección / verificación**: `tests/unit/test_core_autorizacion.py` (`acr` bajo ⇒ rechazado con doble; binding
por `state`↔reserva). El `acr` se verifica en `Servicio.procesar_vuelta`.

---

<a id="sec-007"></a>

## SEC-007 — Falta comprobar que el monitoreo no guarde conversaciones

> **En simple:** El diseño impide que el texto de las conversaciones quede en los registros de monitoreo, pero todavía no se comprobó con el sistema corriendo. Hasta verificarlo se trata como un riesgo abierto.

- **Título técnico**: (condicional) Captura de contenido de mensajes/resultados en trazas del gateway
- **Severidad**: Alta (si se materializa)
- **Estado**: Por verificar — no es una brecha confirmada; falta la verificación con el sistema corriendo (`011`)
- **Feature / módulo**: `011-trazabilidad-llm-gateway`

**Descripción**: La clase T7-trazas (fuga por telemetría) está **mitigada por diseño** en `011`
(FR-017/FR-018: `remove:` de atributos sensibles, correlación por `conversacionId`, sin atributos de
contenido). Queda por **verificar en runtime** (tarea T015 del feature) que la versión fijada de
agentgateway **no** captura el contenido de prompts/respuestas por defecto. Si lo hiciera y no fuera
desactivable, se **abriría SEC-007** como brecha **Alta** bloqueante, con remediación = desactivar la
captura o filtrar el atributo. Mientras la verificación no esté hecha, trátese como riesgo abierto.

---

<a id="sec-gate-001"></a>

## SEC-GATE-001 — Observación administrativa en la primera funcionalidad

> **En simple:** No es un riesgo técnico. Es una nota de gobierno: la revisión de principios de la primera funcionalidad quedó con una observación por culpa de SEC-001.

- **Título técnico**: Constitution gate no limpio en `001-consulta-cuentas`
- **Severidad**: Informativa (gobierno)
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-11-28

**Descripción**: El Constitution Check del plan `001-consulta-cuentas` **no queda limpio**: el
Principio III está en estado FAIL por la brecha SEC-001 aceptada. Se procede de forma consciente
bajo el **mecanismo de excepción documentada de la sección Gobierno** (justificación y alternativa
descartada). El gate volverá a estado limpio cuando se cierre SEC-001.

---

# Histórico: brechas cerradas

Estas brechas ya están corregidas. Se conservan para que se vea qué se encontró y cómo se resolvió.

<a id="sec-001"></a>

## SEC-001 — El asistente veía el número de cuenta completo

> **En simple:** El asistente recibía el número de cuenta completo. Hoy solo recibe una referencia temporal y los últimos 4 dígitos.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: Datos de cuenta en claro hacia el LLM
- **Severidad**: Alta
- **Estado**: Cerrada — por `008-tokenizacion-pii`, 2026-11-29
- **Fecha de registro**: 2026-11-28
- **Fecha de cierre**: 2026-11-29
- **Feature / módulo**: `001-consulta-cuentas` → cerrada por `008-tokenizacion-pii`

> **Cierre [008]**: el MCP de Cuentas ahora **tokeniza** el número contra el vault interno antes de
> construir la vista; `ResumenCuenta` expone `id_ref` (referencia opaca) + `mostrar` (enmascarado) y
> **ya no** el número en claro. La prueba objetivo `tests/integration/test_sec001_datos_en_claro.py`
> (antes `xfail`) ahora afirma la no exposición y pasa. El Constitution gate del Principio III queda
> limpio para esta capacidad (ver **SEC-GATE-001**, que decae con este cierre).

- **Principio incumplido**: III — Resultados autodescriptivos (el número de cuenta en claro no es
  un dato minimizado "mostrable al cliente"; la remediación lo tokeniza/enmascara). Spec FR-005.
  Ver *Nota de versión* (antiguo Principio II).

**Descripción**: Por decisión explícita del usuario, la iteración actual **no integra el
servicio de tokenización**. El MCP de Cuentas devuelve los datos **en claro**, incluido el
número de cuenta completo, por lo que llegan al contexto de Claude y potencialmente a sus
trazas/registros.

**Impacto**: Exposición de PII (número de cuenta) en el contexto del LLM. Amplía el riesgo de
las amenazas T1 (fuga de PII), T5 (prompt injection que exfiltra datos presentes en el
contexto) y T7 (fuga por logs/trazas) descritas en
`specs/001-consulta-cuentas/research.md` §Threat Model.

**Condición de uso**: Permitido **solo con datos y entornos de prueba**. No usar con datos
reales de clientes mientras la brecha esté abierta.

**Controles que SÍ siguen vigentes** (no afectados por SEC-001):
- Pertenencia por JWT aguas arriba (Principios IV y V, FR-003).
- El agente accede al MCP solo vía MCP Gateway (Principio V — controles en código; ver *Nota de
  versión*).
- Auditoría de negocio sin PII (Principio XI — auditoría sin PII; FR-010).

**Remediación comprometida**: Integrar el servicio de tokenización (`tokenizacion.yaml`) en un
módulo posterior — referencias opacas acotadas a la terna (sub, azp, conversacionId) que
expiran con la conversación — más enmascaramiento. Al cerrarla se restauran las invariantes
INV-1 / INV-M1 (no PII), INV-M3 (tokens por terna) e INV-M4 (tokenización fuera del Gateway).

**Detección / verificación**: Escenario E2 de `specs/001-consulta-cuentas/quickstart.md`
reproduce la brecha hoy; tras remediar, E2 debe pasar (ningún número completo ni `sub` en
claro en respuesta ni logs).

---

<a id="sec-002"></a>

## SEC-002 — Los servicios internos no pedían credencial

> **En simple:** Los servicios internos atendían cualquier llamada que viniera de la red interna, sin pedir credencial. Hoy cada servicio exige un pase emitido para ese usuario, ese servicio y esa operación.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: Tramo gateway→MCP sin token de aplicación (defensa por aislamiento de red)
- **Severidad**: Media
- **Estado**: Cerrada — por `018-app-token-gateway-mcp`, 2026-12-03. Ver *Nota de cierre [018]*.
- **Fecha de registro**: 2026-11-29
- **Feature / módulo**: `002-gateway-agentgateway`
- **Principio incumplido**: X — Frontera de confianza del Gateway (parcial: el tramo gateway→MCP de
  Cuentas no lleva token de aplicación; se apoya en aislamiento de red). Principio re-añadido en
  v1.1.0. Ver *Nota de versión*.

**Descripción**: Por la decisión de diseño tomada en `/speckit-clarify` (opción A: autenticación
de borde), el agente presenta una **credencial de aplicación** al gateway (tramo agente→gateway,
cumplido), pero el tramo **gateway→MCP de Cuentas** NO lleva token de aplicación: se apoya en el
**aislamiento de red** (el MCP vive en una red interna sin puerto de host, alcanzable solo por el
gateway — ver spec FR-006). El JWT de usuario sí cruza intacto en ambos tramos.

**Impacto**: Si un atacante lograse colocar una carga de trabajo dentro de la red interna
(`manubank-interna`), podría invocar el MCP de Cuentas sin presentar token de aplicación (seguiría
necesitando un JWT de usuario válido, por lo que la pertenencia se mantiene). El radio de impacto
queda acotado por el aislamiento de red y por la autenticación de borde en el gateway.

**Condición de uso**: Aceptable en esta iteración y en entorno de prueba, donde el borde ya exige
credencial de aplicación y el interior está aislado por red. No apto para producción multi-tenant
sin cerrar la brecha.

**Remediación comprometida**: Añadir autenticación mutua en el tramo gateway→MCP (mTLS o token de
aplicación propio del gateway hacia el MCP) en un módulo posterior, de modo que ambos tramos
cumplan el Principio X (frontera de confianza del Gateway; ver *Nota de versión*).

**Detección / verificación**: Escenario E4 de `specs/002-gateway-agentgateway/quickstart.md`
documenta la brecha; tras remediar, una invocación directa al MCP desde la red interna sin token
de aplicación debe ser rechazada.

**Nota aditiva [011] — `011-trazabilidad-llm-gateway`**: la frontera del gateway se **extiende** al
tráfico del **modelo** (LLM Gateway): el borde agente→gateway (ruta LLM) exige el token de
aplicación (misma política que MCP) y el tramo gateway→Anthropic usa la clave del proveedor
(custodiada solo en el gateway). No se introduce un tramo interno nuevo sin autenticar; la clase
SEC-002 no empeora y su remediación comprometida (mTLS/token propio gateway→MCP) sigue pendiente.

**Nota aditiva [013] — `013-gestion-reclamos`**: se añade un **tercer target** al gateway,
`mcp-reclamos`. El tramo **gateway→mcp-reclamos** hereda la misma clase SEC-002 (sin token de
aplicación verificado; apoyo en aislamiento de red: el MCP vive en `manubank-interna`, sin puerto de
host). No empeora la brecha ni cambia su remediación. El MCP de reclamos **no** se une a
`manubank-vault` (no tokeniza), por lo que no amplía la superficie del vault (SEC-005).

**Nota aditiva [017] — `017-keycloak-identidades` (remediación PARCIAL, en progreso)**: `017`
introduce el **authorization server** que faltaba (Keycloak) y las **identidades de servicio**
(client-credentials) de agente/gateway/MCPs, además del verificador JWKS transversal y el
`ProveedorTokenServicio`. Con ello, la parte de la remediación comprometida relativa al **token de
aplicación firmado** queda **habilitada a nivel de plataforma**. **Pendiente** (US2/US3 de `017`, aún
no cableado/validado en el stack vivo): la **política JWT de borde** en agentgateway (agente→gateway)
y el **backend-auth gateway→MCP** + **middleware de verificación** en los MCP (rechazar invocación sin
app-token verificable). El **mTLS** entre servicios sigue fuera de alcance. Por tanto SEC-002
**permanece abierta** hasta completar esos tramos; `017` deja el realm, el verificador y el proveedor
listos para cerrarla.

**Nota de cierre [018] — `018-app-token-gateway-mcp`**: se adopta la **delegación OBO /
token-exchange** (Principio X v2.0.0). El gateway valida el JWT de usuario (política route-level,
`aud=manubank-gateway`, cabecera `x-user-authorization`) y, **por target**, canjea (RFC 8693) un
**token delegado** `aud=manubank-mcp-{cuentas|tarjetas|reclamos}` + scope de capacidad + `act`. Cada
MCP lo verifica como **resource server** (`aud`=sí mismo + scope) **antes** de la lógica, fail-closed
(middleware `_verificar_acceso`, helper transversal `validar_credencial`). Un token de un MCP **no**
sirve en otro (mínimo privilegio por salto, anti passthrough). Tests objetivo:
`tests/integration/test_sec002_datos_en_claro.py`, `tests/contract/test_mcp_resource_server.py`,
`tests/contract/test_gateway_config_obo.py`.

**Integración viva completada (2026-12-03)**: el tramo agente→gateway→MCP se cableó y **verificó
end-to-end** en el stack real (el agente devuelve cuentas/tarjetas con el token delegado verificado por
el MCP). Correcciones necesarias respecto al diseño a ciegas de `018` (la config/realm nunca se habían
ejecutado): (1) el **agente** emite el JWT de usuario en la cabecera `x-user-authorization` (bridge
`GatewayMcpBridge`, cabecera estática del pool: demo = un usuario por proceso); el handshake se rechaza
en el borde sin ella (afloraba como `CancelledError` opaco → ahora `ConexionGatewayError`). (2) config
del gateway a la forma real de **agentgateway v1.7.0** (`jwtAuth.location.header.name`, `preserveToken`,
`oauthTokenExchange` bajo `policies.backendAuth` con `host`+`path`, `subjectToken.source`,
`clientSecretBasic`, **cache off**). (3) **realm**: audiencia por-MCP vía **scope** `aud-mcp-<x>` (no el
parámetro `audience`), audience-mapper **por-cliente** `gateway-manubank` en `app-agente` (guard del
canje estándar) y mapper `conversacionId` en `gateway-manubank` (terna del token delegado). (4) el MCP
lee el token delegado de la cabecera `Authorization` vía `ctx: Context` (helper
`shared/seguridad/credencial_entrante`); verificador OIDC sin `aud` fija y audiencia exigida
explícitamente por-MCP. El canje **MCP→vault** queda **fake en el demo** (`MANUBANK_TOKENIZACION_FAKE=
true`): requeriría replicar la cascada de audiencias por-cliente para el vault (que no es cliente
Keycloak) — ver SEC-005. El **mTLS** sigue fuera de alcance.

---

<a id="sec-003"></a>

## SEC-003 — El asistente veía el número de tarjeta completo

> **En simple:** El asistente recibía el número de tarjeta completo. Hoy solo recibe una referencia temporal y los últimos 4 dígitos.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: Datos de tarjeta en claro hacia el LLM
- **Severidad**: Alta
- **Estado**: Cerrada — por `008-tokenizacion-pii`, 2026-11-29
- **Fecha de registro**: 2026-11-29
- **Fecha de cierre**: 2026-11-29
- **Feature / módulo**: `003-mcp-tarjetas` → cerrada por `008-tokenizacion-pii`

> **Cierre [008]**: el MCP de Tarjetas ahora **tokeniza** el PAN; `ResumenTarjeta` expone `id_ref` +
> `mostrar` (`**** 1234`) y **ya no** el PAN en claro (los flags siguen expuestos, no son PII). La
> prueba objetivo `tests/integration/test_sec003_datos_en_claro.py` (antes `xfail`) ahora afirma la
> no exposición y pasa. El Constitution gate del Principio III queda limpio para esta capacidad.

- **Principio incumplido**: III — Resultados autodescriptivos (el PAN en claro no es un dato
  minimizado "mostrable al cliente"; la remediación lo tokeniza/enmascara). Spec FR-007. Ver
  *Nota de versión* (antiguo Principio II).

**Descripción**: Por decisión explícita del usuario, esta iteración del MCP de Tarjetas **no
integra el servicio de tokenización**. El MCP devuelve los datos **en claro**, incluido el número
de tarjeta (PAN) completo, por lo que llegan al contexto de Claude y potencialmente a sus
trazas/registros. Es la misma clase de brecha que **SEC-001** (cuentas), ahora para tarjetas.

**Impacto**: Exposición de PII sensible (PAN, categoría PCI) en el contexto del LLM. Amplía el
riesgo de las amenazas TT1 (fuga de PII), TT5 (prompt injection que exfiltra datos del contexto)
y TT7 (fuga por logs/trazas) descritas en `specs/003-mcp-tarjetas/research.md` §Threat Model. Los
dos flags (compras por internet / en el extranjero) **no** son identificadores sensibles y su
exposición no constituye brecha (amenaza TT8, aceptada por diseño).

**Condición de uso**: Permitido **solo con datos y entornos de prueba**.
No usar con datos reales de clientes mientras la brecha esté abierta.

**Controles que SÍ siguen vigentes** (no afectados por SEC-003):
- Pertenencia por JWT aguas arriba (Principios IV y V, FR-005).
- El agente accede al MCP de Tarjetas solo vía MCP Gateway, como segundo target (Principio V —
  controles en código; ver *Nota de versión*; FR-014).
- Auditoría de negocio sin PII (Principio XI — auditoría sin PII; FR-013).

**Remediación comprometida**: Integrar el servicio de tokenización (`tokenizacion.yaml`) —
referencias opacas acotadas a la terna (sub, azp, conversacionId) que expiran con la conversación,
más enmascaramiento del PAN (`****1234`)— en el mismo módulo que cierre SEC-001. Al cerrarla se
restauran las invariantes INV-T1 / INV-MT1 (no PII), INV-MT3 (tokens por terna) e INV-MT4
(tokenización fuera del Gateway).

**Nota de gobierno**: El Constitution Check del plan `003-mcp-tarjetas` **no queda limpio** (el
Principio III está en FAIL por esta brecha), misma situación aceptada que **SEC-GATE-001**. Se
procede bajo el **mecanismo de excepción documentada de la sección Gobierno**; el gate vuelve a
estado limpio al cerrar SEC-003.

**Detección / verificación**: Escenario E2 de `specs/003-mcp-tarjetas/quickstart.md` y la prueba
`tests/integration/test_sec003_datos_en_claro.py` reproducen la brecha hoy; el test "objetivo"
está `xfail(strict=True)` a propósito → marcará XPASS cuando se integre tokenización, forzando a
actualizar el test y cerrar SEC-003.

---

<a id="sec-005"></a>

## SEC-005 — La bóveda no comprobaba quién le pedía datos

> **En simple:** La bóveda que guarda los números reales atendía a los servicios internos sin comprobar su credencial ni su permiso. Hoy comprueba ambos.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: Tramo MCP→tokenización sin token de aplicación verificado (defensa por aislamiento de red)
- **Severidad**: Media
- **Estado**: Cerrada — por `018-app-token-gateway-mcp`, 2026-12-03. Ver *Nota de cierre [018]*.
- **Fecha de registro**: 2026-11-29
- **Feature / módulo**: `008-tokenizacion-pii`
- **Principio incumplido**: X — Frontera de confianza del Gateway (parcial, en la autenticación
  **entre servicios** internos: el tramo MCP→vault no verifica criptográficamente el token de
  aplicación). Misma clase que **SEC-002** (tramo gateway→MCP).

**Descripción**: El servicio de tokenización autoriza por **scope de tipo** sobre el token de
aplicación del MCP llamador (`tokens:{tipo}:{emitir|resolver}`). En el entorno de prueba actual **no
hay authorization server** que emita/firme ese token, por lo que el servicio funciona en **modo
relajado**: si el token no declara scopes, no se exige scope y se confía en el **aislamiento de red**
(red privada `manubank-vault`, sin puerto de host, inalcanzable desde el agente y el Gateway). El
JWT de usuario sí se valida y la partición por terna (sub, azp, conversacionId) se mantiene.

**Impacto**: Si un atacante colocase una carga dentro de `manubank-vault`, podría emitir/resolver sin
presentar un token de aplicación con scope (seguiría necesitando un JWT de usuario válido y solo
accedería a la partición de esa terna). El radio queda acotado por el aislamiento de red.

**Condición de uso**: Aceptable en esta iteración y en entorno de prueba. No apto para producción sin
cerrar la brecha.

**Remediación comprometida**: Introducir un authorization server interno (client-credentials) que
emita tokens de aplicación firmados con scopes por MCP, y verificar firma/audiencia/scope en el vault
(más mTLS entre servicios), de modo que el tramo MCP→vault cumpla el Principio X. Es análoga y
complementaria a la remediación de **SEC-002**.

**Detección / verificación**: El servicio aplica scope **solo** si el token los declara
(`tests/unit/test_tokenizacion_vault.py::test_inv_t11_scope_por_tipo` fija el helper); el aislamiento
de red se verifica en el escenario B de `specs/008-tokenizacion-pii/quickstart.md` (el vault no es
alcanzable desde el agente ni es target del Gateway).

**Nota aditiva [009]**: la brecha se **extiende** a la operación de **resolución** que los MCP de
movimientos invocan contra el vault (`009-movimientos-idref`): mismo tramo MCP→vault, mismo modo
relajado en entorno de prueba (sin verificar el token de aplicación; apoyo en la red privada
`manubank-vault`). Misma condición de uso y misma remediación.

**Nota aditiva [017] — `017-keycloak-identidades` (remediación PARCIAL, en progreso)**: `017`
introduce el **authorization server** (Keycloak) que firma el token de aplicación del MCP con **scopes
por tipo** (`tokens:{tipo}:{emitir|resolver}`, un cliente de servicio por MCP) — justo lo que la
remediación comprometida pedía. **Pendiente** (US2/US3 de `017`, sin cablear/validar en el stack vivo):
que `TokenizacionHttp` obtenga el token vía `ProveedorTokenServicio` y que el vault **verifique** ese
app-token (JWKS, `aud=manubank-vault`) y **exija el scope** (eliminar la rama relajada `scopes None ⇒
permitido`). Más mTLS (fuera de alcance). SEC-005 **permanece abierta** hasta cablear esos pasos; el
realm con los scopes y el verificador ya existen.

**Nota de cierre [018] — `018-app-token-gateway-mcp`**: el vault **verifica** el app-token delegado
entrante (`aud=manubank-vault`, firma/`iss`/`exp` vía el verificador transversal) y **exige el scope
de tipo** (`tokens:{tipo}:{emitir|resolver}`), **eliminando la rama relajada** (`scopes None ⇒ 403` en
modo estricto, gated por `MANUBANK_APP_TOKEN_AUDIENCE`). El MCP obtiene ese token por **canje
encadenado** (`ProveedorTokenDelegado`/`TokenExchangeHttp`, `act`=gateway→mcp) antes de llamar al
vault; fallo del canje ⇒ `error_origen`, nunca número en claro. Test objetivo:
`tests/integration/test_sec005_scope_vault.py`. El **mTLS** sigue fuera de alcance.

**Nota de integración (2026-12-03)**: a diferencia del tramo agente→gateway→MCP (cableado y verificado
en vivo, ver SEC-002), el canje **MCP→vault** **no** se activó en el demo: los MCP corren con
`MANUBANK_TOKENIZACION_FAKE=true` (vault en memoria). Motivo: el **guard de audiencia del canje estándar
de Keycloak** exige que el cliente que canjea (`mcp-cuentas`/`-tarjetas`) esté en la `aud` del token que
canjea **como cliente**; el token delegado gateway→MCP lleva la audiencia por-MCP como **string custom**
(`manubank-mcp-<x>`), no como cliente, así que el canje MCP→vault requeriría añadir audience-mappers
por-cliente a los scopes `aud-mcp-<x>` (y el vault **no es cliente Keycloak**). Queda como trabajo
análogo al ya hecho para app-agente→gateway (ver la *Nota de integración viva* de SEC-002). La
verificación resource-server del vault y el canje encadenado existen en código y en la suite offline;
solo falta esa cascada de audiencias para ejercitarlos en vivo.

---

<a id="sec-011"></a>

## SEC-011 — Se podía falsificar la identidad de un usuario

> **En simple:** El sistema aceptaba la credencial del usuario sin comprobar que fuera auténtica, así que se podía falsificar una identidad. Hoy cada credencial se valida contra el servidor de identidad, y si no hay cómo validarla el servicio no arranca.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: JWT de usuario sin verificación de firma en modo prueba: identidad autoafirmada (sub forjable) y `exp` no validado
- **Severidad**: Alta
- **Estado**: Cerrada — por `017` (en el entorno compuesto con Keycloak). Ver *Nota de cierre [017]* al final de la ficha.
- **Fecha de registro**: 2026-12-02
- **Feature / módulo**: Transversal (`src/shared/seguridad/contexto.py`); hallazgo de auditoría, revisión 2026-12-02
- **Principio incumplido**: IV — Identidad desde la sesión / V — Controles fuera del modelo (la
  identidad que sostiene toda la pertenencia proviene de un JWT **no verificado** cuando no hay
  secreto). Formaliza como ficha SEC lo que CLAUDE.md y `config.py` describen como "modo prueba".

**Descripción**: `validar_jwt` (`src/shared/seguridad/contexto.py:31-57`) solo verifica la firma si hay
`secret`; sin `MANUBANK_JWT_SECRET` decodifica con `jwt.decode(token, options={"verify_signature":
False})`. Ese es el **default** en todo `docker-compose.yml` y en `src/shared/config.py` (`jwt_secret`
= `None` salvo que se defina la variable). Dos efectos:
1. **`sub`, `azp` y `conversacionId` son forjables**: todo el modelo de pertenencia (filtrado por
   `sub` en el core, partición del vault `sha256(sub|azp|conversacionId)`, ligazón del token de
   reclamos a la terna) descansa sobre una identidad **autoafirmada**. Un atacante que fabrique un JWT
   con el `sub` de la víctima obtiene acceso total a sus cuentas, tarjetas, movimientos y reclamos.
2. Con `verify_signature=False`, PyJWT **también desactiva la validación de `exp`**: se aceptan JWT
   **expirados** (la rama `ExpiredSignatureError` solo se ejerce en el camino con `secret`).

**Impacto**: En modo prueba, la frontera de autenticación de usuario es nominal: suplantación de
identidad (account takeover) y uso de sesiones caducadas. Es el **cimiento** sobre el que se apoyan el
resto de controles de pertenencia del proyecto; su ausencia los vacía de contenido. A diferencia de
SEC-002 (tramo gateway→MCP, token de **aplicación**), esta brecha es sobre el **JWT de usuario** y no
tenía ficha propia pese a ser la más sistémica.

**Condición de uso**: Permitido **solo con datos y entornos de prueba** sin `MANUBANK_JWT_SECRET`.
**Bloqueante antes de cualquier despliegue con datos reales**: debe configurarse un secreto/validación
de firma (y, con ello, la verificación de `exp`).

**Controles que SÍ siguen vigentes** (no afectados por SEC-011):
- La ruta de verificación **existe y funciona** cuando hay `MANUBANK_JWT_SECRET` (`config.jwt_verificar_firma`),
  con `algorithms=[algoritmo]` fijado (sin confusión de algoritmo / sin `alg=none`).
- El JWT nunca es visible al LLM (Principio IV) ni viaja en `Authorization` (reservado al app-token).
- La terna obligatoria (sub, azp, conversacionId) se exige siempre; sin ella ⇒ `no_autenticado`.

**Remediación comprometida**: Exigir firma verificada en entornos no-prueba — proveer
`MANUBANK_JWT_SECRET` (o clave pública/JWKS de un authorization server) y validar firma, `exp`,
`nbf`, emisor y audiencia. Considerar **fail-closed**: que el arranque en un entorno marcado como
no-prueba **rechace** operar sin secreto, en vez de degradar silenciosamente a "sin verificar".

**Detección / verificación**: Revisión de código. Verificable con una prueba que, con `secret`
configurado, rechace (`no_autenticado`) un JWT con firma inválida y uno expirado; y que afirme que el
modo sin secreto queda confinado al entorno de prueba.

**Nota de cierre [017] — `017-keycloak-identidades`**: se introduce un **authorization server**
(Keycloak) que emite y **firma** el JWT de usuario, y un **`VerificadorJwt`** transversal
(`src/shared/seguridad/verificacion.py`, `VerificadorOIDC`) que lo **verifica offline** contra el JWKS
del realm (firma RS256 + `exp`/`nbf` + `iss` + `aud`), inyectado en los handlers de los 3 MCP y en el
`_contexto` del vault. La fábrica `verificador_desde_config` es **fail-closed**: fuera de la ruta de
prueba explícita (`MANUBANK_AUTH_FAKE=true`), sin OIDC configurado el servicio **no arranca** (guardia
en el entrypoint). El agente deja de autofirmar el JWT demo (se mina con `scripts/token_usuario.py`,
direct-grant). Verificado con `tests/integration/test_sec011_identidad_verificada.py` (un `sub`
forjado o un JWT expirado ⇒ `no_autenticado` **sin** tocar el core) + `tests/unit/test_verificacion.py`
(INV-K1..K8). La ruta `verify_signature=False` **solo** persiste tras `MANUBANK_AUTH_FAKE=true`, para
las pruebas unitarias offline. Queda **cerrada** en el entorno compuesto; un despliegue sin Keycloak y
sin el flag de prueba, al ser fail-closed, no opera.

---

<a id="sec-015"></a>

## SEC-015 — No se comprobaba que la aprobación fuera para ese pago

> **En simple:** El sistema anotaba qué pago aprobaba el cliente, pero no comprobaba que la aprobación correspondiera a ese mismo pago. Hoy el banco lo verifica antes de mover el dinero. Esta brecha se cerró, se reabrió al retirar el mecanismo anterior y se volvió a cerrar.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: Binding de autorización del pago registrado pero no verificado a la vuelta
- **Severidad**: Alta
- **Estado**: Cerrada — cerrada por `020`, reabierta por `029` y cerrada de nuevo por `030` (el banco verifica el vínculo a la vuelta)
- **Fecha de registro**: 2026-12-07
- **Feature / módulo**: `019` (detectada) → `020` (remediada) → `029` (regresada) → `030` (re-cerrada);
  `src/mcp_cuentas`, `src/core_cuentas`
- **Principio incumplido**: VIII (Operaciones con efecto) — el gate de autorización no era verificable
  extremo a extremo.

**Nota [030] — RE-CIERRE**: `030` re-introduce la autorización fuerte por enlace y **el banco verifica el
binding a la vuelta**, fail-closed, antes de capturar. Como Keycloak no atestigua RAR, el detalle no viaja al
token: el binding lo sostiene el **mapa `state`↔reserva** del banco (el `state` de un solo uso liga la
aprobación a *esa* reserva; la reserva es la instrucción) + la verificación de `sub`/`acr`/`iss`. Garantía
restaurada; residual: el AS no atestigua importe/beneficiario (**SEC-021**). Tests:
`tests/unit/test_core_autorizacion.py` (binding/iss/sub/acr/state). 

**Nota [029] — REGRESIÓN (histórica)**: `029` había retirado por completo la autorización out-of-band; la
garantía se perdió (registrada como **SEC-019**). `030` la restaura por un camino distinto.

**Descripción**: En `019`, el step-up emitía un `authorization_details` (RAR) pero el MCP tomaba el
`token_transaccion` aprobado **tal cual** y ejecutaba sin comprobar que la autorización correspondiera a
*ese* pago. El binding quedaba por **valores** (y a partir del hotfix inicial de `020`, con `paymentId`
en el RAR) pero **no se hacía cumplir** a la vuelta.
**Impacto**: un token aprobado para otro pago (o manipulado en monto/beneficiario) podía, en principio,
ejecutar esta transferencia; el `authorization_details` no actuaba como control efectivo.
**Condición de uso**: N/A (cerrada).
**Remediación comprometida**: `020` US1 — el MCP decodifica el `authorization_details` del token
**offline** y exige `paymentId` + importe + **hash del beneficiario** == intento **antes** de capturar;
fail-closed (INV-020-1/2). El token es material de verificación, nunca instrucción (INV-020-3).
**Detección / verificación**: `tests/integration/test_sec015_binding.py`,
`tests/unit/test_binding_pago.py`, eval `tests/evals/estructurales/test_principio_viii_pago.py`.

---

<a id="sec-016"></a>

## SEC-016 — El banco no registraba el pago antes de ejecutarlo

> **En simple:** El pago se ejecutaba sin que el banco hubiera guardado antes la instrucción. Hoy el banco la guarda al preparar el pago y ejecuta exactamente lo guardado.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: Instrucción de pago no registrada en el core antes de autorizar (single-shot sin reserva)
- **Severidad**: Media
- **Estado**: Cerrada — por `020`
- **Fecha de registro**: 2026-12-07
- **Feature / módulo**: `019` (detectada) → `020` (remediada); `src/mcp_cuentas`
- **Principio incumplido**: VIII (Operaciones con efecto) — la fuente de verdad de la instrucción vivía
  solo en estado efímero.

**Descripción**: En `019` el core se tocaba una sola vez al final (single-shot, idempotente por
`payment_id`) y la instrucción de pago vivía únicamente en el `IntentPago` **en memoria** del MCP.
**Impacto**: el cliente podía **aprobar y luego fallar por saldo** (no se validaban fondos antes de
autorizar) y la instrucción se **perdía** si el MCP se reiniciaba tras la aprobación.
**Condición de uso**: N/A (cerrada).
**Remediación comprometida**: `020` US2 — `preparar_pago` **registra** el pago en el core (valida
fondos, **sin hold**) antes de autorizar y `confirmar_pago` **captura** por `payment_id` (el core
ejecuta con la instrucción guardada). Idempotencia preservada; reservas no capturadas se **cierran**
(US3). Residual aceptado: sin hold, una retirada concurrente entre preparar y capturar puede hacer
fallar la captura (sin cargo; se cierra la reserva; ver research D3).
**Detección / verificación**: `tests/integration/test_sec016_reserva.py`,
`tests/unit/test_core_reservas.py`.

**Nota [029] — SIGUE CERRADA**: `029` retiró el step-up pero **conserva** el patrón reserva/captura del
core: `preparar_pago` sigue **registrando** la reserva (instrucción durable + validación de fondos) y
`confirmar_pago` sigue **capturando** por `payment_id` con la instrucción guardada. Lo que se retiró fue
el paso de **autorización** entre ambos, no el registro de la instrucción. La instrucción sigue siendo
fuente de verdad del core antes de ejecutar ⇒ SEC-016 permanece cerrada (ver SEC-019 para la garantía
que sí se perdió). El escenario que vivía en el eliminado `test_pago_stepup.py` quedó cubierto por
`test_sec016_reserva.py`.

---

<a id="sec-017"></a>

## SEC-017 — El sistema de cuentas aceptaba pases que no eran para él

> **En simple:** El sistema central de cuentas solo comprobaba que la credencial fuera auténtica, no que estuviera emitida para él ni para esa operación. Hoy exige las dos cosas.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: Canje OBO MCP→core en modo relajado en el demo
- **Severidad**: Media
- **Estado**: Cerrada — 2026-12-13, OBO MCP→core activado y verificado de punta a punta en el demo
- **Fecha de registro**: 2026-12-07
- **Feature / módulo**: `021-core-cuentas-fastapi` (cierre: `031`)
- **Principio afectado**: X — Frontera de confianza del Gateway (delegación OBO entre componentes).

**Resolución (2026-12-13)**: se activó `MANUBANK_CORE_OBO=true` en `mcp-cuentas` y
`MANUBANK_APP_TOKEN_AUDIENCE=manubank-core` en `core-cuentas`. Para que el canje encadenado MCP→core
funcionara en vivo contra Keycloak hubo que corregir tres cosas (todas verificadas end-to-end con el
agente real): (1) `TokenExchangeHttp` enviaba `subject_token_type=...token-type:jwt` ⇒ Keycloak 400
"subject_token supports access tokens only"; ahora envía `access_token`. (2) la audiencia NO viaja por el
parámetro `audience` (Keycloak 400 "Requested audience not available"): se pide como el **scope** `aud-<x>`
(convención `manubank-core`→`aud-core`), igual que el canje del gateway. (3) el cliente `mcp-cuentas` debe
estar en el `aud` del subject token para poder canjear (si no, 403 "Client is not within the token
audience") ⇒ audience-mapper **por-cliente** `mcp-cuentas` en el client scope `aud-mcp-cuentas`, y mapper
`conversacionId` en el cliente `mcp-cuentas` para que el token MCP→core lleve la terna completa. Además el
MCP canjea el **token delegado entrante** (header `Authorization`, con este MCP en su `aud`), no el JWT de
usuario crudo (helper `_credencial_core`). El core verifica como resource server `aud=manubank-core` +
scope `core:cuentas:*` (401/403 fail-closed). Resta como nota: el claim `act` (cadena de actor) no se
materializa (feature preview de Keycloak, SEC-013), pero la frontera de seguridad del core (aud+scope)
sí se exige.

**Descripción**: El core de cuentas `[021]` se verifica como **resource server** del token delegado
(`aud=manubank-core` + scope de capacidad, fail-closed) y el diseño está cerrado y **probado offline**
(`tests/contract/test_core_resource_server.py`). Sin embargo, en el **demo** (`docker-compose.yml`) el
tramo MCP→core corre **relajado**: el MCP reenvía el **JWT de usuario** (que el core verifica por
**firma** vía JWKS) en vez de un token delegado downscoped `aud=manubank-core`. El canje se deja detrás
del flag `MANUBANK_CORE_OBO` (off por defecto), para no requerir la cascada de audiencias por-cliente de
Keycloak. Es la **misma postura** que el canje MCP→vault de [018].

**Impacto**: En el demo, el tramo MCP→core no ejercita el downscoping ni el *audience-binding* de la
delegación OBO (sí la verificación de **firma/identidad** del llamante). La audiencia por-destino y el
mínimo privilegio por scope quedan sin validar **en vivo** (sí en los tests de contrato). Solo entorno
de prueba; el core sigue aislado en la red privada `manubank-core` (no alcanzable desde el borde).

**Condición de uso**: Aceptable en entorno de prueba. Clase SEC-002/005 (tramo entre componentes sin
token delegado verificado, apoyado en aislamiento de red).

**Remediación comprometida**: Activar `MANUBANK_CORE_OBO=true` con el canje encadenado MCP→core en vivo
una vez resuelta la cascada de audiencias por-cliente de Keycloak (dependiente de SEC-013), exigiendo
`MANUBANK_APP_TOKEN_AUDIENCE=manubank-core` en el core; cierre conjunto con SEC-002/005/013.

**Detección / verificación**: `docker-compose.yml` (core-cuentas sin `MANUBANK_APP_TOKEN_AUDIENCE`;
mcp-cuentas sin `MANUBANK_CORE_OBO`). El rechazo resource-server del core está cubierto por
`tests/contract/test_core_resource_server.py` (aud ajena ⇒ 401, scope insuficiente ⇒ 403).

---

<a id="sec-018"></a>

## SEC-018 — El servidor que autorizaba pagos no estaba protegido

> **En simple:** El servidor que autorizaba pagos en la demo corría sin protección suficiente. Se eliminó por completo, así que el riesgo ya no existe.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: AS de step-up de pago del demo sin endurecer
- **Severidad**: Media
- **Estado**: Cerrada — por `029` (el servidor fue eliminado del stack; la superficie ya no existe)
- **Fecha de registro**: 2026-12-08
- **Feature / módulo**: `024-pago-device-grant-real` (reducida en `025`) → eliminada en `029`
- **Principio afectado**: ninguno estructural (clase SEC-006/SEC-012: superficie de prueba sin endurecer).

**Nota [029] — CIERRE POR ELIMINACIÓN**: `029` retiró por completo el authorization server de step-up
(`pago-stepup-as`) del árbol y del `docker-compose.yml`, junto con su cliente `stepup-as` del realm y el
puerto `9005`. Ya no hay TLS self-signed, usuario/federación de prueba ni secreto del AS que endurecer:
la brecha desaparece **por eliminación de la superficie** (no por endurecimiento). La pérdida de la
autorización fuerte que ese AS proveía se registra en **SEC-019**.

**Nota [025] — REDUCCIÓN**: la federación del login del AS a Keycloak **elimina el usuario/credencial
local** del AS: la autenticación del autorizador ocurre ahora en Keycloak (SSO) y el MCP exige que el
`sub` del autorizador coincida con el dueño del pago. **Residuos** que mantienen SEC-018 abierta: (a) el
**TLS self-signed** del AS para `auth.manubank.test`; (b) el **secreto de prueba** del cliente `stepup-as`
del realm (clase SEC-012). Remediación: cert de CA de confianza + secreto gestionado; cierre junto a
SEC-006/SEC-012.

**Descripción (original `024`)**: El AS de step-up (`pago-stepup-as`, node-oidc-provider) que autoriza los
pagos usa, en el demo, un **certificado TLS self-signed** para `auth.manubank.test`, un
**usuario/consentimiento mínimo** local (**eliminado en `025`**), un issuer servido en dev y claves
(cookie/JWKS) efímeras o de prueba. El puerto (`9005`) se publica al host para que el navegador abra la URL
de verificación.

**Impacto**: El navegador avisa del certificado; el login no es un IdP real (no hay MFA, políticas de
credencial, ni endurecimiento). Solo entorno de prueba. **No** debilita el binding verificado por el banco
(SEC-015 sigue cerrada: el MCP reverifica `authorization_details` offline), ni expone servicios internos:
el AS es de borde, no es target del gateway y el MCP sigue sin puerto de host (polling saliente).

**Condición de uso**: Aceptable en demo/local. En producción: cert emitido por CA de confianza, login
federado al IdP corporativo (SSO) o endurecido con MFA/políticas, JWKS persistentes, y endurecimiento del
puerto expuesto (clase SEC-006/SEC-012).

**Remediación comprometida**: TLS real + federación/endurecimiento del login del AS; cierre conjunto con el
endurecimiento del borde (SEC-006/SEC-012).

**Detección / verificación**: el servicio ya **no existe** en el árbol ni en `docker-compose.yml` (se
eliminó en `029`); el `docker-compose.yml` no define ningún authorization server de step-up y no publica
el puerto `9005`.

---

<a id="sec-019"></a>

## SEC-019 — El pago se confirmaba sin una segunda aprobación

> **En simple:** Durante unos días el pago se confirmaba dentro del chat, sin una segunda aprobación del cliente por otro medio. Hoy el cliente debe aprobar cada pago en la página del banco, a través de un enlace que el asistente nunca ve.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: Pago sin autorización fuerte out-of-band (step-up retirado)
- **Severidad**: Alta
- **Estado**: Cerrada — por `030` (autorización fuerte por enlace: Auth Code + PAR + PKCE sobre Keycloak, banco como cliente OAuth)
- **Fecha de registro**: 2026-12-08
- **Feature / módulo**: `029-retiro-device-flow-oidc` (detectada) → `030-pago-stepup-authcode-par` (cerrada);
  `src/mcp_cuentas`, `src/core_cuentas`, `src/pagos_borde`

**Nota [030] — CIERRE**: `030` re-introduce la autorización fuerte **sin** reabrir lo retirado en `029` (sin
device flow ni node-oidc-provider): el cliente aprueba por **enlace**, se autentica con **factor fuerte**
(login federado a Keycloak) y el **banco (core)** verifica a la vuelta, offline y fail-closed, el binding
(`state`↔reserva), la identidad (`sub`==dueño, `025`), el `acr`, el `iss` (RFC 9207) y el un-solo-uso del
`state`, antes de autorizar+capturar. El enlace lo intercepta el cliente del agente (nunca el modelo). Tests:
`tests/unit/test_core_autorizacion.py`, `tests/contract/test_mcp_pagos.py`, `tests/contract/test_borde_pagos.py`.
Residuales del demo: **SEC-020** (superficie del borde + nginx/TLS + clave del cliente) y **SEC-021** (`acr`/MFA
residual + el AS no atestigua importe/beneficiario).
- **Principio afectado**: ninguno estructural de la constitución (Principio VIII se **mantiene** por el
  gate `preparar`/`confirmar` + `payment_id`); se pierde **endurecimiento** por encima de la línea base.

**Descripción**: `029` retiró por completo la autorización fuerte **out-of-band** del pago (Device
Authorization Grant + authorization server de borde + `authorization_details` RAR), porque ese camino
nunca cerró en vivo, era frágil y arrastraba scaffold muerto. En consecuencia, un pago preparado se
**confirma y captura directo** por `payment_id`, **sin** segundo factor del cliente, **sin** verificación
de **binding** (qué se paga, antes SEC-015) y **sin** verificación de la **identidad del autorizador**
(quién paga, antes el match de `025`). El banco sigue validando pertenencia del origen y fondos, y la
confirmación sigue siendo explícita (two-step + `payment_id`), pero ya no hay prueba criptográfica de que
el dueño aprobó *ese* pago exacto.

**Impacto**: un `confirmar_pago` con un `payment_id` válido ejecuta la transferencia sin reautenticación
ni aprobación fuera de banda. Si el contexto de la conversación (JWT de usuario) está comprometido o un
contenido inyectado logra inducir una confirmación, no hay segundo factor que lo detenga. Equivale a
**reabrir la clase de SEC-015** (binding no verificado) y a renunciar al refuerzo de identidad de `025`.

**Condición de uso**: Aceptable **solo en entorno de prueba**, como decisión explícita de alcance
(`029`, clarificación de sesión 2026-12-08): se prioriza un árbol limpio sin el mecanismo frágil sobre
mantener un step-up a medias. No apto para producción.

**Remediación comprometida**: re-introducir una autorización fuerte del pago **sin** Device Grant ni
authorization server node-oidc-provider (p. ej. un flujo de aprobación basado en el IdP ya presente,
con binding del `authorization_details` reverificado y match de identidad del autorizador), en una
feature futura. Mientras tanto, la capacidad de pago queda con confirmación de un solo factor.

**Detección / verificación**: (histórica `029`) la captura directa fue sustituida por el flujo pollable de
`030`; ver SEC-015 (re-cerrada) y las pruebas del step-up por enlace.

---

<a id="sec-022"></a>

## SEC-022 — La protección del sistema de tarjetas no estaba probada en vivo

> **En simple:** La protección entre el servicio de tarjetas y su sistema central estaba diseñada, pero no se había probado con el sistema real. Se probó el 13/12 y funciona.

> **Ficha cerrada.** El detalle que sigue describe cómo estaba el sistema cuando se registró la brecha. Se conserva como historial.

- **Título técnico**: Tramo MCP→core de tarjetas: OBO diseñado, integración viva no verificada
- **Severidad**: Media
- **Estado**: Cerrada — 2026-12-13, integración viva OBO MCP→core de tarjetas verificada de punta a punta
- **Fecha de registro**: 2026-12-12
- **Feature / módulo**: `031` (`mcp-tarjetas` ↔ `core-tarjetas`)
- **Principio incumplido**: ninguno estructural (clase **SEC-017**: tramo interno MCP→core); Principio X
  (verificación OBO por salto) está **diseñado** y verificado offline.

**Resolución (2026-12-13)**: se verificó el canje real contra Keycloak (no solo offline). `consultar_tarjetas`
y `consultar_movimientos_tarjeta` devuelven datos con el core exigiendo `aud=manubank-core-tarjetas` + scope
`core:tarjetas:{leer,movimientos:leer}` (200 OK), tras los mismos tres arreglos que cerraron SEC-017
(`subject_token_type=access_token`, audiencia-como-scope `aud-core-tarjetas`, audience-mapper por-cliente
`mcp-tarjetas` + mapper `conversacionId` en el cliente `mcp-tarjetas`) y el MCP canjeando el token delegado
entrante (`_credencial_core`). Ya no existe el fallback relajado en el demo.

**Descripción**: El tramo `mcp-tarjetas → core-tarjetas` se diseñó con **delegación OBO** (token delegado
`aud=manubank-core-tarjetas` + scope por capacidad `core:tarjetas:{leer,movimientos:leer}`, cadena de
actor), que el core verifica como **resource server** fail-closed. El diseño está cableado de punta a
punta: cliente `CoreTarjetasHttp` con `delegado`, verificación en `core_tarjetas/seguridad.py` gated por
`MANUBANK_APP_TOKEN_AUDIENCE`, realm con el cliente `manubank-core-tarjetas` + scopes, y el
`docker-compose` activa OBO (`MANUBANK_CORE_OBO=true`). Está **verificado offline** con
`ProveedorTokenDelegadoFake` (`tests/contract/test_core_tarjetas_resource_server.py`), pero la
**integración viva** (canje real contra Keycloak con la cascada de audiencias por-cliente) **no se
ejecutó** en esta sesión. Si en vivo la cascada resultara frágil, el fallback documentado es correr el
tramo **relajado** (quitar `MANUBANK_CORE_OBO` del MCP y `MANUBANK_APP_TOKEN_AUDIENCE` del core), caso en
el que aplica plenamente la clase **SEC-017** (el core verifica solo la firma del JWT reenviado, apoyo en
red privada `manubank-core`).
**Impacto**: en el fallback relajado, el core de tarjetas no exige `aud` propia ni scope: un JWT de
usuario válido para otra audiencia podría servir si alcanzara la red privada (que el agente/gateway no
alcanzan). Solo entorno de prueba.
**Condición de uso**: Aceptable en demo. Producción: verificar el canje OBO en vivo (cliente
`manubank-core-tarjetas` GA, Client Policies anti-escalada de scope), igual que la remediación de
SEC-002/005/017.
**Detección / verificación**: `tests/contract/test_core_tarjetas_resource_server.py` (401 aud ajena, 403
scope insuficiente, 200 token correcto, con dobles) y `tests/evals/estructurales/test_principio_x_gateway.py`
(core-tarjetas no es target del Gateway).

---

# Notas de gobierno

Notas internas del proyecto. No describen riesgos nuevos.

## Nota [014] — Revisión de la feature de cliente singleton/resiliencia (sin brecha nueva)

La feature `014` (cliente del gateway `GatewayMcpBridge`: sesión persistente, reintentos y
reconexión) se revisó contra la constitución v1.1.0 y **no abre brechas nuevas** ni modifica las
existentes: SEC-002 (frontera gateway→MCP sin token de app en prueba), SEC-004/SEC-008 (datos en
claro de movimientos/descripción) y SEC-005 (MCP→vault) quedan **igual**. La opacidad del JWT ante
el LLM se **preserva** (sigue como argumento excluido del schema, ahora resuelto por-petición vía
`ContextVar`; `Authorization` mantiene el app-token). La idempotencia de escritura (token→folio,
`013`) hace que un reintento **no** duplique el reclamo.

- **Residual aceptado (sin PII, no es SEC)**: un reintento tras un microcorte que repite una llamada
  cuya respuesta se perdió puede producir una **doble entrada de auditoría** del mismo intento
  (semántica *at-least-once*). El log de auditoría sigue **sin PII** (Principio XI) y el efecto de
  negocio no se duplica (idempotencia). No requiere ficha SEC.

---

## Equivalencia de principios entre versiones de la constitución

Referencia: `.specify/memory/constitution.md` (v1.1.0 — *Constitution de ManuBank Agentes*).

> **Nota de versión (constitución v1.1.0; re-ratificada 2026-11-29, enmendada el 2026-11-29)**: la
> constitución se re-ratificó con un marco nuevo (disciplina de agente/tools), reemplazando el marco
> anterior de 5 principios de arquitectura de seguridad; la enmienda MINOR v1.1.0 re-añadió dos
> principios (**X — Frontera de confianza del Gateway**, **XI — Auditoría sin PII**), para un total
> de **11**. Las referencias de este archivo se actualizaron con estas equivalencias:
>
> - *No Exposición de Datos Sensibles al LLM* (antiguo II) → **III — Resultados autodescriptivos**
>   (`datos` contiene solo campos mostrables al cliente; identificadores en claro deben
>   tokenizarse/enmascararse). La **glosa como inyección** → **VI — Datos no confiables**. El
>   mandato explícito de tokenización ya **no** es un principio dedicado: se deriva de III y del
>   objetivo rector del proyecto.
> - *Autorización y Pertenencia Explícitas* (antiguo III) → **IV — Identidad desde la sesión**
>   (la identidad no se parametriza) + **V — Controles fuera del modelo** (authn/authz en código).
> - *MCP Gateway como Frontera de Confianza* (antiguo IV) → **X — Frontera de confianza del Gateway**
>   (re-añadido como principio dedicado en **v1.1.0**). SEC-002 (tramo gateway→MCP sin token de
>   aplicación) incumple el Principio X parcialmente.
> - *Entrega Modular / Auditoría sin PII* (antiguo V) → la auditoría de **operaciones de escritura**
>   es **VIII — Operaciones con efecto**; la auditoría sin PII (lecturas incluidas) es
>   **XI — Auditoría sin PII** (re-añadido como principio dedicado en **v1.1.0**).
> - El mecanismo de **aceptación explícita de una brecha** vive ahora en la sección **Gobierno**
>   (excepción documentada con justificación y alternativa descartada), no en los Principios I/V.

---

<!--
Plantilla para nuevas entradas (va en "Brechas vigentes"; añade también su fila al resumen):

<a id="sec-xxx"></a>

## SEC-XXX — <título que entienda cualquiera>

> **En simple:** <qué pasa y cómo está hoy, en dos o tres frases sin jerga>

- **Título técnico**: <título breve>
- **Severidad**: Baja | Media | Alta | Crítica
- **Estado**: Abierta | Aceptada (temporal) | Mitigada | Por verificar | Cerrada
- **Fecha de registro**: YYYY-MM-DD
- **Feature / módulo**: <id>
- **Principio incumplido**: <n.º y nombre> (y requisito de spec si aplica)

**Descripción**: ...
**Impacto**: ...
**Condición de uso**: ...
**Remediación comprometida**: ...
**Detección / verificación**: ...

Al cerrarla: cambia el Estado a "Cerrada — por `NNN`, fecha", muévela a "Histórico" y pasa su fila
a la tabla de cerradas.
-->
