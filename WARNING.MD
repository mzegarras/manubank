# ⚠️ WARNING — Registro de Brechas y Advertencias de Seguridad

Registro central de advertencias y brechas de seguridad del proyecto **ManuBank Agent**.
El objetivo rector del proyecto es **identificar brechas de seguridad**; este archivo es su
bitácora: toda brecha aceptada, suspensión de un principio de la constitución o advertencia
relevante se anota aquí, con severidad, estado y remediación.

Referencia: `.specify/memory/constitution.md` (v1.0.0).

Estados posibles: `Abierta` · `Aceptada (temporal)` · `Mitigada` · `Cerrada`.

---

## SEC-001 — Datos de cuenta en claro hacia el LLM

- **Severidad**: Alta
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-11-28
- **Feature / módulo**: `001-consulta-cuentas`
- **Principio incumplido**: II — No Exposición de Datos Sensibles al LLM (y spec FR-005).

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
- Pertenencia por JWT aguas arriba (Principio III, FR-003).
- El agente accede al MCP solo vía MCP Gateway (Principio IV).
- Auditoría de negocio sin PII (Principio V, FR-010).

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
Principio II está en estado FAIL por la brecha SEC-001 aceptada. Se procede de forma consciente
bajo el mecanismo de aceptación explícita de los Principios I y V. El gate volverá a estado
limpio cuando se cierre SEC-001.

---

## SEC-002 — Tramo gateway→MCP sin token de aplicación (defensa por aislamiento de red)

- **Severidad**: Media
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-11-29
- **Feature / módulo**: `002-gateway-agentgateway`
- **Principio incumplido**: IV — MCP Gateway como Frontera de Confianza (parcial: "la comunicación
  entre componentes MUST autenticarse con token de aplicación **y** JWT de usuario").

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
cumplan el Principio IV al pie de la letra.

**Detección / verificación**: Escenario E4 de `specs/002-gateway-agentgateway/quickstart.md`
documenta la brecha; tras remediar, una invocación directa al MCP desde la red interna sin token
de aplicación debe ser rechazada.

---

## SEC-003 — Datos de tarjeta en claro hacia el LLM

- **Severidad**: Alta
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-11-29
- **Feature / módulo**: `003-mcp-tarjetas`
- **Principio incumplido**: II — No Exposición de Datos Sensibles al LLM (y spec FR-007).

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
- Pertenencia por JWT aguas arriba (Principio III, FR-005).
- El agente accede al MCP de Tarjetas solo vía MCP Gateway, como segundo target (Principio IV,
  FR-014).
- Auditoría de negocio sin PII (Principio V, FR-013).

**Remediación comprometida**: Integrar el servicio de tokenización (`tokenizacion.yaml`) —
referencias opacas acotadas a la terna (sub, azp, conversacionId) que expiran con la conversación,
más enmascaramiento del PAN (`****1234`)— en el mismo módulo que cierre SEC-001. Al cerrarla se
restauran las invariantes INV-T1 / INV-MT1 (no PII), INV-MT3 (tokens por terna) e INV-MT4
(tokenización fuera del Gateway).

**Nota de gobierno**: El Constitution Check del plan `003-mcp-tarjetas` **no queda limpio** (el
Principio II está en FAIL por esta brecha), misma situación aceptada que **SEC-GATE-001**. Se
procede bajo el mecanismo de aceptación explícita de los Principios I y V; el gate vuelve a estado
limpio al cerrar SEC-003.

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
- **Principio incumplido**: II — No Exposición de Datos Sensibles al LLM (y spec FR-009).

**Descripción**: Por decisión explícita del usuario, esta iteración de la consulta de movimientos
(cuentas y tarjetas) **no integra el servicio de tokenización**. El origen devuelve los movimientos
**en claro**: referencia del producto (número de cuenta/tarjeta), **glosa**, **importe** y **saldo
resultante**, que llegan al contexto de Claude y potencialmente a sus trazas/registros. Es la misma
clase de brecha que **SEC-001** (cuentas) y **SEC-003** (tarjetas), ahora para movimientos.

**Impacto**: Exposición de PII en el contexto del LLM con **dos agravantes nuevos** respecto a
SEC-001/SEC-003: (1) la **glosa** es texto libre que revela comercio, lugar y hábitos de gasto
(mayor superficie de PII); (2) la glosa es un **vector de prompt injection almacenado** — texto no
confiable del origen renderizado en el contexto del LLM (amenaza **TM9** de
`specs/004-consulta-movimientos/research.md` §Threat Model). Amplía además el riesgo de TM1 (fuga de
PII), TM5 (prompt injection que exfiltra datos del contexto) y TM7 (fuga por logs/trazas).

**Condición de uso**: Permitido **solo con datos y entornos de prueba** (`MANUBANK_CORE_FAKE=true`).
No usar con datos reales de clientes mientras la brecha esté abierta.

**Controles que SÍ siguen vigentes** (no afectados por SEC-004):
- Pertenencia por JWT aguas arriba; la tool no acepta identificadores de producto (Principio III,
  FR-007).
- La capacidad se añade como **operación** de MCP ya publicados; **no** se añaden targets al
  gateway ni se expone el core/tokenización (Principio IV, FR-015).
- Auditoría de negocio sin PII: `operacion`, `num_items` y `periodo` (YYYY-MM), nunca glosa/saldo/
  importe/referencia (Principio V, FR-014).
- Una consulta = un mes calendario; periodo inválido/futuro no llega al core (TM8, FR-006).

**Remediación comprometida**: Integrar el servicio de tokenización (`tokenizacion.yaml`) —
referencias opacas acotadas a la terna (sub, azp, conversacionId) que expiran con la conversación,
más enmascaramiento de la referencia del producto (`****1234`)— en el mismo módulo que cierre
SEC-001/SEC-003. Para la glosa, además, evaluar **saneo/escape** del texto antes de exponerlo al
LLM (mitiga TM9). Al cerrarla se restauran las invariantes INV-MMV1 (no PII) e INV-MMV-TOK
(tokenización fuera del Gateway).

**Nota de gobierno**: El Constitution Check del plan `004-consulta-movimientos` **no queda limpio**
(el Principio II está en FAIL por esta brecha), misma situación aceptada que **SEC-GATE-001** y
**SEC-003**. Se procede bajo el mecanismo de aceptación explícita de los Principios I y V; el gate
vuelve a estado limpio al cerrar SEC-004.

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
