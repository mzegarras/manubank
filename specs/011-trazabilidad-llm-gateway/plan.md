# Implementation Plan: LLM Gateway y trazabilidad de punta a punta con Jaeger

**Branch**: `011-trazabilidad-llm-gateway` | **Date**: 2026-11-30 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/011-trazabilidad-llm-gateway/spec.md`

## Summary

El agente deja de llamar a Anthropic directamente: su **único egress** pasa a ser agentgateway,
que ya era la frontera MCP y ahora también es **LLM Gateway**. La credencial del proveedor del
modelo (`ANTHROPIC_API_KEY`) se mueve del agente al gateway. agentgateway emite **trazas OTLP
nativas** (spans de modelo y de herramienta) hacia **Jaeger**, activadas **por configuración** sin
código de instrumentación propio. El agente aporta el **contexto de traza** por turno
(`traceparent`) y el `conversacionId` como **cabecera no sensible**; el gateway continúa esa traza,
la propaga a los MCP y etiqueta sus spans con `conversation.id`. Jaeger se añade a Docker Compose en
una **red de observabilidad** dedicada que el agente no comparte, preservando el aislamiento vigente.
Con Jaeger apagado, todo sigue funcionando; las pruebas corren sin red y sin Jaeger.

Enfoque técnico (resuelto en [research.md](./research.md)):

- **LLM Gateway**: `ChatAnthropic(base_url=<gateway /v1/messages>, model="anthropic/<modelo>")`; el
  agente presenta el **token de aplicación** (no la clave del proveedor) a la ruta LLM del gateway,
  que valida el borde e inyecta la `ANTHROPIC_API_KEY` real hacia Anthropic.
- **Trazas del gateway**: bloque de tracing en `config.yaml` apuntando a Jaeger por OTLP (gRPC
  4317), muestreo completo, `conversation.id` desde cabecera por CEL, y `remove:` de atributos
  sensibles; **sin captura de contenido** de mensajes/resultados.
- **Propagación en el agente**: OTel SDK en modo **solo-propagación** (sin exportador, no se conecta
  a Jaeger) + `opentelemetry-instrumentation-httpx` para inyectar `traceparent` tanto en la llamada
  al modelo como en las llamadas MCP, bajo un span por turno. `conversacionId` viaja como cabecera
  estática `x-conversation-id`.
- **Fidelidad del span de error (FR-011/SC-007)**: los MCP señalan el error a nivel de protocolo
  (`isError`) cuando el origen (vault/core) falla, para que el gateway marque el span como error; el
  agente sigue devolviendo `error_origen`.

## Technical Context

**Language/Version**: Python 3.11 (agente y MCPs, imports `src.`). agentgateway (imagen Rust) y
Jaeger (imagen) como servicios externos de Compose.

**Primary Dependencies**: LangChain 1.x + `langchain-anthropic` (`ChatAnthropic`), `mcp` 2.x,
`httpx`; **nuevas**: `opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-instrumentation-httpx`.
Imágenes: `cr.agentgateway.dev/agentgateway:<pin>` (dejar de usar `latest`), `jaegertracing/jaeger`
(all-in-one, receptor OTLP + UI).

**Storage**: N/A para la feature. Jaeger almacena trazas **en memoria** (all-in-one, solo prueba).
Redis del vault no se toca.

**Testing**: `pytest`. Evals estructurales **sin red** siguen siendo la puerta automática. Nuevas
pruebas de contrato (inyección de `traceparent`/`x-conversation-id`, ausencia de PII en atributos) y
unitarias del setup de observabilidad, todas con dobles y sin Jaeger.

**Target Platform**: Docker Compose local (Linux containers). Entorno de prueba
(`MANUBANK_CORE_FAKE=true`).

**Project Type**: Multi-servicio: `agent` + `mcp-cuentas` + `mcp-tarjetas` + `agentgateway` +
`tokenizacion` + `redis` + **`jaeger`** (nuevo).

**Performance Goals**: Sobrecarga de trazas despreciable en local; muestreo completo (always-on) para
que cada turno aparezca siempre (SC-003/SC-005).

**Constraints**: (a) ninguna traza con PII/secretos (número, `id_ref`, `sub`, glosa, token, cabeceras
de auth) ni contenido de mensajes/resultados; (b) añadir Jaeger no abre ruta agente→MCP/vault/almacén;
(c) con Jaeger caído nada falla; (d) el servicio de tokenización sigue sin publicarse en el gateway.

**Scale/Scope**: Entorno de demostración de un usuario; conversaciones multi-turno.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Constitución v1.1.0. Evaluación por principio:

| Principio | Estado | Nota |
|-----------|--------|------|
| I. System prompt mínimo | ✅ PASS | No se toca el system prompt ni se nombran tools/estados. |
| II. Tools autodescriptivas | ✅ PASS | No cambian descripciones ni schemas de tools. |
| III. Resultados autodescriptivos | ✅ PASS | La forma `{estado,mensaje,datos}` no cambia. La ruta del modelo por el gateway no altera el resultado al cliente. |
| IV. Identidad desde la sesión | ✅ PASS | El `conversacionId` viaja como cabecera de correlación, **no** como argumento del LLM; el `sub` nunca sale. |
| V. Controles fuera del modelo | ✅ PASS | Edge auth y aislamiento siguen en código/infra. |
| VI. Datos no confiables | ✅ PASS | No se captura glosa ni contenido en trazas. |
| VII. Normalización determinista | ✅ PASS | Sin cambios. |
| VIII. Operaciones con efecto | ✅ N/A | Feature de solo lectura/observabilidad. |
| IX. Evals obligatorias | ✅ PASS | No hay cambio de prompt/descr/forma de resultado (no dispara el gate de texto). Se añaden pruebas de trazas y una eval estructural que fija "sin PII en trazas". |
| X. Frontera de confianza del Gateway | ✅ PASS (refuerza) | El gateway pasa a ser también el egress del modelo; tokenización sigue sin publicarse (FR-014); Jaeger no es alcanzable por el agente (FR-013). |
| XI. Auditoría sin PII | ✅ PASS (extiende) | La disciplina sin-PII se extiende a las trazas (FR-017/18/19): correlación por `conversacionId`, nunca el `sub`. |

**Brechas de seguridad** (registro por ID en `WARNING.MD`, ver [research.md](./research.md) §Amenazas;
las entradas se crean/actualizan en implementación):

- **SEC-002 (Aceptada, se extiende)**: el nuevo tramo **agente→gateway (ruta LLM)** exige token de
  aplicación en el borde (igual que MCP); el tramo **gateway→Anthropic** usa la clave del proveedor.
  No se introduce un tramo interno sin auth nuevo; la clase SEC-002 (interior por red) no empeora.
- **SEC-006 (nueva, Media, Aceptada temporal)**: la **UI de Jaeger** se expone al host **sin
  autenticación**, solo para pruebas locales (análoga a la consola admin del gateway ya advertida).
- **Trazas como superficie de fuga (clase T7)**: **mitigada por diseño** (FR-017/18/19 + `remove:` +
  sin contenido) y **verificada por prueba**; no se abre brecha si la verificación pasa. Si la versión
  fijada de agentgateway capturara contenido de prompt/respuesta por defecto y no fuera desactivable,
  se registraría **SEC-007** y se trataría como bloqueante.

**Resultado del gate**: PASS. No hay suspensión de principios; las entradas SEC son aditivas y
acotadas a entorno de prueba (sección Gobierno). Sin entradas en Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/011-trazabilidad-llm-gateway/
├── plan.md              # Este archivo
├── research.md          # Fase 0: decisiones (config agentgateway, OTel, Jaeger, red, errores)
├── data-model.md        # Fase 1: contexto de traza, atributos de span, cabeceras de correlación
├── quickstart.md        # Fase 1: escenarios E1–E8 de validación
├── contracts/
│   ├── gateway-tracing.md       # INV-G*: config de tracing/LLM del gateway
│   └── propagacion-agente.md    # INV-A*: propagación y cabeceras del agente
└── checklists/requirements.md   # (de /speckit-specify)
```

### Source Code (repository root)

```text
src/agent/
├── app.py                     # MOD: ChatAnthropic base_url=gateway, model="anthropic/..."
├── main.py                    # MOD: envolver cada turno en un span; init observabilidad
├── observabilidad.py          # NUEVO: setup OTel solo-propagación (sin exportador) + helper de turno
└── clients/
    ├── mcp_cuentas_http.py     # MOD: añadir cabecera x-conversation-id (traceparent lo pone httpx-instr)
    └── mcp_tarjetas_http.py    # MOD: ídem

src/shared/
└── config.py                  # MOD: nuevas MANUBANK_* (tracing, llm gateway url, modelo con prefijo)

src/mcp_cuentas/handlers/       # MOD (D-ERR): señalar isError de tool ante fallo de origen (vault/core)
src/mcp_tarjetas/handlers/      # MOD (D-ERR): ídem

gateway/agentgateway/config.yaml  # MOD: bloque llm (anthropic) + tracing (OTLP→jaeger) + edge auth LLM

docker-compose.yml              # MOD: servicio jaeger + red manubank-observabilidad; mover ANTHROPIC_API_KEY
                                #      del agent al gateway; gateway en red obs; agent fuera de obs
src/agent/docker/Dockerfile     # MOD: añadir deps opentelemetry-*
pyproject.toml                  # MOD: añadir deps opentelemetry-* (api/sdk/instrumentation-httpx)
.env.example                    # MOD: nuevas variables

tests/
├── contract/
│   ├── test_agent_tracing_headers.py   # NUEVO: traceparent + x-conversation-id en ambos egress
│   └── test_agent_llm_gateway.py       # NUEVO: base_url/model-prefix; el agente no usa la clave real
├── unit/test_observabilidad.py         # NUEVO: setup no-op sin exportador; sin conexión de red
└── evals/estructurales/test_trazas_sin_pii.py  # NUEVO: atributos de span permitidos (lista blanca)
```

**Structure Decision**: Se mantiene "un módulo = una carpeta bajo `src/`". La feature es
**transversal**: añade un módulo pequeño de observabilidad al agente (`src/agent/observabilidad.py`),
toca config/infra (gateway, compose) y hace un ajuste mínimo y aditivo en los handlers de los MCP
(D-ERR). No se añade un target nuevo al gateway (el LLM es un tipo de backend del mismo agentgateway);
la tokenización sigue sin publicarse.

## Complexity Tracking

> Sin violaciones de la constitución que justificar. Tabla omitida.

## Fase final: mantenimiento de documentación

Como último paso de la implementación (paso de mantenimiento, exigido por las convenciones del
proyecto):

- **Actualizar `CLAUDE.md`** con las decisiones y convenciones nuevas de esta feature, **una línea
  por decisión**, con referencia `[011]`. Candidatas (solo si resultan transversales y útiles a
  futuras features):
  - `[011]` El agente no habla con Anthropic directamente: su único egress es agentgateway, que es
    **LLM Gateway + MCP Gateway**; `ANTHROPIC_API_KEY` vive solo en el gateway. `ChatAnthropic` usa
    `base_url` del gateway y modelo con prefijo `anthropic/`.
  - `[011]` Observabilidad: agentgateway emite trazas OTLP (spans de modelo/herramienta) por
    **configuración** (`frontendPolicies.tracing`/`config` según versión fijada); el agente solo
    **propaga** contexto (`traceparent` vía `opentelemetry-instrumentation-httpx`, sin exportador) y
    manda `conversacionId` como cabecera `x-conversation-id`; **nunca** PII/contenido en trazas.
  - `[011]` Red `manubank-observabilidad` (gateway + jaeger); el agente no la comparte → el
    aislamiento borde/interna/vault se mantiene; Jaeger all-in-one, UI al host solo para pruebas.
  - `[011]` Los MCP señalan `isError` a nivel de protocolo cuando falla el origen (vault/core) para
    que el gateway marque el span como error; el agente sigue devolviendo `error_origen`.
- **Actualizar `WARNING.MD`**: añadir `SEC-006` (UI de Jaeger sin auth, test-only) y, si aplica tras
  la verificación, `SEC-007` (captura de contenido en trazas); anotar la extensión de SEC-002 al
  tramo LLM del borde.
- No se cierran SEC-004/SEC-002/SEC-005 con esta feature.
