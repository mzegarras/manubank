# Implementation Plan: `id_ref` obligatorio en las consultas de movimientos

**Branch**: `015-movimientos-idref-obligatorio` | **Date**: 2026-12-02 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/015-movimientos-idref-obligatorio/spec.md`

## Summary

Las tools de movimientos (de cuenta y de tarjeta) pasan a exigir el **`id_ref` como parámetro
obligatorio**. Se **elimina** el camino "sin selector = todos los productos" (herencia de `005`/`007`,
hecho opcional en `009`): toda consulta de movimientos queda acotada a un **único producto** cuya
referencia opaca el agente obtuvo en una consulta previa de cuentas/tarjetas. Las preguntas
transversales (p. ej. "¿tengo cargos duplicados?") se resuelven **producto a producto** (una consulta
por `id_ref`), con el recorrido listar→consultar reflejado en la traza.

Enfoque técnico: el schema que ve el LLM se deriva de la firma del `@mcp.tool()` menos `jwt_usuario`
(`[012]`), así que **quitar el valor por defecto de `id_ref`** en ambas tools del servidor MCP lo marca
`required` en el JSON Schema sin tocar el agente. En el handler, el `id_ref` deja de ser condicional:
ausente/vacío ⇒ `no_pertenece` **indistinguible** (anti-enumeración), nunca el camino "todos". Se
reutiliza toda la maquinaria de `009` (resolución en el MCP, pertenencia aguas arriba, taxonomía
`ReferenciaNoValida`/`TokenizacionNoDisponible`) y la paginación de `007`, ahora **por producto**.

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos `src.`).

**Primary Dependencies**: ninguna nueva. Reutiliza el servicio/cliente de tokenización de `008`, la
resolución de `id_ref` de `009`, la pertenencia de `005` (`shared/identificadores.normalizar_numero`) y
la paginación de `007` (`shared/paginacion`). El derivado de schema vive en `shared/esquema_tool.py`
(`excluir_identidad` solo elimina `jwt_usuario`; **deja** `id_ref` en `required`).

**Storage**: N/A nuevo (vault/Redis ya existen).

**Testing**: pytest + pytest-asyncio; fake-first (`TokenizacionFake`, core fake, reloj inyectado). Sin
red ni Redis en la puerta offline.

**Target Platform**: Linux (contenedores).

**Project Type**: cambio **modificativo** sobre MCP y tools existentes. **Sin** módulos nuevos, **sin**
targets de Gateway, **sin** cambios en `docker-compose.yml` ni `gateway/agentgateway/config.yaml`.

**Performance Goals**: sin cambios respecto a `009`. La resolución del vault pasa a ejecutarse en
**todas** las consultas de movimientos (antes solo con selector), un round-trip interno (p95 < 50 ms,
heredado de `008`). A cambio, cada consulta trae **menos** movimientos (un producto), reduciendo carga
hacia el LLM.

**Constraints**: `id_ref` requerido en el schema visible; sin estados nuevos (reutiliza
`no_pertenece`); resolución en el MCP (Principio X); número resuelto nunca sale al agente; respuesta
**indistinguible** ante referencia ausente/no resoluble (anti-enumeración); auditoría sin PII; system
prompt intacto (Principio I).

**Scale/Scope**: 2 tools del servidor MCP + 2 handlers + 2 tools del agente (solo descripción, sin
cambios de lógica) + conftest + pruebas (contrato, integración, evals). Alcance = **solo la
obligatoriedad del selector (entrada)**; la salida de movimientos (referencia/glosa en claro) sigue
bajo **SEC-004**.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Estado | Cómo se cumple / nota |
|-----------|--------|------------------------|
| I. System prompt mínimo | **PASS** | No se toca `system_prompt.md`; la obligatoriedad vive en el schema/descripción de la tool. |
| II. Tools autodescriptivas | **PASS (con cambio)** | Las descripciones cambian `id_ref` opcional→**requerido** y guían el flujo transversal (consultar por producto). Dispara el gate de evals (IX). |
| III. Resultados `{estado,mensaje,datos}` | **PASS** | **Sin estados nuevos**: ausente/no resuelve ⇒ `no_pertenece` (reutilizado). Mensaje de `no_pertenece` sin cambios respecto a `009`. |
| IV. Identidad desde la sesión | **PASS** | El `id_ref` es selector, no identidad; la identidad sigue en el JWT. |
| V. Controles fuera del modelo | **PASS** | La obligatoriedad y el mapeo del ausente se garantizan en **código** (schema + handler), no en el prompt. |
| VI. Datos no confiables | **N/A** | No se toca la glosa (sigue SEC-004); el `id_ref` es opaco. |
| VII. Normalización determinista | **PASS** | Pertenencia con `normalizar_numero` (sin coincidencias parciales), sin cambios. |
| VIII. Operaciones con efecto | **PASS** | Solo lectura. |
| IX. Evals obligatorias | **PASS (gate activo)** | Cambian descripciones → se añade eval **estructural** (`id_ref` requerido en el schema visible) y eval de **comportamiento** (duplicados ⇒ una consulta por producto). |
| X. Frontera de confianza del Gateway | **PASS** | Resolución **MCP→vault** por red privada, sin cambios; el vault no se publica. |
| XI. Auditoría sin PII | **PASS** | Nunca se registra el `id_ref` ni el número resuelto; `operacion`/`num_items`/`periodo` intactos. |

**Re-check post-diseño (Fase 1)**: el diseño no introduce estados nuevos, módulos, redes ni targets.
El único cambio de superficie es un parámetro que pasa de opcional a requerido y una rama del handler
que deja de existir (el "todos"). **GATE: PASS.**

**Brechas de seguridad afectadas (`WARNING.MD`, por ID):**

- **SEC-004** (movimientos en claro) → sigue **Abierta**. Nota aditiva **[015]**: este feature la
  **mitiga parcialmente** (cada respuesta de movimientos se limita a **un** producto, reduciendo la PII
  —referencias y glosas en claro— expuesta por respuesta), pero **no la cierra** (la salida sigue en
  claro y sin saneo de glosa). Su cierre completo sigue siendo un feature de seguimiento.
- **SEC-005** (MCP→vault sin token de aplicación verificado en prueba) → la resolución ahora corre en
  **todas** las consultas de movimientos (antes solo con selector); misma clase, mismo entorno de
  prueba. Se anota de forma aditiva; **no** abre brecha nueva.

## Project Structure

### Documentation (this feature)

```text
specs/015-movimientos-idref-obligatorio/
├── plan.md
├── research.md          # D1..D6 (schema requerido, handler del ausente, descripciones, supersesión, tests, seguridad)
├── data-model.md        # firma requerida y orden del handler sin la rama "todos"
├── quickstart.md        # validación offline + Docker
├── contracts/
│   ├── mcp.movimientos-idref-obligatorio.md      # INV-M* (id_ref requerido; ausente ⇒ no_pertenece)
│   └── agent-tool.movimientos-idref-obligatorio.md # INV-A* (schema: id_ref requerido)
├── checklists/requirements.md
└── tasks.md             # (/speckit-tasks)
```

### Source Code (repository root)

```text
src/mcp_cuentas/
├── server.py                           # (~) tool consultar_movimientos_cuenta_tool: id_ref sin default (requerido) + descripción
└── handlers/consultar_movimientos.py   # (~) id_ref: str (requerido); `if not id_ref` ⇒ no_pertenece; se elimina la rama "numero=None=todos"

src/mcp_tarjetas/
├── server.py                           # (~) ídem para tarjeta
└── handlers/consultar_movimientos.py   # (~) ídem

src/agent/
├── tools/consultar_movimientos_cuenta.py    # (sin cambios de lógica; descripción/schema vienen del MCP [012])
└── tools/consultar_movimientos_tarjeta.py   # (sin cambios de lógica)

tests/
├── contract/test_agent_tool_consultar_movimientos.py  # (~) schema: id_ref en `required`
├── contract/test_mcp_movimientos.py                   # (~) handler exige id_ref; ausente ⇒ no_pertenece
├── integration/test_consulta_movimientos.py           # (~) pasar id_ref (emitido vía cuentas/tarjetas) donde antes se omitía
├── integration/test_movimientos_periodos.py           # (~) ídem
├── integration/test_movimientos_paginacion.py         # (~) ídem (paginación por producto)
├── integration/test_pertenencia_movimientos.py        # (~) añadir caso id_ref ausente ⇒ no_pertenece
├── integration/test_movimientos_idref.py              # (~) sin regresión en resolver OK / no_pertenece / error_origen
├── integration/test_sec004_datos_en_claro.py          # (~) si consulta sin id_ref, pasar id_ref (xfail objetivo intacto)
├── evals/estructurales/test_movimientos_idref.py      # (~)/NUEVO: `id_ref` figura como requerido en el schema visible
├── evals/comportamiento/…                             # NUEVO: "duplicados" ⇒ una consulta de movimientos por producto
└── conftest.py                                        # (~) Mcp*Fake.consultar_movimientos_*: id_ref requerido
```

**Structure Decision**: cambio **modificativo** sobre componentes existentes de `004`/`007`/`009`. No
se crean módulos, dependencias, redes ni targets de Gateway; no se toca `docker-compose.yml` ni la
config del Gateway. Las tools del **agente** no cambian de lógica: su schema/descripción provienen del
MCP (`[012]`), así que basta tocar el servidor MCP y el handler.

## Phase 0: Outline & Research

Decisiones en `research.md`:

1. **D1 — Cómo volver `id_ref` requerido en el schema visible**: quitar el valor por defecto (`= None`)
   en la firma del `@mcp.tool()` y **reordenar** `id_ref` junto a `jwt_usuario` (ambos sin default,
   antes de los parámetros con default) para no romper la regla de Python de orden de argumentos. MCP
   lo marca en `required`; `excluir_identidad` solo quita `jwt_usuario`, dejando `id_ref` requerido para
   el LLM. Sin código nuevo en el agente.
2. **D2 — Comportamiento del handler ante `id_ref` ausente/vacío**: se **elimina** la rama condicional
   `if id_ref:`; el handler exige `id_ref` y, si llega ausente/vacío (`if not id_ref`), responde
   `no_pertenece` indistinguible **sin** consultar el core. Desaparece la ruta `numero=None` (todos) en
   estos handlers. Reutiliza el estado existente (sin estados nuevos).
3. **D3 — Descripciones de las tools**: reflejar que `id_ref` es obligatorio y proviene de una consulta
   previa; para preguntas transversales (duplicados, resumen), indicar que se consulte **cada producto**
   por su `id_ref`. Dispara el gate de evals (IX).
4. **D4 — Supersesión de `009`/`007`**: este feature supersede `009` FR-001 (opcional) y FR-009 ("sin
   `id_ref` = todos") y el default "ver todas" de `007`. Se actualizan las notas de esas specs y de
   CLAUDE.md al cerrar; el escenario de `009` "sin id_ref ⇒ todos" deja de aplicar.
5. **D5 — Estrategia de migración de pruebas**: los tests que dependían de "sin `id_ref` = todos" pasan
   a (a) emitir un `id_ref` (vía la consulta fake de cuentas/tarjetas) y usarlo, o (b) afirmar el nuevo
   `no_pertenece`. Se añade eval estructural (`id_ref` requerido) y de comportamiento (duplicados ⇒
   fan-out por producto).
6. **D6 — Seguridad**: nota aditiva SEC-004 (mitigación parcial, no cierre) y SEC-005 (resolución en
   todas las consultas, misma clase). Sin brecha nueva.

**Output**: `research.md` sin incógnitas abiertas.

## Phase 1: Design & Contracts

1. **`data-model.md`**: la firma de las tools de movimientos (`id_ref: str` **requerido**, reordenado) y
   el **orden fijo del handler** actualizado — `validar JWT → periodo → exigir id_ref (ausente ⇒
   no_pertenece) → resolver id_ref → pertenencia → core → paginar → auditar → devolver` (desaparece la
   bifurcación "sin selector ⇒ todos").

2. **`contracts/`**:
   - `mcp.movimientos-idref-obligatorio.md`: INV-M* — `id_ref` requerido; ausente/vacío ⇒ `no_pertenece`
     indistinguible sin tocar el core; resto de INV-M de `009` intactos (resolución, pertenencia, valor
     interno, auditoría sin PII, sin estados nuevos).
   - `agent-tool.movimientos-idref-obligatorio.md`: INV-A* — el schema visible declara `id_ref` en
     `required`; la descripción guía el flujo transversal por producto; prompt intacto; sin número en
     claro ni estados nuevos.

3. **`quickstart.md`**: validación offline (listar cuentas → obtener `id_ref` → movimientos con ese
   `id_ref` ⇒ ok; movimientos **sin** `id_ref` ⇒ el schema lo rechaza / handler ⇒ `no_pertenece`;
   duplicados ⇒ una consulta por producto) y nota Docker (resolución MCP→vault por red privada).

### Paso de mantenimiento (final de la fase)

Actualizar `CLAUDE.md` con las decisiones transversales de esta feature, una línea por decisión, con
referencia `[015]` (p. ej.: el `id_ref` es **obligatorio** en las tools de movimientos —supersede la
opcionalidad de `009` y el default "todos" de `007`—; sin selector no hay consulta de movimientos; un
`id_ref` ausente/vacío ⇒ `no_pertenece` indistinguible; preguntas transversales se resuelven por
producto). Solo información transversal y reutilizable por futuras features; asegúrate de que lo es.

## Complexity Tracking

> Sin violaciones de la constitución que justificar. No se añaden módulos, dependencias, redes ni
> targets de Gateway. El cambio **retira** una rama de comportamiento (el "todos") y endurece un
> parámetro de opcional a requerido, reutilizando la maquinaria de `009`.
