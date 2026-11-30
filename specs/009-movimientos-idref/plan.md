# Implementation Plan: Selector de movimientos por referencia opaca (`id_ref`)

**Branch**: `009-movimientos-idref` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/009-movimientos-idref/spec.md`

## Summary

Las tools de movimientos (de cuenta y de tarjeta) dejan de recibir un `numero` en claro y pasan a
recibir un **`id_ref`** (la referencia opaca que `consultar_cuentas`/`consultar_tarjetas` ya devuelven
desde `008`). El **MCP** (no el agente — Principio X) **resuelve** ese `id_ref` contra el servicio de
tokenización interno para obtener el número real, valida la pertenencia aguas arriba (defensa en
profundidad de `005`) y consulta el core acotado a ese producto. El número real es de uso interno;
nunca se devuelve al agente. Cierra el **gap funcional temporal** que dejó `008`.

Decisión clave de diseño (ver research D1/D2): el cliente de tokenización debe **distinguir** una
referencia que no resuelve (inexistente/ajena/otro tipo/expirada → **`no_pertenece`**, indistinguible)
de una caída del servicio (**`error_origen`**). Hoy `TokenizacionHttp.resolver` colapsa ambas en
`TokenizacionNoDisponible`; se introduce una excepción propia `ReferenciaNoValida` para separarlas.

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos `src.`).

**Primary Dependencies**: sin dependencias nuevas. Reutiliza el servicio y el cliente de `008`
(`src/shared/tokenizacion_cliente.py`, `src/tokenizacion/`), la pertenencia de `005`
(`shared/identificadores.normalizar_numero`) y la paginación de `007` (`shared/paginacion`).

**Storage**: N/A nuevo (el vault/Redis ya existe de `008`).

**Testing**: pytest + pytest-asyncio; fake-first (`TokenizacionFake` en memoria, reloj inyectado;
core fake). Sin red ni Redis en la puerta offline.

**Target Platform**: Linux (contenedores), igual que el resto.

**Project Type**: cambio **aditivo-modificativo** sobre MCP y tools existentes (sin módulos nuevos,
sin targets nuevos de Gateway, sin cambios en `docker-compose.yml`).

**Performance Goals**: cuando se usa el selector, se añade **un** round-trip interno de resolución al
vault; hereda el objetivo de `008` (p95 < 50 ms por operación de tokenización). Sin selector, sin
coste adicional.

**Constraints**: la resolución ocurre en el MCP (Principio X); el número resuelto nunca sale al
agente; respuesta **indistinguible** ante referencia no resoluble (anti-enumeración); auditoría sin
PII (nunca el `id_ref` ni el número); sin estados nuevos (reutiliza `no_pertenece`).

**Scale/Scope**: 2 handlers de movimientos + 2 tools del agente + 2 clientes MCP + 2 tools del
servidor MCP + el cliente de tokenización (resolver) + conftest + pruebas. Alcance = **solo el
selector (entrada)**; la salida de movimientos (referencia/glosa en claro) sigue bajo SEC-004.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Estado | Cómo se cumple / nota |
|-----------|--------|------------------------|
| I. System prompt mínimo | **PASS** | No se toca `system_prompt.md`; el cambio de selector no lo requiere. |
| II. Tools autodescriptivas | **PASS (con cambio)** | Las descripciones de las tools de movimientos cambian `numero` (número en claro) → `id_ref` (referencia opaca de una consulta previa). Dispara el gate de evals (IX). |
| III. Resultados `{estado,mensaje,datos}` | **PASS** | **Sin estados nuevos**: la no-resolución reutiliza `no_pertenece`. Se ajusta el **mensaje** de `no_pertenece` (invita a re-consultar) → gate de evals (IX). |
| IV. Identidad desde la sesión | **PASS** | El `id_ref` es selector, no identidad; la identidad sigue en el JWT. |
| V. Controles fuera del modelo | **PASS** | Resolución + pertenencia en código (MCP), no en el prompt. Pertenencia defensiva tras resolver (`005`). |
| VI. Datos no confiables | **N/A** | No se toca la glosa (sigue SEC-004); el `id_ref` es opaco y controlado. |
| VII. Normalización determinista | **PASS** | La comparación de pertenencia sigue usando `normalizar_numero` (sin coincidencias parciales). |
| VIII. Operaciones con efecto | **PASS** | Solo lectura. |
| IX. Evals obligatorias | **PASS (gate activo)** | Cambian descripciones y el mensaje de `no_pertenece` → se ajustan/añaden evals (datos de tercero / referencia no resoluble). |
| X. Frontera de confianza del Gateway | **PASS** | La resolución es **MCP→vault** por red privada; el vault no se publica. El agente solo manda el `id_ref` al MCP vía Gateway. |
| XI. Auditoría sin PII | **PASS** | Nunca se registra el `id_ref` ni el número resuelto; se mantiene `operacion`/`num_items`/`periodo`. |

**Re-check post-diseño (Fase 1)**: el diseño no introduce violaciones nuevas ni estados nuevos. La
separación de excepciones del cliente (D1) es interna. **GATE: PASS.**

**Brechas de seguridad afectadas (`WARNING.MD`, por ID):**

- **SEC-004** (movimientos en claro) → sigue **Abierta**. Se añade **nota aditiva [009]**: el selector
  de entrada pasa de número en claro (relajación de `005`) a **`id_ref` opaco** —mejora el lado de
  entrada—, pero la **salida** de movimientos (referencia + glosa) sigue en claro; SEC-004 no se
  cierra aquí. El número resuelto es interno y no se expone.
- **SEC-005** (MCP→vault sin token de aplicación verificado en prueba) → se **extiende** de hecho a la
  operación de **resolución** en los MCP de movimientos (misma clase, mismo entorno de prueba). Se
  anota en su ficha.

## Project Structure

### Documentation (this feature)

```text
specs/009-movimientos-idref/
├── plan.md
├── research.md          # D1 (taxonomía de excepciones del resolver) ... D6
├── data-model.md        # cambios de parámetro y orden del handler
├── quickstart.md        # validación offline + Docker
├── contracts/
│   ├── mcp.movimientos-idref.md     # INV-M* actualizados (resolver → pertenencia → core)
│   └── agent-tool.movimientos-idref.md  # INV-A* (selector id_ref; sin número en claro)
└── tasks.md             # (/speckit-tasks)
```

### Source Code (repository root)

```text
src/shared/tokenizacion_cliente.py   # (~) + excepción ReferenciaNoValida; resolver() distingue
                                     #     404 (no válida) de caída (TokenizacionNoDisponible)
src/tokenizacion/cliente_fake.py     # (~) resolver() traduce vault.TokenInvalido → ReferenciaNoValida

src/mcp_cuentas/
├── handlers/consultar_movimientos.py   # (~) param numero→id_ref; paso resolver (tipo "cuenta") antes de pertenencia
└── server.py                           # (~) tool param numero→id_ref; pasa _tokenizador al handler

src/mcp_tarjetas/
├── handlers/consultar_movimientos.py   # (~) ídem con tipo "tarjeta"
└── server.py                           # (~) ídem

src/agent/
├── tools/consultar_movimientos_cuenta.py    # (~) Entrada…: numero→id_ref + descripción
├── tools/consultar_movimientos_tarjeta.py   # (~) ídem
└── clients/mcp_cuentas_http.py, mcp_tarjetas_http.py  # (~) reenvían id_ref en vez de numero

src/shared/resultado.py              # (~) mensaje de `no_pertenece` ajustado (invita a re-consultar)

tests/
├── unit/test_tools_movimientos_numero.py        # (~) renombrar/ajustar a id_ref
├── contract/test_agent_tool_consultar_movimientos.py  # (~) schema: id_ref (no numero)
├── contract/test_mcp_movimientos.py             # (~) handler recibe tokenizador + id_ref
├── integration/test_pertenencia_movimientos.py  # (~) selector por id_ref (emitir→usar); no_pertenece
├── integration/test_movimientos_paginacion.py   # (~) si usa numero, pasar a id_ref
├── integration/test_movimientos_idref.py         # NUEVO: resolver OK, expirado/ajeno→no_pertenece, vault caído→error_origen
├── conftest.py                                  # (~) Mcp*Fake.consultar_movimientos_*: id_ref + tokenizador compartido
└── evals/…                                      # (~) caso "referencia no resoluble → no_pertenece" (IX)
```

**Structure Decision**: cambio **aditivo-modificativo** sobre componentes existentes; **no** se crean
módulos ni targets de Gateway ni se toca `docker-compose.yml`/`gateway/agentgateway/config.yaml`. El
único cambio transversal es la **taxonomía de excepciones del resolver** en
`shared/tokenizacion_cliente.py` (D1), reutilizable por futuras features que resuelvan `id_ref`.

## Phase 0: Outline & Research

Incógnitas/decisiones en `research.md`:

1. **D1 — Taxonomía de excepciones del resolver**: separar "referencia no resoluble" (`ReferenciaNoValida`,
   nueva excepción en `shared`) de "servicio no disponible" (`TokenizacionNoDisponible`), para que el
   handler mapee la primera a `no_pertenece` y la segunda a `error_origen`. Incluye cómo lo expresan
   el cliente Http (404 → `ReferenciaNoValida`) y el Fake (traducir `vault.TokenInvalido`).
2. **D2 — Mapeo de resultados** del handler: `ReferenciaNoValida`/pertenencia fallida → `no_pertenece`
   (indistinguible); caída del vault → `error_origen`; y el ajuste del **mensaje** de `no_pertenece`.
3. **D3 — Renombre `numero`→`id_ref`** (supersede `005`) en tool del agente, cliente MCP, tool del
   servidor MCP y handler; impacto en pruebas.
4. **D4 — Pertenencia defensiva** tras resolver (se conserva la validación de `005` con el número
   resuelto).
5. **D5 — `tipo` por tool** en la resolución (`cuenta`/`tarjeta`) y comportamiento ante `id_ref` del
   tipo equivocado (resuelve pero falla pertenencia ⇒ `no_pertenece`).
6. **D6 — Rendimiento** del round-trip adicional (hereda p95<50 ms) y nota de SEC-005 para resolución.

**Output**: `research.md` sin incógnitas abiertas.

## Phase 1: Design & Contracts

1. **`data-model.md`**: el cambio de parámetro (`numero: str|None` → `id_ref: str|None`) en las cuatro
   capas; el **orden fijo actualizado del handler** (validar JWT → periodo → **resolver id_ref** →
   pertenencia → core → paginar → auditar → devolver); y la taxonomía de excepciones del cliente.

2. **`contracts/`**:
   - `mcp.movimientos-idref.md`: INV-M* actualizados — resolver en el MCP, no-resolución ⇒
     `no_pertenece` indistinguible, número resuelto nunca en la salida, auditoría sin `id_ref`/número.
   - `agent-tool.movimientos-idref.md`: INV-A* — la tool acepta `id_ref` (no `numero`); ningún número
     en claro como entrada ni salida del selector; sin estados nuevos; prompt intacto.

3. **`quickstart.md`**: validación offline (emitir id_ref vía consulta de cuentas → pedir movimientos
   con ese id_ref → ok; id_ref inventado/expirado → `no_pertenece`; vault caído → `error_origen`) y
   nota Docker (resolución MCP→vault por red privada).

### Paso de mantenimiento (final de la fase)

Actualizar `CLAUDE.md` con las decisiones de diseño transversales de esta feature, una línea por
decisión, con referencia `[009]` (p. ej.: las tools de movimientos reciben `id_ref` y el MCP lo
resuelve —no el agente—; `shared/tokenizacion_cliente.py` distingue `ReferenciaNoValida` de
`TokenizacionNoDisponible`; no-resolución ⇒ `no_pertenece`; supersede el `numero` en claro de `005`).
Solo información transversal y reutilizable por futuras features.

## Complexity Tracking

> Sin violaciones de la constitución que justificar. No se añaden módulos, dependencias, redes ni
> targets de Gateway. El único añadido transversal es una excepción (`ReferenciaNoValida`) en el
> cliente de tokenización, necesaria para cumplir el mapeo clarificado (no-resolución ⇒ `no_pertenece`
> vs. caída ⇒ `error_origen`) sin inventar estados nuevos.
