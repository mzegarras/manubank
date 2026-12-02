# Research: `id_ref` obligatorio en las consultas de movimientos

Decisiones de diseño (Fase 0). Formato: Decisión / Razón / Alternativas descartadas.

## D1 — Cómo volver `id_ref` requerido en el schema que ve el LLM

**Decisión**: en la firma del `@mcp.tool()` de `consultar_movimientos_cuenta_tool` y
`consultar_movimientos_tarjeta_tool`, quitar el valor por defecto de `id_ref` (de
`id_ref: Annotated[str | None, Field(...)] = None` a `id_ref: Annotated[str, Field(...)]`, sin
default) y **reordenarlo** para que quede junto a `jwt_usuario` (ambos sin default) antes de los
parámetros con default (`anio`, `mes`, `tipo`, `desde`). MCP genera el `input_schema` desde la firma y
lo marca en `required`; `shared/esquema_tool.excluir_identidad` solo elimina `jwt_usuario`, dejando
`id_ref` como requerido en el schema visible. El wrapper del agente (`tools/fabrica.py`) no cambia:
sigue derivando descripción/schema del MCP (`[012]`).

**Razón**: la fuente única del schema es el MCP (Principio II / `[012]`); tocar solo la firma del
servidor propaga la obligatoriedad al LLM sin código nuevo en el agente. Python exige que los
argumentos sin default precedan a los que tienen default, de ahí el reorden.

**Alternativas descartadas**:
- **Keyword-only requerido** (`def f(jwt_usuario, *, ..., id_ref, desde=0)`): válido en Python, pero el
  reorden explícito es más legible y evita depender de que el decorador MCP trate bien kw-only.
- **Validar la obligatoriedad solo en el handler** (dejar el schema opcional): rechazada — el LLM no
  vería el requisito en el schema (incumple que el contrato lo exprese, Principio II) y seguiría
  intentando el camino "todos".

## D2 — Comportamiento del handler ante `id_ref` ausente o vacío

**Decisión**: eliminar la bifurcación actual `if id_ref:` (que saltaba a "todos los productos"). El
handler pasa a exigir `id_ref`: si llega ausente o vacío (`if not id_ref`), audita y responde
**`no_pertenece`** indistinguible **sin** consultar el core; si viene, resuelve siempre (como `009`).
Desaparece la llamada al core con `numero=None` desde estos handlers (la firma del core que acepta
`numero=None` se conserva, pero ya no se alcanza por esta vía).

**Razón**: con `id_ref` requerido en el schema el LLM siempre debería enviarlo, pero el handler no debe
reintroducir la señal "todos" ante un vacío. Mapear ausente/vacío a `no_pertenece` mantiene la
respuesta **indistinguible** (anti-enumeración, coherente con `009` FR-005) y **no** añade estados
nuevos (Principio III).

**Alternativas descartadas**:
- **Nuevo estado `selector_requerido`**: rechazada — viola la preferencia de no introducir estados
  nuevos y crea una señal distinguible explotable para enumerar.
- **Lanzar excepción de validación**: rechazada — rompería la forma `{estado, mensaje, datos}` y
  expondría un camino de error distinto.

## D3 — Descripciones de las tools de movimientos

**Decisión**: actualizar el docstring y el `Field(description=...)` de `id_ref` en ambas tools: el
`id_ref` es **obligatorio** y proviene del `id_ref` que devolvió una consulta previa de
cuentas/tarjetas; para preguntas transversales (duplicados, resumen de gastos), consultar **cada
producto** por su `id_ref`. Se retira la frase "omítelo para ver todas sus cuentas/tarjetas".

**Razón**: la descripción es la fuente de guía por-capacidad (Principio II); el system prompt no se
toca (Principio I). El cambio de descripción dispara el gate de evals (Principio IX).

**Alternativas descartadas**: documentar el flujo en el system prompt — rechazada (violaría Principio I,
que prohíbe nombrar tools/parámetros en el prompt).

## D4 — Supersesión de `009` y `007`

**Decisión**: este feature **supersede** `009` FR-001 (selector opcional) y FR-009 ("sin `id_ref` =
todos los productos") y el default "ver todas" heredado de `007`. Al cerrar, se actualizan las notas de
`009`/`007` (y `005` donde aplique) y las líneas de CLAUDE.md. El escenario de aceptación de `009`
"sin id_ref ⇒ todos" deja de aplicar; su maquinaria (resolución, pertenencia, taxonomía de excepciones)
se **conserva** intacta.

**Razón**: mantener coherencia de contratos e invariantes; evitar que la documentación siga afirmando
un comportamiento retirado.

**Alternativas descartadas**: mantener ambas rutas (opcional + obligatoria por flag) — rechazada:
reintroduce la superficie de "todos" que el feature busca cerrar y complica el contrato.

## D5 — Estrategia de migración de pruebas

**Decisión**: los tests que dependían de "sin `id_ref` = todos los productos" migran a:
(a) emitir un `id_ref` a través de la consulta fake de cuentas/tarjetas y usarlo en la consulta de
movimientos; o (b) afirmar el nuevo comportamiento `no_pertenece` cuando se omite el selector. Se añade
una eval **estructural** que verifica que `id_ref` figura en `required` del schema visible, y una eval
de **comportamiento** (omitida sin `ANTHROPIC_API_KEY`) que verifica que "¿tengo cargos duplicados?"
produce **una** consulta de movimientos por producto y ninguna agregada.

**Razón**: cubrir los escenarios de aceptación del spec (US1, US2, US3) y los obligatorios de la
constitución; la eval estructural es la puerta automática ante el cambio de schema/descripción.

**Alternativas descartadas**: borrar los tests del camino "todos" — rechazada: se reconvierten para
cubrir el nuevo flujo y el caso defensivo del ausente.

## D6 — Seguridad

**Decisión**: anotar de forma **aditiva** en `WARNING.MD`:
- **SEC-004** sigue Abierta; nota `[015]`: mitigación parcial (cada respuesta de movimientos se limita a
  un producto ⇒ menos referencias/glosas en claro por respuesta), sin cierre (salida en claro y glosa
  sin saneo).
- **SEC-005**: la resolución MCP→vault pasa a ejecutarse en **todas** las consultas de movimientos
  (antes solo con selector); misma clase, mismo entorno de prueba; sin brecha nueva.

**Razón**: dejar registrado el impacto de seguridad del cambio sin sobre-afirmar cierres.

**Alternativas descartadas**: afirmar que mitiga/cierra SEC-004 — rechazada: la salida sigue en claro;
solo se reduce el volumen por respuesta.
