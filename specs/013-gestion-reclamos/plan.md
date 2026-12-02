# Implementation Plan: Presentar y consultar reclamos del cliente

**Branch**: `013-gestion-reclamos` | **Date**: 2026-12-01 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/013-gestion-reclamos/spec.md`

## Summary

Primera **operación con efecto** del proyecto. Un MCP nuevo `src/mcp_reclamos/` se publica como
**target adicional** del agentgateway (caso (a), como `003`) y expone **tres tools**: la escritura en
**dos pasos** `preparar_reclamo` → `presentar_reclamo` y la lectura `consultar_reclamos`. El Principio
VIII se materializa en código: `preparar_reclamo` valida la pertenencia y **emite un token de
confirmación de un solo uso** (CSPRNG, vida corta, ligado a la terna) junto al detalle; el asistente
confirma con el cliente; `presentar_reclamo` crea el reclamo **solo** con un token válido. El token es
a la vez el **gate de confirmación** verificable en código y la **clave de idempotencia** (mapa
token→folio; replay devuelve el mismo folio).

El movimiento reclamado se identifica por un **id de movimiento no sensible** (decisión Q4): viaja en
claro como argumento y en la salida, **sin** tokenización ni `id_ref`/vault. Como hoy **no existe** un
id de movimiento, se **ajusta `004`** para exponer `id_movimiento` en la salida de
`consultar_movimientos_*`. La pertenencia se valida **aguas arriba** (el movimiento debe pertenecer al
`sub`); inexistente o ajeno ⇒ `no_pertenece` **indistinguible** (anti-enumeración). El **número del
producto** (cuenta/tarjeta) no se expone en ninguna respuesta de esta feature; por eso el MCP de
reclamos **no usa el vault** y vive solo en `manubank-interna`.

Brecha nueva: la **descripción libre** del cliente es PII potencial y vector de inyección almacenado
(clase SEC-004). Se trata como dato (Principio VI, FR-010) y se registra como **SEC-008** (aceptada,
entorno de prueba). Se extiende **SEC-002** al nuevo target (tramo gateway→MCP sin token de aplicación
verificado en prueba).

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos con prefijo `src.`).

**Primary Dependencies**: LangChain 1.x (`create_agent`, `StructuredTool`); `langchain-anthropic` +
Claude; MCP `mcp` 2.x (`MCPServer`, `streamable_http_client` + `ClientSession`); `pydantic`; `httpx`;
`pyjwt`. **Sin dependencias nuevas.** Reutiliza `src/shared` (seguridad, auditoría, resultado,
esquema_tool) y el patrón de core fake. **No** usa `src/tokenizacion` ni el cliente de tokenización.

**Storage**: Reclamos en el core (fuente de verdad; en pruebas `CoreReclamosFake` en memoria). El
**almacén de tokens de confirmación** es estado **interno del MCP** (en memoria, inyectable, con reloj
y fábrica de tokens inyectados para determinismo en pruebas); no es el vault.

**Testing**: pytest (unit, contract, integration) + evals estructurales y de comportamiento, con
dobles (`CoreReclamosFake`, `McpReclamosClientFake`), emisor de JWT de prueba, reloj fijo y fábrica de
tokens determinista; no requiere Claude ni red.

**Target Platform**: Servicios backend en Linux vía Docker Compose. El MCP de Reclamos se suma como
**tercer/siguiente target** del agentgateway, en `manubank-interna`, sin puerto de host.

**Project Type**: Servicio backend agéntico (agente LangChain + servidor MCP) tras el MCP Gateway.
Cambio **aditivo**: módulo nuevo + target nuevo (toca `gateway/agentgateway/config.yaml` y
`docker-compose.yml`, a diferencia de `004`), más un **ajuste aditivo** de `004` (exponer
`id_movimiento`).

**Performance Goals**: la escritura añade **un** round-trip extra por diseño (preparar + presentar)
para la confirmación; p95 por operación (gateway→MCP→core, sin el LLM) < 2 s.

**Constraints** (constitución v1.1.0, **sin suspensiones** esta vez): confirmación verificable en
código antes de crear (VIII); idempotencia por token (VIII); pertenencia aguas arriba e identidad no
parametrizable (IV/V); respuesta indistinguible ante selector no perteneciente (anti-enumeración);
descripción tratada como dato no confiable (VI); auditoría sin PII (XI); el número del producto nunca
sale al agente (X); sin tokenización en esta feature (el id de movimiento no es sensible).

**Scale/Scope**: 1 módulo MCP nuevo (3 handlers + almacén de tokens + core client) + 3 tools del
agente + registro en el gateway y compose + ajuste de `004` (2 MCP) + ampliación aditiva de
`shared/auditoria.py` y `shared/resultado.py` + conftest + pruebas (incl. **nuevo test del Principio
VIII** y nuevas evals). Volumen de piloto.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Evaluado contra `.specify/memory/constitution.md` **v1.1.0** (11 principios).

| Principio | Estado | Cómo se cumple / nota |
|-----------|--------|------------------------|
| I. System prompt mínimo | **PASS (con cambio)** | Se añade **una** política transversal de "confirmar antes de ejecutar operaciones con efecto", **sin nombrar tools** ni estados. Dispara el gate de evals (IX). |
| II. Tools autodescriptivas | **PASS** | Tres descripciones nuevas (docstrings) en términos del contrato `{estado,mensaje,datos}`; guía por-parámetro en `Annotated[...Field]`; `jwt_usuario` no documentado. |
| III. Resultados `{estado,mensaje,datos}` | **PASS** | Estados **aditivos** `reclamo_creado`/`sin_reclamos`; se reutilizan `no_pertenece`/`no_autenticado`/`error_origen`. Resultado vacío = `sin_reclamos` (no lista vacía). |
| IV. Identidad desde la sesión | **PASS** | `jwt_usuario` fuera del schema; id de movimiento y folio son **selectores**, no identidad. |
| V. Controles fuera del modelo | **PASS** | Pertenencia, validación del token y creación en código (MCP), no en el prompt. |
| VI. Datos no confiables | **PASS (con gap SEC-008)** | La descripción se entrega delimitada y **nunca** como instrucción, al crearla y al leerla (FR-010). Residual: es PII libre en el contexto del LLM → **SEC-008** (Media, aceptada), no un FAIL duro (es texto del propio cliente en su sesión). |
| VII. Normalización determinista | **PASS** | `motivo` de enum cerrado; `estado` del reclamo normalizado a conjunto fijo (`…|no disponible`) en la tool; ausencia ⇒ "no disponible" explícito. |
| VIII. Operaciones con efecto | **PASS (primera vez activo)** | Spec propio + escenarios; **confirmación verificable en código** vía token de un solo uso emitido por `preparar_reclamo`; **idempotencia** por token (token→folio); **auditoría** de la confirmación (token consumido) y del folio. Se **crea** el test automático del Principio VIII (no existía). |
| IX. Evals obligatorias | **PASS (gate activo)** | Cambian prompt + descripciones + estados ⇒ se añaden evals: flujo de confirmación, descripción inyectada, movimiento/folio de tercero, falla de origen. |
| X. Frontera de confianza del Gateway | **PASS** | MCP nuevo = target nuevo; core **no** publicado; el MCP vive en `manubank-interna` (no necesita `manubank-vault`). El número del producto es interno. Extiende **SEC-002** (gateway→MCP sin token de app en prueba). |
| XI. Auditoría sin PII | **PASS** | `operacion`/`resultado`/`num_items` + `referencia` (folio, no PII) e identidad **hasheada**; nunca descripción, número del producto ni `sub` en claro. |

**Re-check post-diseño (Fase 1)**: el diseño **no introduce violaciones nuevas** ni suspende ningún
principio. **GATE: PASS** (limpio; SEC-008 es un gap aceptado registrado, no un FAIL duro, a diferencia
de SEC-003/004). SEC-002 se extiende al nuevo target por herencia.

**Brechas de seguridad afectadas (`WARNING.MD`, por ID):**

- **SEC-008 (NUEVA, Media, Aceptada temporal)**: la **descripción libre** del cliente es PII potencial
  y **vector de prompt injection almacenado** (clase SEC-004 / TM9). Mitigación en esta feature:
  tratarla como dato (Principio VI, FR-010). Remediación comprometida: saneo/escape + minimización +
  evaluar no leerla de vuelta como instrucción. Solo entorno de prueba.
- **SEC-002 (existente, se extiende)**: el tramo **gateway→MCP de Reclamos** no verifica el token de
  aplicación en prueba (apoyo en aislamiento de red). Misma clase y remediación que SEC-002; se añade
  nota aditiva [013].

## Project Structure

### Documentation (this feature)

```text
specs/013-gestion-reclamos/
├── plan.md              # Este archivo (/speckit-plan)
├── research.md          # Fase 0: D1–D8 + Threat Model (Principio I)
├── data-model.md        # Fase 1: entidades, estados, orden de handlers, token
├── quickstart.md        # Fase 1: escenarios E1–E8 de validación
├── contracts/
│   ├── mcp.reclamos.md            # INV-MR* (los tres handlers + token)
│   └── agent-tool.reclamos.md     # INV-AR* (tres tools; jwt fuera; dos pasos)
└── tasks.md             # Fase 2 (/speckit-tasks — NO creado aquí)
```

### Source Code (repository root)

```text
src/mcp_reclamos/                         # [NUEVO] MCP de Reclamos (nuevo target del gateway)
├── server.py                             # 3 tools: preparar_/presentar_/consultar_reclamos_tool
│                                         #   jwt_usuario sin Annotated; _señalar_error_origen; run()
├── models.py                             # Reclamo (interno), ResumenReclamo (expuesto),
│                                         #   Borrador, enums Motivo / EstadoReclamo, RespuestaReclamo
├── almacen_tokens.py                     # AlmacenTokensEnMemoria: CSPRNG, TTL, terna, token→folio
├── handlers/
│   ├── preparar_reclamo.py               # JWT → buscar_movimiento + pertenencia → emitir token+detalle → auditar
│   ├── presentar_reclamo.py              # JWT → validar/consumir token → crear_reclamo (idempotente) → auditar
│   └── consultar_reclamos.py             # JWT → core.reclamos_del_usuario(folio?) → ResumenReclamo[] → auditar
├── clients/
│   └── core_reclamos.py                  # CoreReclamosClient (Protocol) + Http + Fake
└── docker/
    └── Dockerfile                        # build context = raíz (comparte src/shared y pyproject)

src/mcp_cuentas/                          # [MODIF] ajuste 004: exponer id_movimiento (no sensible)
├── models.py                             #   + id_movimiento en el movimiento
├── handlers/consultar_movimientos.py     #   incluye id_movimiento en la salida
└── clients/core_cuentas.py               #   el fake asigna id_movimiento a los movimientos demo
src/mcp_tarjetas/                         # [MODIF] ídem para tarjetas
├── models.py
├── handlers/consultar_movimientos.py
└── clients/core_tarjetas.py

src/shared/
├── auditoria.py                          # [MODIF] Resultado += reclamo_creado, sin_reclamos; + referencia (folio) opcional
└── resultado.py                          # [MODIF] MENSAJES de la capacidad "reclamos"; a_resultado soporta el caso

src/agent/
├── app.py                                # [MODIF] construir_agente registra las 3 tools nuevas
├── prompts/system_prompt.md              # [MODIF] + política de confirmación de operaciones con efecto
└── tools/
    ├── preparar_reclamo.py               # [NUEVO] wrapper routing (constantes + construir_tool_mcp)
    ├── presentar_reclamo.py              # [NUEVO] ídem
    └── consultar_reclamos.py             # [NUEVO] ídem
                                          #   (cliente genérico McpGatewayHttp [012]: sin cliente por-target)

gateway/agentgateway/config.yaml          # [MODIF] añade target mcp-reclamos
docker-compose.yml                        # [MODIF] servicio mcp-reclamos en manubank-interna (sin puerto, sin vault)

tests/
├── conftest.py                           # [MODIF] CoreReclamosFake, McpReclamosClientFake, demo reclamos,
│                                         #   id_movimiento en movimientos demo, reloj + fábrica de token
├── contract/
│   ├── test_mcp_reclamos.py              # [NUEVO] INV-MR* (3 handlers + token)
│   └── test_agent_tool_reclamos.py       # [NUEVO] INV-AR* (schemas; jwt excluido; dos pasos)
├── integration/
│   ├── test_reclamos.py                  # [NUEVO] E1–E5 (presentar con confirmación, consultar, idempotencia, no_pertenece, token inválido)
│   └── test_sec008_descripcion_en_claro.py  # [NUEVO] reproduce SEC-008 (xfail objetivo)
├── unit/
│   └── test_almacen_tokens.py            # [NUEVO] un solo uso, TTL, terna, replay→mismo folio
└── evals/
    ├── estructurales/
    │   └── test_principio_viii_confirmacion.py   # [NUEVO] gate VIII: escritura sin token válido ⇒ no crea
    └── comportamiento/
        └── test_reclamos_*.py            # [NUEVO] confirmación, descripción inyectada, tercero, falla de origen
```

**Structure Decision**: Se replica la separación de tres piezas (agente / MCP / shared) y el patrón
"un MCP = un target del gateway" de `003`. La escritura se modela como **dos tools** del agente
(preparar/presentar) servidas por el mismo MCP; el **cliente del gateway es genérico y único**
(`McpGatewayHttp`, [012]), así que **no** se crea un cliente por-target. El estado de confirmación
(tokens) es **interno del MCP** (no el vault, que no participa). El ajuste de `004` (exponer
`id_movimiento`) es aditivo y no cambia la semántica previa de movimientos.

## Complexity Tracking

> **Sin violaciones de la constitución que justificar.** Es la primera feature con el **Principio VIII
> activo y en PASS**. No se suspende ningún principio (a diferencia de `001`/`003`/`004`). Se añade un
> módulo y un target de Gateway (inherente a "una capacidad nueva = un MCP nuevo"), y un almacén de
> tokens interno al MCP, necesario para que la confirmación y la idempotencia sean **verificables en
> código** (Principio VIII) sin depender de la buena fe del modelo. SEC-008 queda **registrada** como
> gap aceptado (no es una suspensión de principio): la descripción se trata como dato (VI cumplido) y
> el residual (PII libre en contexto) se acota a entorno de prueba con remediación comprometida.

## Phase 0: Outline & Research

Ver [research.md](./research.md): decisiones **D1–D8** y el **Threat Model** (Principio I). No quedan
marcadores NEEDS CLARIFICATION.

1. **D1** — MCP nuevo `mcp_reclamos` = target nuevo del gateway (caso (a), como `003`); en
   `manubank-interna` únicamente (sin vault, porque no tokeniza).
2. **D2** — Escritura como **dos tools** del agente (preparar/presentar) + lectura; tres wrappers de
   routing; cliente genérico `McpGatewayHttp` ([012]); registro en `construir_agente`.
3. **D3** — **Principio VIII en código**: token de confirmación de un solo uso emitido por
   `preparar_reclamo` (CSPRNG, TTL corto, ligado a la terna, representa el borrador); `presentar_reclamo`
   crea **solo** con token válido; el token es también la **clave de idempotencia** (token→folio;
   replay ⇒ mismo folio). Almacén de tokens interno al MCP, reloj y fábrica inyectables.
4. **D4** — **Id de movimiento no sensible**: se introduce `id_movimiento` y se **expone** en la salida
   de `consultar_movimientos_*` (ajuste de `004`); entra/sale en claro; pertenencia validada aguas
   arriba (inexistente/ajeno ⇒ `no_pertenece` indistinguible). No empeora SEC-004.
5. **D5** — `CoreReclamosClient`: `buscar_movimiento(jwt, id_movimiento)`, `crear_reclamo(...) →
   folio+estado`, `reclamos_del_usuario(jwt, folio=None)`. Fake con movimientos demo (con id) +
   almacén de reclamos. Estado del reclamo normalizado determinista (VII).
6. **D6** — Auditoría: ampliar `shared/auditoria.py` de forma aditiva (`Resultado` += `reclamo_creado`,
   `sin_reclamos`; campo opcional `referencia` = folio, no PII) y actualizar el test del Principio XI
   para tratar `referencia` como no PII.
7. **D7** — Threat Model (Principio I) de la cadena cliente→agente→gateway→MCP reclamos→core.
8. **D8** — Registro de **SEC-008** (descripción libre) y nota aditiva [013] en **SEC-002**.

**Output**: `research.md` sin incógnitas abiertas.

## Phase 1: Design & Contracts

1. **`data-model.md`**: entidades `Reclamo`/`ResumenReclamo`, `Borrador`, enums `Motivo`/`EstadoReclamo`,
   el **token de confirmación** y el almacén (TTL, terna, un solo uso, token→folio), el `id_movimiento`
   añadido a movimientos, y el **orden fijo** de los tres handlers.

2. **`contracts/`**:
   - `mcp.reclamos.md`: `INV-MR*` — orden de `preparar`/`presentar`/`consultar`; token verificable en
     código y de un solo uso; idempotencia token→folio; pertenencia aguas arriba; no-pertenencia
     indistinguible; número de producto nunca en la salida; auditoría sin PII (con `referencia`=folio).
   - `agent-tool.reclamos.md`: `INV-AR*` — tres tools; `jwt_usuario` fuera del schema (IV); forma
     `{estado,mensaje,datos}` (III); estados aditivos; la descripción se transporta como dato; prompt
     intacto salvo la política transversal de confirmación.

3. **`quickstart.md`**: escenarios de validación offline + Docker: E1 preparar→confirmar→presentar
   (folio); E2 presentar sin token/ token inválido ⇒ no crea; E3 replay mismo token ⇒ mismo folio; E4
   movimiento inexistente/ajeno ⇒ `no_pertenece` indistinguible; E5 consultar (lista / `sin_reclamos`);
   E6 folio ajeno ⇒ `no_pertenece`; E7 descripción inyectada ⇒ tratada como dato; E8 (Docker) target
   `mcp-reclamos` tras el gateway, sin puerto de host, sin vault.

### Re-evaluación del Constitution Check (post-diseño)

El diseño mantiene el veredicto: **GATE PASS (limpio)**. VIII en PASS por el gate de token en código;
X en PASS (target nuevo, core no publicado, sin vault); XI en PASS con `referencia`=folio (no PII).
SEC-008 queda registrada como gap aceptado (no suspende ningún principio); SEC-002 se extiende al nuevo
target.

### Paso de mantenimiento (último de la fase final)

Actualizar `CLAUDE.md` con las decisiones de diseño y convenciones **transversales** de esta feature,
una línea por decisión, con referencia `[013]` (p. ej.: primera operación de escritura; patrón de
confirmación en dos pasos con token de un solo uso emitido por el MCP = gate del Principio VIII +
clave de idempotencia; el id de movimiento es no sensible y se expone en claro —ajuste de `004`—
mientras el número de producto nunca sale; el MCP de reclamos no usa el vault; auditoría amplía
`referencia`=folio de forma aditiva). Solo información reutilizable por futuras features. Incluir solo
lo transversal, no entradas por incluir.
