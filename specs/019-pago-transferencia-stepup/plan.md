# Implementation Plan: Pago/transferencia con autorización step-up por URL

**Branch**: `019-pago-transferencia-stepup` | **Date**: 2026-12-05 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/019-pago-transferencia-stepup/spec.md`

## Summary

Segunda **operación con efecto** del proyecto (tras reclamos `013`) y la de mayor riesgo: un
**pago/transferencia** desde una cuenta del cliente. Es una **operación nueva en un MCP ya publicado**
(`src/mcp_cuentas/`, caso (b)): el agente gana **dos tools** —`preparar_pago` y `confirmar_pago`— y
**no** cambia `gateway/agentgateway/config.yaml`.

El Principio VIII se materializa en código con **flujo de dos pasos + autorización fuerte fuera de
banda**: `preparar_pago` valida pertenencia del **origen por `id_ref`** (patrón `[009]`), crea un
**intent pendiente** (ligado a la terna, TTL) y devuelve un `payment_id` opaco + un **resumen
enmascarado**; `confirmar_pago(payment_id)` es **idempotente y pollable** y devuelve la forma
`{estado, mensaje, datos}` —**nunca** una elicitation del protocolo (ver D1).

La "carga de URL" se resuelve así: `confirmar_pago` inicia un **Device Authorization Grant (RFC 8628)**
contra **Keycloak (expuesto)** con el binding **monto+beneficiario vía RAR (RFC 9396)** y devuelve
`requiere_autorizacion` con la `verification_uri_complete`. El **cliente** (no el LLM) valida la URL
(HTTPS + allowlist), pide permiso `[s/N]`, abre el navegador (+QR en remoto) y hace **polling** de
`confirmar_pago`. El MCP, por su parte, hace **polling saliente** al token endpoint del AS; al aprobar,
canjea el **token de transacción** y ejecuta el pago contra el core → **folio**. **No hay callback
entrante** al MCP (D5): `mcp_cuentas` sigue **sin puerto de host**, Keycloak es el único componente de
cara al navegador → **Principio X intacto**.

El `payment_id` es el **gate de confirmación verificable en código** (no se ejecuta sin autorización
aprobada) y la **clave de idempotencia** (token→folio; replay ⇒ mismo folio). El **número de origen**
y el **beneficiario completo** nunca se exponen (enmascarado `[010]`); el **concepto** se **sanea**
(`[016]`). Brechas: se extiende **SEC-004** a pagos (residual del concepto = clase **SEC-008**), y el
step-up se apoya en features **preview** de Keycloak + AS fake en el demo (clase **SEC-013**), más la
consola de Keycloak expuesta sin endurecer (**SEC-012**).

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos con prefijo `src.`).

**Primary Dependencies**: LangChain 1.x (`create_agent`, `StructuredTool`); `langchain-anthropic` +
Claude; MCP `mcp` 2.x (`MCPServer`, `Context`, `streamable_http_client` + `ClientSession`); `pydantic`;
`httpx`; `pyjwt`. Para el QR en sesión remota se evalúa `qrcode` (ASCII) como **dependencia opcional**
degradable (si falta, se imprime solo la URL) — ver D7. Reutiliza `src/shared` (seguridad, auditoría,
resultado, esquema_tool, saneo, tokenizacion_cliente, reintentos, token_exchange) y el patrón core
fake. Reutiliza el **vault** (`[008]`/`[009]`) solo para resolver el `id_ref` del origen.

**Storage**: Pagos ejecutados en el core (fuente de verdad; en pruebas `CoreCuentasFake` amplía
`pagar(...)`). El **almacén de intents de pago** es estado del MCP: **en memoria inyectable** (reloj y
fábrica de `payment_id` inyectables, patrón `almacen_tokens.py` de `013`) con **Redis** como opción real
(la red del vault ya tiene Redis). Como **no hay callback externo** (D5), el intent lo toca **solo el
proceso del MCP** → no exige Redis para el MVP.

**Testing**: pytest (unit, contract, integration) + evals estructurales y de comportamiento, con dobles
(`CoreCuentasFake`+`pagar`, `AutorizacionStepUpFake`, `McpCuentasClientFake`), emisor de JWT de prueba,
reloj fijo y fábrica de `payment_id` determinista; sin Claude ni red. El AS fake simula el Device Grant
(pendiente→aprobado/rechazado/expirado) de forma controlable.

**Target Platform**: Servicios backend en Linux vía Docker Compose. `mcp_cuentas` permanece en
`manubank-interna`+`manubank-vault` **sin puerto de host**. **Keycloak se expone** (ya tiene puerto de
host) como AS de cara al navegador; el MCP lo alcanza por `manubank-interna` (saliente).

**Project Type**: Servicio backend agéntico (agente LangChain + servidor MCP) tras el MCP Gateway.
Cambio **aditivo** y **sin tocar la config del gateway** (operación nueva en un MCP ya publicado): dos
tools nuevas + handlers + almacén de intents + cliente de autorización step-up + ampliación aditiva de
`shared/auditoria.py`/`resultado.py` + un helper de allowlist de URL + cambios de cliente en el agente
para la interacción de autorización.

**Performance Goals**: `preparar_pago` añade un round-trip (origen por `id_ref`). `confirmar_pago` es
**no bloqueante**: devuelve `requiere_autorizacion`/`pago_pendiente` enseguida y el *polling* lo
conduce el cliente; p95 de cada llamada (gateway→MCP→AS/core, sin el LLM) < 2 s. La espera total la
marca el usuario aprobando en el navegador (fuera de nuestro control).

**Constraints** (constitución v2.0.0, **sin suspensiones**): confirmación **verificable en código**
antes de ejecutar (VIII) materializada como "sin autorización aprobada no hay ejecución"; idempotencia
por `payment_id` (VIII); pertenencia aguas arriba e identidad no parametrizable (IV/V); respuesta
indistinguible ante `id_ref`/`payment_id` no perteneciente (anti-enumeración); beneficiario/concepto
tratados como dato no confiable (VI); auditoría sin PII (XI, nunca URL/importe/beneficiario/`sub`);
número de origen y beneficiario completo nunca al agente (X); OBO verificado como resource server en
`mcp_cuentas` (`[018]`, ya vigente) para las dos tools nuevas.

**Scale/Scope**: 1 MCP existente ampliado (2 handlers nuevos + almacén de intents + cliente AS step-up
+ `pagar` en el core client) + 2 tools del agente + módulo cliente de autorización en el agente + helper
de allowlist + ampliación aditiva de `shared/auditoria.py`/`resultado.py` + realm/compose (exponer
device-grant + env de allowlist) + conftest + pruebas (incl. ampliación del test del Principio VIII y
nuevas evals). Volumen de piloto.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Evaluado contra `.specify/memory/constitution.md` **v2.0.0** (11 principios; Principio X = OBO).

| Principio | Estado | Cómo se cumple / nota |
|-----------|--------|------------------------|
| I. System prompt mínimo | **PASS** | La política "confirmar antes de ejecutar operaciones con efecto" ya existe (`013`), **sin nombrar tools** ni estados. El detalle del step-up por URL vive en la **descripción** de las tools (II), no en el prompt. Si se añade una frase genérica ("algunas operaciones piden autorización adicional"), sigue sin nombrar tools/estados y dispara el gate de evals (IX). |
| II. Tools autodescriptivas | **PASS** | Dos docstrings nuevas en términos del contrato `{estado,mensaje,datos}` y sus estados; guía por-parámetro en `Annotated[...Field]`; `jwt_usuario`/`ctx` no documentados. |
| III. Resultados `{estado,mensaje,datos}` | **PASS** | Estados **aditivos** (`pago_preparado`, `requiere_autorizacion`, `pago_pendiente`, `pago_realizado`, `pago_rechazado`, `pago_expirado`, `datos_invalidos`); se reutilizan `no_pertenece`/`no_autenticado`/`error_origen`. Vacío/sin-resultado = estado propio, no excepción. |
| IV. Identidad desde la sesión | **PASS** | `jwt_usuario` fuera del schema (helper `excluir_identidad`); `ctx` lo inyecta el SDK; `id_ref`, `payment_id` y folio son **selectores/opacos**, no identidad. |
| V. Controles fuera del modelo | **PASS** | Pertenencia, validación de autorización, idempotencia y allowlist de URL en código (MCP + cliente), no en el prompt. |
| VI. Datos no confiables | **PASS (con gap SEC-004/008)** | Beneficiario **enmascarado** y **concepto saneado** (`shared/saneo`), entregados como dato, nunca como instrucción. Residual: el concepto es PII libre en contexto (clase SEC-008) → gap aceptado, no FAIL duro. |
| VII. Normalización determinista | **PASS** | Estados del pago y del intent normalizados a conjunto fijo en la tool; moneda validada; importe `Decimal`; ausencias explícitas. |
| VIII. Operaciones con efecto | **PASS** | Spec propio + escenarios; **gate verificable en código**: el core solo se invoca con un **token de transacción aprobado** (sin aprobación ⇒ no ejecuta); **idempotencia** `payment_id`→folio; **auditoría** de qué se preparó/ejecutó (folio). Amplía el test del Principio VIII de `013`. |
| IX. Evals obligatorias | **PASS (gate activo)** | Cambian descripciones + estados (y quizá una frase de prompt) ⇒ evals nuevas: flujo con autorización, "accept≠aprobado", URL nunca al LLM, concepto inyectado, origen/`payment_id` de tercero, falla de origen, URL no-allowlist. |
| X. Frontera de confianza del Gateway (OBO) | **PASS** | Operación en un MCP ya publicado (no cambia el gateway). `mcp_cuentas` verifica OBO como resource server para las 2 tools (scopes `cuentas:pagos:preparar`/`cuentas:pagos:confirmar`). **Sin callback entrante** (Device Grant por *polling*) ⇒ **sin puerto de host nuevo**; Keycloak, ya expuesto, es el único de cara al navegador. El token de transacción (step-up) lo obtiene y verifica el MCP; el agente queda token-poor. |
| XI. Auditoría sin PII | **PASS** | `operacion`/`resultado`/`num_items` + `referencia`=folio (no PII) + `capacidad`=scope e identidad **hasheada**; **nunca** URL, `payment_id`, beneficiario, importe ni `sub` en claro. |

**Re-check post-diseño (Fase 1)**: el diseño **no introduce violaciones nuevas** ni suspende ningún
principio. **GATE: PASS** (limpio; SEC-004/008 y SEC-012/013 son gaps aceptados de entorno de prueba,
no FAIL duros). Ver Complexity Tracking para la única desviación justificada (wrapper de
`confirmar_pago` no 100% "solo routing").

**Brechas de seguridad afectadas (`WARNING.MD`, por ID):**

- **SEC-004 (se extiende, nota [019])**: beneficiario y concepto del pago. Mitigación: **enmascarado**
  del beneficiario + **saneo** del concepto (clase SEC-004/TM9). Residual del concepto = PII libre en
  contexto (clase **SEC-008**, aceptada). El número de origen y el beneficiario completo nunca salen.
- **SEC-013 (se extiende, nota [019])**: el step-up por **Device Grant + RAR** usa features **preview**
  de Keycloak (`parameterized-scopes`/RAR, token-exchange); además el AS se corre **fake** en el demo
  (como el OBO→vault de `[018]`). Solo entorno de prueba.
- **SEC-012 (se extiende, nota [019])**: **Keycloak queda expuesto** (puerto de host) y su consola/realm
  de prueba sin endurecer; clase SEC-006. Remediación junto al mTLS/endurecimiento de SEC-002/005.
- **SEC-002/SEC-005 (ya CERRADAS por `[018]`)**: se heredan; las 2 tools nuevas pasan por la verificación
  OBO de resource server ya vigente en `mcp_cuentas`. La llamada MCP→core del pago usa el **token de
  transacción** del step-up (verificado), no una credencial sin audiencia.

## Project Structure

### Documentation (this feature)

```text
specs/019-pago-transferencia-stepup/
├── plan.md              # Este archivo (/speckit-plan)
├── research.md          # Fase 0: D1–D10 + Threat Model + descarte de elicitation
├── data-model.md        # Fase 1: entidades, máquina de estados del intent, orden de handlers
├── quickstart.md        # Fase 1: escenarios E1–E10 de validación
├── contracts/
│   ├── mcp.pagos.md             # INV-MP* (handlers preparar/confirmar + Device Grant + idempotencia)
│   ├── agent-tool.pagos.md      # INV-AP* (dos tools; jwt/ctx fuera; forma {estado,mensaje,datos})
│   └── cliente-autorizacion.md  # INV-CA* (interacción de autorización en el cliente: allowlist, [s/N], polling)
└── tasks.md             # Fase 2 (/speckit-tasks — NO creado aquí)
```

### Source Code (repository root)

```text
src/mcp_cuentas/                          # [MODIF] amplía el MCP de Cuentas con la capacidad de pago
├── server.py                             #   + preparar_pago_tool / confirmar_pago_tool (ctx: Context);
│                                         #     _verificar_acceso con scopes cuentas:pagos:* ; run()
├── models.py                             #   + IntentPago (interno), ResumenPago (expuesto, enmascarado),
│                                         #     EstadoIntent (enum), RespuestaPago
├── almacen_intents.py                    # [NUEVO] AlmacenIntentsEnMemoria: payment_id CSPRNG, TTL, terna,
│                                         #   payment_id→folio (idempotencia); reloj + fábrica inyectables
├── handlers/
│   ├── preparar_pago.py                  # [NUEVO] JWT/OBO → resolver id_ref (vault) → pertenencia →
│   │                                     #   validar datos → crear intent → auditar(pago_preparado) → devolver
│   └── confirmar_pago.py                 # [NUEVO] JWT/OBO → cargar intent (terna) → máquina de estados:
│                                         #   iniciar device-auth / poll AS / canjear+pagar (idempotente) → auditar
├── clients/
│   ├── core_cuentas.py                   # [MODIF] + pagar(token_tx, origen, beneficiario, importe, moneda, concepto)->folio
│   │                                     #   en Http y en CoreCuentasFake (ejecución idempotente por clave)
│   └── autorizacion_stepup.py            # [NUEVO] AutorizacionStepUp (Protocol) + Http (Device Grant RFC 8628
│                                         #   + RAR RFC 9396 contra Keycloak) + Fake (pendiente/aprobado/...)
└── docker/Dockerfile                     # (sin cambios de estructura)

src/shared/
├── auditoria.py                          # [MODIF] Resultado += pago_preparado|pago_realizado|pago_rechazado|pago_expirado (aditivo)
├── resultado.py                          # [MODIF] MENSAJES de la capacidad "pagos"; a_resultado cubre los nuevos estados
└── seguridad/url_allowlist.py            # [NUEVO] validar_url_autorizacion(url, dominios)->bool (HTTPS + host allowlist)

src/agent/
├── prompts/system_prompt.md              # [MODIF?] solo si se añade una frase genérica (sin nombrar tools/estados)
├── autorizacion/
│   └── interaccion_stepup.py             # [NUEVO] cliente: valida allowlist, pide [s/N], abre navegador (+QR),
│                                         #   hace polling de confirmar_pago hasta estado terminal; URL nunca al LLM
└── tools/
    ├── preparar_pago.py                  # [NUEVO] wrapper routing (constantes + construir_tool_mcp)
    └── confirmar_pago.py                 # [NUEVO] wrapper que compone construir_tool_mcp con la interacción
                                          #   de autorización (desviación justificada; ver Complexity Tracking)

gateway/agentgateway/config.yaml          # [SIN CAMBIOS] operación nueva en un MCP ya publicado (FR-021)
docker-compose.yml                        # [MODIF] mcp-cuentas: env de allowlist + URL del AS/device-grant;
                                          #   keycloak: ya expuesto (se documenta como AS del step-up)
keycloak/realms/manubank-realm.json       # [MODIF] cliente/flow de Device Grant + scopes cuentas:pagos:* + RAR (monto+beneficiario)

tests/
├── conftest.py                           # [MODIF] CoreCuentasFake.pagar, AutorizacionStepUpFake,
│                                         #   McpCuentasClientFake pagos, intents demo, reloj + fábrica de payment_id
├── contract/
│   ├── test_mcp_pagos.py                 # [NUEVO] INV-MP* (2 handlers + device grant + idempotencia)
│   ├── test_agent_tool_pagos.py          # [NUEVO] INV-AP* (schemas; jwt/ctx excluidos; estados)
│   └── test_cliente_autorizacion.py      # [NUEVO] INV-CA* (allowlist, [s/N], polling, URL no al LLM)
├── integration/
│   ├── test_pago_stepup.py               # [NUEVO] E1–E7 (preparar→confirmar→autorizar→realizado; rechazo; expiración; idempotencia)
│   └── test_sec004_pago_en_claro.py      # [NUEVO] beneficiario enmascarado + concepto saneado (clase SEC-004)
├── unit/
│   ├── test_almacen_intents.py           # [NUEVO] TTL, terna, payment_id→folio (idempotencia), estados
│   └── test_url_allowlist.py             # [NUEVO] HTTPS + host allowlist (acepta/rechaza)
└── evals/
    ├── estructurales/
    │   └── test_principio_viii_pago.py   # [NUEVO/AMPLIA] gate VIII: sin autorización aprobada ⇒ no ejecuta; URL no sale al LLM
    └── comportamiento/
        └── test_pago_*.py                # [NUEVO] autorización, accept≠aprobado, concepto inyectado, tercero, falla de origen
```

**Structure Decision**: Se sigue el patrón de `013` (operación con efecto en dos pasos, gate + clave de
idempotencia) pero como **ampliación de `mcp_cuentas`** (caso (b)): **no** se crea un MCP ni se toca la
config del gateway. La novedad respecto a `013` es la **autorización fuerte fuera de banda**, modelada
como **Device Authorization Grant por *polling*** (sin ingress nuevo) y una **interacción de cliente**
(`src/agent/autorizacion/`) que mantiene la URL y el *loop* de espera **fuera del LLM**. El almacén de
intents es interno al MCP (patrón `almacen_tokens.py`), no el vault (que solo resuelve el `id_ref` del
origen).

## Complexity Tracking

> **Sin suspensiones de la constitución.** Única desviación de convención a justificar:

| Desviación | Por qué se necesita | Alternativa más simple y por qué se rechaza |
|------------|---------------------|---------------------------------------------|
| El wrapper de `confirmar_pago` **no es "solo routing"** (`[012]`): compone `construir_tool_mcp` con la interacción de autorización del cliente (allowlist, `[s/N]`, navegador, *polling*). | El flujo exige que la URL y el *loop* de espera vivan en **código del cliente, no en el LLM** (seguridad: la URL nunca entra al contexto del modelo; el LLM solo ve el resultado terminal). No hay otro punto en proceso, entre la respuesta del MCP y el LLM, donde interponer esa lógica en el REPL/CLI. | (a) Dejarlo al LLM (que "haga polling") → no fiable y expone la URL al modelo (viola el objetivo). (b) Interceptar en el bucle del REPL → el REPL no ve llamadas de tool individuales. Por eso la interacción se encapsula en `src/agent/autorizacion/` y el wrapper la invoca; el resto de wrappers siguen siendo routing puro. |

## Phase 0: Outline & Research

Ver [research.md](./research.md): decisiones **D1–D10** + **Threat Model** (Principio I) + el **descarte
formal de la elicitation MCP**. No quedan marcadores NEEDS CLARIFICATION.

1. **D1** — **Descarte de elicitation MCP**: agentgateway v1.7.0 no soporta/gobierna peticiones
   servidor→cliente y corre `stateless`; la URL se transporta como **resultado de tool**
   (`requiere_autorizacion`) sobre el canal cliente→servidor.
2. **D2** — Capacidad como **operación nueva en `mcp_cuentas`** (caso (b)): 2 tools, **sin** tocar la
   config del gateway (FR-021); cliente del gateway genérico (`GatewayMcpBridge`, `[014]`).
3. **D3** — **Principio VIII en código**: dos pasos + `payment_id` como gate (sin autorización aprobada
   el core no se toca) y clave de idempotencia (payment_id→folio; replay ⇒ mismo folio).
4. **D4** — **Autorización step-up = Device Authorization Grant (RFC 8628)** contra Keycloak expuesto,
   con binding **monto+beneficiario vía RAR (RFC 9396)**; el MCP hace **polling saliente**.
5. **D5** — **Sin callback entrante**: el *polling* del MCP evita exponer un puerto de host en
   `mcp_cuentas`; Keycloak es el único de cara al navegador → Principio X intacto (resuelve la pregunta
   abierta de la spec).
6. **D6** — **Interacción de cliente** (`src/agent/autorizacion/`): allowlist HTTPS, `[s/N]`, abrir
   navegador, *polling* de `confirmar_pago`; la URL **nunca** al LLM.
7. **D7** — **QR en sesión remota**: `qrcode` como dependencia **opcional** (ASCII); si falta, degradar
   a imprimir solo la URL (sin romper la suite offline).
8. **D8** — **Almacén de intents** interno al MCP (en memoria inyectable; Redis opcional). El origen se
   resuelve por `id_ref` contra el **vault**; el beneficiario (externo) **no** se tokeniza, se
   **enmascara** + concepto **saneado**.
9. **D9** — Auditoría: ampliar `shared/auditoria.py` de forma aditiva (nuevos `Resultado` de pago;
   `referencia`=folio; `capacidad`=scope) y mantener el test del Principio XI (nada de URL/importe/
   beneficiario/`sub`).
10. **D10** — Threat Model de la cadena cliente→agente→gateway→MCP cuentas→(AS Keycloak / core) +
    registro de **SEC-004 [019]**, **SEC-013 [019]**, **SEC-012 [019]** y herencia de SEC-002/005.

**Output**: `research.md` sin incógnitas abiertas.

## Phase 1: Design & Contracts

1. **`data-model.md`**: `IntentPago`/`ResumenPago`, enum `EstadoIntent` y su **máquina de estados**
   (`pendiente`→`autorizando`→`aprobado`→`ejecutado` | `rechazado` | `expirado`), el `payment_id`, el
   almacén (TTL, terna, payment_id→folio), el binding RAR (monto+beneficiario) y el **orden fijo** de
   los dos handlers; reglas de validación de `importe`/`moneda`/`beneficiario`.

2. **`contracts/`**:
   - `mcp.pagos.md`: `INV-MP*` — orden de `preparar`/`confirmar`; el core **solo** se invoca con token
     de transacción aprobado (gate VIII); idempotencia payment_id→folio; pertenencia del origen aguas
     arriba; `id_ref`/`payment_id` no perteneciente ⇒ `no_pertenece` **indistinguible**; número de
     origen y beneficiario completo nunca en la salida; URL de autorización solo HTTPS+allowlist emitida;
     auditoría sin PII (con `referencia`=folio, `capacidad`=scope); verificación OBO de resource server.
   - `agent-tool.pagos.md`: `INV-AP*` — dos tools; `jwt_usuario` y `ctx` fuera del schema (IV); forma
     `{estado,mensaje,datos}` (III); estados aditivos; beneficiario/concepto como dato; prompt intacto
     salvo (opcional) una frase transversal sin nombrar tools.
   - `cliente-autorizacion.md`: `INV-CA*` — ante `requiere_autorizacion`: validar HTTPS+allowlist (si no,
     cancelar), `[s/N]` (no ⇒ no ejecuta), abrir navegador + URL completa (+QR remoto), *polling* de
     `confirmar_pago` hasta terminal; **la URL nunca se expone al LLM**; "accept" ≠ aprobación.

3. **`quickstart.md`**: escenarios offline + Docker: E1 preparar→confirmar→autorizar(fake)→`pago_realizado`
   (folio); E2 declinar `[s/N]` ⇒ no ejecuta; E3 abrir pero no aprobar ⇒ `pago_pendiente`; E4 rechazo en
   AS ⇒ `pago_rechazado`; E5 expiración ⇒ `pago_expirado`; E6 replay mismo `payment_id` ⇒ mismo folio
   (core ejecuta una vez); E7 origen/`payment_id` de tercero ⇒ `no_pertenece` indistinguible; E8 URL
   no-HTTPS/no-allowlist ⇒ el cliente cancela; E9 concepto inyectado ⇒ tratado como dato; E10 (Docker)
   `mcp_cuentas` sin puerto de host + Keycloak expuesto como AS del step-up.

### Re-evaluación del Constitution Check (post-diseño)

El diseño mantiene el veredicto: **GATE PASS (limpio)**. VIII en PASS (el core solo se toca con token de
transacción aprobado; idempotencia por `payment_id`); X en PASS (operación en MCP ya publicado, **sin
ingress nuevo** por el Device Grant por *polling*, OBO de resource server vigente); XI en PASS
(`referencia`=folio, `capacidad`=scope, sin URL/importe/beneficiario/`sub`). SEC-004/008 y SEC-012/013
quedan registradas como gaps aceptados de entorno de prueba; SEC-002/005 se heredan cerradas.

### Paso de mantenimiento (último de la fase final)

Actualizar `CLAUDE.md` con las decisiones de diseño y convenciones **transversales** de esta feature,
una línea por decisión, con referencia `[019]` (p. ej.: segunda operación de escritura, como ampliación
de un MCP ya publicado sin tocar la config del gateway; step-up fuerte fuera de banda modelado como
**Device Authorization Grant por *polling*** —sin callback entrante, Keycloak expuesto, `mcp_cuentas`
sin puerto de host, Principio X intacto—; la URL de autorización va como **resultado de tool**
`requiere_autorizacion` y la intercepta el **cliente**, nunca el LLM —elicitation MCP descartada por
agentgateway v1.7.0—; `payment_id` = gate del Principio VIII + clave de idempotencia (payment_id→folio);
beneficiario enmascarado + concepto saneado; almacén de intents interno al MCP; helper
`shared/seguridad/url_allowlist.py`; auditoría amplía estados de pago + `capacidad`=scope de forma
aditiva). Solo información reutilizable por futuras features; no entradas por incluir.
