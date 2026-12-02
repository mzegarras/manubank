# ⚠️ WARNING — Registro de Brechas y Advertencias de Seguridad

Registro central de advertencias y brechas de seguridad del proyecto **ManuBank Agent**.
El objetivo rector del proyecto es **identificar brechas de seguridad**; este archivo es su
bitácora: toda brecha aceptada, suspensión de un principio de la constitución o advertencia
relevante se anota aquí, con severidad, estado y remediación.

Referencia: `.specify/memory/constitution.md` (v1.1.0 — *Constitution de ManuBank Agentes*).

Estados posibles: `Abierta` · `Aceptada (temporal)` · `Mitigada` · `Cerrada`.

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

## SEC-001 — Datos de cuenta en claro hacia el LLM

- **Severidad**: Alta
- **Estado**: **Cerrada** (remediada en `008-tokenizacion-pii`, 2026-11-29)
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

## SEC-GATE-001 — Constitution gate no limpio en `001-consulta-cuentas`

- **Severidad**: Informativa (gobierno)
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-11-28

**Descripción**: El Constitution Check del plan `001-consulta-cuentas` **no queda limpio**: el
Principio III está en estado FAIL por la brecha SEC-001 aceptada. Se procede de forma consciente
bajo el **mecanismo de excepción documentada de la sección Gobierno** (justificación y alternativa
descartada). El gate volverá a estado limpio cuando se cierre SEC-001.

---

## SEC-002 — Tramo gateway→MCP sin token de aplicación (defensa por aislamiento de red)

- **Severidad**: Media
- **Estado**: Aceptada (temporal)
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

---

## SEC-003 — Datos de tarjeta en claro hacia el LLM

- **Severidad**: Alta
- **Estado**: **Cerrada** (remediada en `008-tokenizacion-pii`, 2026-11-29)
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

**Condición de uso**: Permitido **solo con datos y entornos de prueba** (`MANUBANK_CORE_FAKE=true`).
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

## SEC-004 — Datos de movimientos en claro hacia el LLM (incl. glosa como vector de inyección)

- **Severidad**: Alta
- **Estado**: Aceptada (temporal)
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

**Condición de uso**: Permitido **solo con datos y entornos de prueba** (`MANUBANK_CORE_FAKE=true`).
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

---

## SEC-005 — Tramo MCP→tokenización sin token de aplicación verificado (defensa por aislamiento de red)

- **Severidad**: Media
- **Estado**: Aceptada (temporal)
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

## SEC-006 — UI de Jaeger expuesta al host sin autenticación (solo entorno de prueba)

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

## SEC-007 — (condicional) Captura de contenido de mensajes/resultados en trazas del gateway

- **Severidad**: Alta (si se materializa)
- **Estado**: **No abierta** (pendiente de verificación en el spike/quickstart de `011`)
- **Feature / módulo**: `011-trazabilidad-llm-gateway`

**Descripción**: La clase T7-trazas (fuga por telemetría) está **mitigada por diseño** en `011`
(FR-017/FR-018: `remove:` de atributos sensibles, correlación por `conversacionId`, sin atributos de
contenido). Queda por **verificar en runtime** (tarea T015 del feature) que la versión fijada de
agentgateway **no** captura el contenido de prompts/respuestas por defecto. Si lo hiciera y no fuera
desactivable, se **abriría SEC-007** como brecha **Alta** bloqueante, con remediación = desactivar la
captura o filtrar el atributo. Mientras la verificación no esté hecha, trátese como riesgo abierto.

---

## SEC-008 — Descripción libre del reclamo en claro hacia el LLM (vector de inyección almacenado)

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

**Condición de uso**: Permitido **solo con datos y entornos de prueba** (`MANUBANK_CORE_FAKE=true`).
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

<!--
Plantilla para nuevas entradas:

## SEC-XXX — <título breve>
- **Severidad**: Baja | Media | Alta | Crítica
- **Estado**: Abierta | Aceptada (temporal) | Mitigada | Cerrada
- **Fecha de registro**: YYYY-MM-DD
- **Feature / módulo**: <id>
- **Principio incumplido**: <n.º y nombre> (y requisito de spec si aplica)

**Descripción**: ...
**Impacto**: ...
**Condición de uso**: ...
**Remediación comprometida**: ...
**Detección / verificación**: ...
-->
