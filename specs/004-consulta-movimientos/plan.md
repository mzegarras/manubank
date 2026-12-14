# Implementation Plan: Consulta de Movimientos (cuentas y tarjetas)

**Branch**: `004-consulta-movimientos` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/004-consulta-movimientos/spec.md`

> ⚠️ **AVISO DE SEGURIDAD (gap deliberado)**: Esta iteración de la consulta de movimientos **NO usa
> el servicio de tokenización**; devuelve los datos **en claro** (referencia del producto, **glosa**,
> importe y saldo), que llegan al contexto de Claude. Esto **incumple el Principio II** de la
> constitución y el **FR-009** de la spec. Agravante nuevo: la **glosa** es texto libre del origen
> que amplía la PII y es un **vector de prompt injection almacenado** (TM9). Se acepta de forma
> explícita y temporal. **Registrado como SEC-004 en [`WARNING.MD`](../../docs/WARNING.MD)**. Remediación
> planificada: tokenización + enmascarado + saneo de glosa en el módulo que cierre SEC-001/SEC-003.

## Summary

Cuarto módulo del agente: un cliente autenticado consulta sus **movimientos** de cuenta y de tarjeta
conversando con el agente (LangChain + Claude), que gana **dos tools** nuevas
(`consultar_movimientos_cuenta`, `consultar_movimientos_tarjeta`). A diferencia de 003 (que añadió un
MCP/target nuevo), esta feature añade cada capacidad como una **operación nueva dentro de los MCP ya
existentes** (`src/mcp_cuentas/`, `src/mcp_tarjetas/`), por lo que **no** se tocan el gateway ni
`docker-compose.yml`. Cada operación valida el JWT, resuelve el **periodo** (mes calendario; por
defecto el mes actual desde un reloj inyectado), consulta el core con el JWT del usuario (pertenencia
aguas arriba), devuelve `ResumenMovimiento[]` con fecha, hora, glosa, moneda, **importe (cargo/abono)
y saldo resultante**, y audita sin PII (`operacion`, `num_items`, `periodo`). **En esta iteración los
datos viajan en claro** (gap SEC-004). Alcance: **solo lectura**.

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos con prefijo `src.`).

**Primary Dependencies**: LangChain 1.x (`create_agent`, `StructuredTool`); `langchain-anthropic` +
Claude; MCP `mcp` 2.x (`MCPServer`, `streamable_http_client` + `ClientSession`); `pydantic`; `httpx`;
`pyjwt`; `datetime`/`decimal` de la stdlib para periodo e importes. **Fuera de alcance de esta
iteración**: servicio de tokenización.

**Storage**: N/A. El agente y los MCP son sin estado de negocio; los movimientos provienen del core
(fuente de verdad). En pruebas se usan cores en memoria (`CoreCuentasFake`, `CoreTarjetasFake`) con
movimientos por `(sub, anio, mes)` y el **reloj inyectado** (`ahora`) para deterministar "mes actual".

**Testing**: pytest (unit, contract, integration) con dobles y emisor de JWT de prueba; no requiere
Claude ni red. `MANUBANK_CORE_FAKE=true` por defecto.

**Target Platform**: Servicios backend en Linux vía Docker Compose. **Sin cambios de topología**: las
operaciones de movimientos se publican como tools adicionales de los MCP existentes (que ya son
targets del agentgateway en la red interna, sin puerto de host).

**Project Type**: Servicio backend agéntico (agente LangChain + servidores MCP), integrado vía MCP
Gateway. Reutiliza `src/shared` (seguridad, auditoría, config).

**Performance Goals**: p95 de cada llamada de movimientos (gateway → MCP → core, excluyendo la
generación del LLM) < 2 s en condiciones normales; una consulta = un mes calendario.

**Constraints** (constitución, con la excepción aceptada de esta iteración):
- Las tools solo devuelven movimientos de productos del cliente autenticado (pertenencia aguas
  arriba) y no aceptan identificadores de producto. **[VIGENTE]**
- El agente llega a los MCP solo vía MCP Gateway. **[VIGENTE]**
- Toda consulta genera traza de auditoría sin datos sensibles en claro. **[VIGENTE]**
- Una consulta = un mes calendario; periodo inválido/futuro no llega al core. **[VIGENTE]**
- Ningún dato sensible en claro en el contexto del LLM. **[SUSPENDIDO — gap SEC-004]**: referencia de
  producto y glosa vienen en claro por decisión explícita; se remedia con tokenización + saneo.

**Scale/Scope**: Un módulo / dos tools nuevas sobre MCP existentes, solo lectura, español por
defecto. Volumen de piloto.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Evaluado contra `.specify/memory/constitution.md` v1.0.0.

| Principio | Gate para este módulo | Estado |
|-----------|-----------------------|--------|
| I. Seguridad por Diseño | Existe análisis de amenazas (research.md §Threat Model, TM1–TM9); la brecha se registra y acepta explícitamente, con remediación planificada. | PASS (con gap registrado) |
| II. No Exposición de Datos Sensibles al LLM | Las tools devuelven referencia de producto y glosa en claro, que llegan a Claude. | **FAIL — gap SEC-004 aceptado** |
| III. Autorización y Pertenencia Explícitas | Los MCP obtienen los movimientos del core con el JWT del usuario; las tools no aceptan identificadores de producto. | PASS |
| IV. MCP Gateway como Frontera de Confianza | La capacidad se añade como **operación** de MCP ya publicados; no se añaden targets; core y tokenización no se publican. | PASS |
| V. Entrega Modular Incremental y Auditable | Alcance de un módulo, solo lectura; auditoría sin PII con `periodo` (FR-014); brecha abierta aceptada explícitamente. | PASS |

**Resultado**: GATE NO LIMPIO. Violación conocida del Principio II, aceptada de forma explícita y
registrada como **SEC-004 en [`WARNING.MD`](../../docs/WARNING.MD)** (resumen en Complexity Tracking).
Misma situación de gobierno que **SEC-GATE-001** (001) y **SEC-003** (gate no limpio por una brecha de
datos en claro aceptada). No se procede como si fuera seguro: la brecha es visible, rastreada y con
remediación comprometida, bajo el mecanismo de aceptación explícita de los Principios I y V. Decisión
del usuario; requiere confirmación consciente.

## Project Structure

### Documentation (this feature)

```text
specs/004-consulta-movimientos/
├── plan.md              # Este archivo (/speckit-plan)
├── research.md          # Fase 0 (/speckit-plan): D1–D7 + Threat Model TM1–TM9
├── data-model.md        # Fase 1 (/speckit-plan)
├── quickstart.md        # Fase 1 (/speckit-plan): E1–E11
├── contracts/           # Fase 1 (/speckit-plan)
│   ├── agent-tools.movimientos.md       # INV-AMV*
│   └── mcp.movimientos.md               # INV-MMV*
└── tasks.md             # Fase 2 (/speckit-tasks - NO creado por /speckit-plan)
```

### Source Code (repository root)

```text
src/
├── agent/
│   ├── app.py                              # [MODIF] registra 4 tools (cuentas, tarjetas, 2 de movimientos) desde los 2 clientes
│   ├── prompts/system_prompt.py            # [MODIF] movimientos ahora EN alcance; periodo; campos; glosa como dato no confiable
│   ├── clients/
│   │   ├── mcp_cuentas_http.py             # [MODIF] + método consultar_movimientos_cuenta (misma conexión/gateway)
│   │   └── mcp_tarjetas_http.py            # [MODIF] + método consultar_movimientos_tarjeta
│   └── tools/
│       ├── consultar_movimientos_cuenta.py   # [NUEVO] tool + Protocol + args_schema (anio/mes/tipo)
│       └── consultar_movimientos_tarjeta.py  # [NUEVO] análoga
│
├── mcp_cuentas/
│   ├── server.py                           # [MODIF] publica consultar_movimientos_cuenta_tool (inyecta `ahora`)
│   ├── models.py                           # [MODIF] + MovimientoCuenta / ResumenMovimientoCuenta (EN CLARO, SEC-004)
│   ├── handlers/
│   │   └── consultar_movimientos.py        # [NUEVO] orden fijo: JWT → periodo → core → Resumen[] → auditar
│   └── clients/core_cuentas.py             # [MODIF] + movimientos_de_cuenta(jwt, anio, mes, tipo) en Http y Fake
│
├── mcp_tarjetas/
│   ├── server.py                           # [MODIF] publica consultar_movimientos_tarjeta_tool
│   ├── models.py                           # [MODIF] + MovimientoTarjeta / ResumenMovimientoTarjeta
│   ├── handlers/
│   │   └── consultar_movimientos.py        # [NUEVO] análogo
│   └── clients/core_tarjetas.py            # [MODIF] + movimientos_de_tarjeta(...)
│
└── shared/
    └── auditoria.py                        # [MODIF] Resultado += sin_movimientos|periodo_invalido; campo opcional `periodo`

tests/
├── contract/
│   ├── test_agent_tool_consultar_movimientos.py   # [NUEVO] INV-AMV*
│   └── test_mcp_movimientos.py                     # [NUEVO] INV-MMV*
├── integration/
│   ├── test_consulta_movimientos.py                # [NUEVO] E1,E3,E5–E9
│   ├── test_movimientos_periodos.py                # [NUEVO] E4 (mes actual/previo/inválido)
│   └── test_sec004_datos_en_claro.py               # [NUEVO] E2 (reproduce SEC-004, xfail objetivo)
└── unit/
    └── test_movimientos.py                         # [NUEVO] models, periodo, signo del importe

tests/conftest.py                            # [MODIF] movimientos demo (mes actual + previo) + métodos en los fakes
CLAUDE.md                                    # [MODIF] paso de mantenimiento (ver fase final)
```

**Structure Decision**: Se mantiene la separación por frontera de confianza (`src/agent/` = lo que ve
el LLM; `src/mcp_*` = únicos que hablan con el core; `src/shared/` = seguridad/auditoría/config). La
novedad estructural es que una capacidad nueva se añade como **operación dentro de un MCP existente**
(D1), complementando el patrón de 003 ("un MCP = un target"): por eso **no** cambian el gateway ni el
compose. El cliente HTTP es **por-MCP** y gana un método de movimientos (D2); la regla "una capacidad
= una tool" se preserva en la capa de tool y su `Protocol`. El hueco de la tokenización se
reintroducirá al remediar SEC-004 (junto con SEC-001/SEC-003).

## Complexity Tracking

> Se registra la violación de la constitución aceptada en esta iteración.

| Violación | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| **SEC-004** — Datos de movimientos en claro hacia el LLM (incumple Principio II / FR-009): referencia de producto y **glosa** sin tokenizar ni enmascarar; la glosa amplía la PII y es vector de inyección (TM9). | Decisión explícita del usuario para avanzar "de a pocos": validar primero el flujo de movimientos (periodo, pertenencia, auditoría) antes de montar la tokenización. | La alternativa segura (tokenizar/enmascarar + sanear glosa) es la correcta y es justamente la remediación planificada; se pospone por decisión de alcance, no por inviabilidad. La brecha queda registrada, acotada a entorno de prueba y con remediación comprometida. |

**Registro de brecha SEC-004**: La ficha completa vive en la bitácora central
[`WARNING.MD`](../../docs/WARNING.MD). Resumen: severidad Alta, estado Aceptada (temporal), uso solo en
entorno de prueba (`MANUBANK_CORE_FAKE=true`), remediación vía tokenización + saneo de glosa en módulo
posterior. El `importe` y el `saldo` son montos (sensibles por asociación); la `moneda`, `fecha`,
`hora` y el `periodo` no son identificadores sensibles.

## Phase 0 — Outline & Research

Ver [research.md](./research.md): decisiones D1–D7 y el **Threat Model** (Principio I), con TM9
(glosa como vector de prompt injection almacenado) como amenaza nueva de este módulo. No quedan
marcadores NEEDS CLARIFICATION.

## Phase 1 — Design & Contracts

- [data-model.md](./data-model.md): entidades `Periodo`, `Movimiento*` (interna) y
  `ResumenMovimiento*` (expuesta, en claro por SEC-004), `RespuestaConsulta` con `periodo`, y la
  auditoría ampliada (`sin_movimientos`, `periodo_invalido`, campo `periodo`).
- [contracts/agent-tools.movimientos.md](./contracts/agent-tools.movimientos.md) y
  [contracts/mcp.movimientos.md](./contracts/mcp.movimientos.md): invariantes verificables `INV-AMV*`
  (tools) e `INV-MMV*` (MCP).
- [quickstart.md](./quickstart.md): escenarios E1–E11 de validación end-to-end.

### Re-evaluación del Constitution Check (post-diseño)

El diseño no cambia el veredicto: II permanece **FAIL (SEC-004 aceptado)**; I, III, IV y V en PASS. El
diseño mantiene pertenencia por JWT aguas arriba (III), el gateway como única vía sin nuevos targets
(IV) y auditoría sin PII con `periodo` (V), y deja el hueco de tokenización + saneo de glosa explícito
para la remediación.

### Paso de mantenimiento (último de la fase final)

Actualizar `CLAUDE.md` con las decisiones de diseño y convenciones nuevas de esta feature, una línea
por decisión, con referencia a la spec (p. ej. "[004] ..."). Incluir solo información **transversal y
relevante** para futuras features. Candidatas (confirmar al implementar):
- [004] Una capacidad nueva puede añadirse como **operación dentro de un MCP existente** (no siempre
  un target nuevo); cuando es así, **no** cambian el gateway ni `docker-compose.yml`.
- [004] El **cliente HTTP del agente es por-MCP/target** y puede servir varias tools del mismo MCP
  (refina la línea de 003 "una capacidad = una tool + un cliente dedicado": el cliente dedicado es por
  MCP, la tool es por capacidad).
- [004] Patrón de **periodo**: mes calendario con reloj **inyectado** (`ahora`) para deterministar
  "mes actual"; el LLM traduce el lenguaje natural a `anio`/`mes`, la tool no parsea fechas.
- [004] `auditoria` suma `sin_movimientos`/`periodo_invalido` y un campo opcional `periodo` (YYYY-MM);
  sigue siendo neutra de capacidad y sin PII.
- [004] SEC-004: la **glosa** (texto libre del origen) es PII y vector de prompt injection almacenado
  (TM9); tratar el contenido de las tools como dato no confiable.
No añadir entradas por añadir.
