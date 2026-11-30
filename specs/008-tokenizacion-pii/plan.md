# Implementation Plan: Servicio de tokenización genérico de PII

**Branch**: `008-tokenizacion-pii` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/008-tokenizacion-pii/spec.md`

## Summary

Se introduce un **servicio interno de tokenización** (nuevo módulo `src/tokenizacion/`) que emite
**referencias opacas y temporales** (`id_ref`) + un **valor enmascarado** (`mostrar`) para
cualquier PII, y las resuelve de vuelta al valor real solo para uso interno de los MCP. El
servicio es **genérico** (una emisión / una resolución, con el tipo de recurso como dato que
define el prefijo del `id_ref`) y **autoriza por scope de tipo** (mínimo privilegio, Principio X).
Vigencia **fija de 15 min por referencia** combinada con un **TTL de conversación**; gana el que
venza primero. Almacenamiento en **Redis**, particionado por la terna `sub`+`azp`+`conversacionId`.

En este feature se **integra** en las tools `consultar_cuentas` y `consultar_tarjetas`: dejan de
exponer el número en claro y devuelven `{id_ref, mostrar}`, **cerrando SEC-001 y SEC-003**.
Movimientos (y el saneo de glosa de SEC-004) quedan fuera de alcance (ver Clarifications del spec).

Disciplina de pruebas del proyecto: **fake-first**. La lógica del vault se prueba en memoria con
**reloj inyectado** (sin Redis ni red), igual que `CoreCuentasFake`/`McpClientFake`; el servicio
HTTP real + Redis se ejercitan por Docker/quickstart. `MANUBANK_TOKENIZACION_FAKE=true` por defecto.

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos `src.`, raíz en `PYTHONPATH`).

**Primary Dependencies**: existentes (`langchain`, `langchain-anthropic`, `mcp` 2.x, `httpx`,
`pyjwt`, `pydantic`). **Nuevas**: `redis>=5` (almacén del vault), `fastapi` + `uvicorn` (servicio
HTTP interno del vault — contrato OpenAPI ya existente en `tokenizacion.yaml`).

**Storage**: Redis (clave→valor con TTL nativo), particionado por `sub`+`azp`+`conversacionId`.
En pruebas: almacén en memoria con reloj inyectado (sin Redis).

**Testing**: pytest + pytest-asyncio (igual que el resto). Unit (vault), integración (handlers
tokenizan; SEC-001/003 pasan a XPASS→se cierran), contrato (INV-T\* del servicio; INV-\* del agente
actualizados), evals estructurales (no-PII en salida; Principios I/III/VII/X/XI).

**Target Platform**: Linux (contenedores Docker), orquestado por `docker-compose.yml`.

**Project Type**: servicio interno (vault) + integración en 2 MCP existentes + 2 tools del agente.
Single project, módulos bajo `src/`.

**Performance Goals**: servicio interno de baja latencia. Objetivo (resuelve el ítem *Outstanding*
de `/speckit-clarify`): **p95 < 50 ms** por operación emitir/resolver en local con Redis, lotes de
hasta 50 ítems en una sola llamada atómica. No es un objetivo de escala (servicio interno, no
expuesto a abuso externo; rate limit protege de bucles de un MCP).

**Constraints**: nunca publicar el servicio en el MCP Gateway (Principio X); nunca devolver el valor
real al agente; auditoría sin PII (Principio XI); el valor enmascarado no se persiste (se recalcula
al emitir); respuesta **indistinguible** ante referencia inválida/expirada/ajena (anti-enumeración).

**Scale/Scope**: 2 MCP integrados (cuentas, tarjetas); 1 servicio nuevo; 1 almacén Redis; lotes
≤ 50; TTL por defecto 900 s por referencia.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Estado | Cómo se cumple / nota |
|-----------|--------|------------------------|
| I. System prompt mínimo | **PASS** | No se toca `system_prompt.md`. La integración no nombra el servicio ni añade estados (FR-027). |
| II. Tools autodescriptivas | **PASS (con cambio)** | Se actualizan las **descripciones** de `consultar_cuentas`/`consultar_tarjetas`: `datos` ahora lista `id_ref` + número enmascarado en vez del número en claro. Dispara el gate de evals (IX). |
| III. Resultados `{estado,mensaje,datos}` | **PASS** | Cambia solo el contenido de `datos` (de `numero_cuenta` a `{id_ref, mostrar}`). `estado`/`mensaje` intactos; sin estados nuevos. |
| IV. Identidad desde la sesión | **PASS** | El servicio toma la terna del JWT (no del body, FR-015/016). Las tools no ganan parámetros de identidad. |
| V. Controles fuera del modelo | **PASS** | Authn/authz (app-token + scope) y pertenencia (aguas arriba por el MCP con el JWT) en código; el `mostrar` no autoriza nada (FR-024). |
| VI. Datos no confiables | **N/A** | No hay glosa aquí (movimientos fuera de alcance). El `mostrar` es derivado determinista, no texto del origen. |
| VII. Normalización determinista | **PASS** | El enmascarado se calcula de forma determinista en el servicio (FR-003/004). Los flags de tarjeta siguen normalizándose en la tool. |
| VIII. Operaciones con efecto | **PASS (justificado)** | `emitir`/`resolver` escriben en el vault pero **no** son mutaciones de negocio (no mueven dinero): son solo-lectura respecto al estado bancario. `cerrar conversación` es revocación idempotente. No requieren confirmación del cliente. |
| IX. Evals obligatorias | **PASS (gate activo)** | Cambian descripciones y la forma de `datos` → se añaden/ajustan evals estructurales (no-PII, presencia de `id_ref`/`mostrar`) y deben pasar antes de integrar. |
| X. Frontera de confianza del Gateway | **PASS (con brecha registrada)** | El vault NO es target del Gateway y vive en red privada solo alcanzable por los MCP (SC-006). El tramo **MCP→tokenización** sin verificación de token de aplicación en entorno de prueba (apoyo en aislamiento de red) se registra como **SEC-005** (misma clase que SEC-002). |
| XI. Auditoría sin PII | **PASS** | El servicio audita emitir/resolver/denegado/cierre reutilizando `shared/auditoria.py` (sub hasheado; nunca el valor, el `id_ref`, ni el `mostrar` como dato sensible; `num_items` neutro). Ampliación aditiva de `Resultado` si hace falta un código de "token inválido". |

**Re-check post-diseño (Fase 1)**: tras `research.md`/`data-model.md`/`contracts/`, la tabla anterior
se mantiene — el diseño no introduce violaciones nuevas. La única brecha añadida es **SEC-005**
(tramo MCP→vault en modo relajado de prueba), documentada en Complexity Tracking y en `research.md`.
Las descripciones de tool (II) y la forma de `datos` (III) cambian de forma controlada y quedan
cubiertas por evals (IX). **GATE: PASS.**

**Brechas de seguridad afectadas (registro en `WARNING.MD`, por ID):**

- **SEC-001** (cuentas en claro) → **se CIERRA**: la prueba objetivo en `xfail(strict)` pasa a XPASS;
  se actualiza el test y la ficha a `Cerrada`.
- **SEC-003** (PAN en claro) → **se CIERRA**: ídem para tarjetas.
- **SEC-004** (movimientos) → permanece **Abierta**; se añade **nota aditiva**: el gap funcional
  temporal del selector de movimientos (ver spec) y que la tokenización de movimientos es
  seguimiento.
- **SEC-005** (NUEVA, Media) → tramo MCP→tokenización sin token de aplicación verificado en entorno
  de prueba (aislamiento de red) + vault en modo relajado (sin authorization server real). Análoga a
  SEC-002. Solo entorno de prueba.

## Project Structure

### Documentation (this feature)

```text
specs/008-tokenizacion-pii/
├── plan.md              # Este archivo (/speckit-plan)
├── research.md          # Fase 0 (decisiones: HTTP framework, Redis, id_ref, enmascarado, TTL, auth)
├── data-model.md        # Fase 1 (entidades del vault + cambios en ResumenCuenta/ResumenTarjeta)
├── quickstart.md        # Fase 1 (validación end-to-end por Docker + pytest)
├── contracts/           # Fase 1 (contrato del servicio + contratos de tool/MCP actualizados)
│   ├── tokenizacion.servicio.md          # INV-T* del vault (emitir/resolver/cerrar)
│   ├── mcp-cuentas.consultar_cuentas.md  # INV-M* actualizado (datos tokenizados)
│   ├── mcp-tarjetas.consultar_tarjetas.md
│   └── agent-tool.consultar_cuentas-tarjetas.md  # INV-* del agente actualizado
└── tasks.md             # Fase 2 (/speckit-tasks — NO lo crea /speckit-plan)
```

### Source Code (repository root)

```text
src/
├── tokenizacion/                 # NUEVO — servicio interno (NO es un MCP, NO va al Gateway)
│   ├── __init__.py
│   ├── server.py                 # app FastAPI: emitir / resolver / cerrar conversación (uvicorn)
│   ├── models.py                 # pydantic: EmitirRequest/Response, ResolverRequest/Response, Error
│   ├── vault.py                  # lógica pura: reglas de id_ref, mostrar, TTL 15 min, idempotencia, partición, anti-enumeración
│   ├── almacen.py                # AlmacenRedis (real) + AlmacenEnMemoria (fake, reloj inyectado)
│   ├── enmascarado.py            # enmascarado determinista por tipo (últimos 4)
│   ├── referencias.py            # generación de id_ref opaco con prefijo por tipo + mapa de scopes
│   ├── cliente_fake.py           # TokenizacionFake (vault en memoria como cliente, para servers/tests locales)
│   └── docker/Dockerfile         # build context = raíz
│
├── shared/
│   ├── tokenizacion_cliente.py   # NUEVO transversal: Protocolo ClienteTokenizacion + TokenizacionHttp (httpx)
│   ├── auditoria.py              # (+) ampliación aditiva de Resultado si se requiere 'token_invalido'
│   └── config.py                 # (+) MANUBANK_TOKENIZACION_URL/_FAKE/_APP_TOKEN, MANUBANK_REDIS_URL, TTLs
│
├── mcp_cuentas/
│   ├── models.py                 # (~) ResumenCuenta: numero_cuenta(claro) → id_ref + mostrar
│   ├── handlers/consultar_cuentas.py  # (~) nuevo paso fijo: ...→ consultar core → TOKENIZAR → construir → auditar
│   └── server.py                 # (~) instancia ClienteTokenizacion (Http o Fake) y lo inyecta al handler
│
├── mcp_tarjetas/
│   ├── models.py                 # (~) ResumenTarjeta: numero_tarjeta(claro) → id_ref + mostrar (flags intactos)
│   ├── handlers/consultar_tarjetas.py # (~) mismo paso TOKENIZAR
│   └── server.py                 # (~) igual que cuentas
│
└── agent/
    └── tools/consultar_cuentas.py, consultar_tarjetas.py  # (~) solo la DESCRIPCIÓN (datos: id_ref + enmascarado)

gateway/agentgateway/config.yaml  # SIN CAMBIOS (el vault NO es target; se verifica por prueba — SC-006)
docker-compose.yml                # (~) + servicios 'tokenizacion' y 'redis' en red privada 'manubank-vault'
                                  #     (compartida por mcp-cuentas, mcp-tarjetas, tokenizacion, redis; NO el gateway)
pyproject.toml                    # (~) + redis, fastapi, uvicorn
.env.example                      # (~) + variables MANUBANK_TOKENIZACION_* / MANUBANK_REDIS_URL

tests/
├── unit/test_tokenizacion_vault.py          # NUEVO: id_ref opaco, idempotencia, mostrar, TTL 15m (reloj), cierre, partición, anti-enumeración, lote atómico
├── integration/test_sec001_datos_en_claro.py # (~) quitar xfail → afirmar NO hay número en claro + hay id_ref/mostrar (cierra SEC-001)
├── integration/test_sec003_datos_en_claro.py # (~) ídem tarjetas (cierra SEC-003)
├── integration/test_consulta_cuentas.py      # (~) expectativas: datos.cuentas con id_ref + mostrar
├── integration/test_consulta_tarjetas.py     # (~) ídem
├── contract/test_tokenizacion_servicio.py    # NUEVO: INV-T* (resolución, anti-enumeración, scope, cierre idempotente)
├── evals/estructurales/…                     # (+) caso: salida de tool sin PII; con id_ref+mostrar; prompt intacto; vault no es target del gateway
└── conftest.py                               # (~) TokenizacionFake inyectado a McpClientFake/McpTarjetasClientFake
```

**Structure Decision**: Se añade **un módulo nuevo** `src/tokenizacion/` (servicio interno, su
Dockerfile con build context = raíz) y un **cliente transversal** en `src/shared/`. La integración
en cuentas y tarjetas es un cambio **aditivo-modificativo** sobre módulos existentes: se altera la
forma de `datos` (número en claro → `id_ref` + `mostrar`) y se inserta un paso de tokenización en el
orden fijo del handler. **No** se añade ningún target al Gateway ni se cambia su `config.yaml`
(Principio X). El almacén Redis y el servicio viven en una **red privada nueva** (`manubank-vault`)
que **no** alcanza el agente ni el Gateway.

## Phase 0: Outline & Research

Incógnitas a resolver en `research.md` (todas con decisión + alternativas):

1. **Framework HTTP del servicio interno** (FastAPI+uvicorn vs Starlette vs stdlib) — contrato
   OpenAPI ya existe (`tokenizacion.yaml`).
2. **Modelo de datos en Redis**: claves por partición, TTL por referencia (15 min fijo) vs TTL de
   conversación (deslizante + tope), set de `id_ref` por conversación para el cierre, índice de
   idempotencia `valor→id_ref`.
3. **Generación de `id_ref`**: prefijo por tipo, entropía/longitud, URL-safe, manejo de colisión;
   conciliación con el ejemplo ilustrativo del usuario (`acct_anc23`).
4. **Enmascarado determinista** por tipo (cuenta vs tarjeta), revelar últimos 4.
5. **Autorización por scope de tipo** sobre un endpoint genérico; modo relajado en entorno de
   prueba (→ SEC-005) y su equivalencia con SEC-002.
6. **Disciplina fake-first**: diseño de `AlmacenEnMemoria` con reloj inyectado y `TokenizacionFake`
   para que los tests no requieran Redis ni red.
7. **TTL semántico** (ya fijado por `/speckit-clarify`: 15 min fijo desde emisión + TTL de
   conversación; gana el menor) — formalizar la interacción exacta en Redis.
8. **Objetivo de rendimiento** (ítem Outstanding del clarify) — fijar p95 < 50 ms y justificar.

**Output**: `research.md` con todas las decisiones resueltas (sin NEEDS CLARIFICATION).

## Phase 1: Design & Contracts

1. **`data-model.md`**: entidades del vault (Referencia/`id_ref`, ValorSensible, `mostrar`,
   Conversación/partición, RelaciónPersistida, mapa de scopes) con campos, TTLs y reglas de
   validación; y el **cambio en los modelos de MCP** (`ResumenCuenta`/`ResumenTarjeta`: de
   `numero_*` en claro a `id_ref` + `mostrar`), con la nueva construcción en el handler.

2. **`contracts/`**:
   - `tokenizacion.servicio.md`: invariantes verificables **INV-T\*** del vault (emitir opaco e
     idempotente; resolver solo interno; anti-enumeración; aislamiento por partición; TTL 15 min y
     TTL de conversación; cierre idempotente; auditoría sin PII; scope por tipo). Deriva del
     `tokenizacion.yaml` refinado a genérico.
   - `mcp-cuentas.consultar_cuentas.md` / `mcp-tarjetas.consultar_tarjetas.md`: **INV-M\***
     actualizados (orden fijo con paso de tokenización; `datos` sin número en claro; fallo del vault
     ⇒ `error_origen`, nunca fallback en claro).
   - `agent-tool.consultar_cuentas-tarjetas.md`: **INV-\*** del agente (la tool devuelve
     `id_ref` + `mostrar`; ninguna PII en claro; descripción actualizada; sin estados nuevos).

3. **`quickstart.md`**: validación end-to-end — (a) `pytest -q` offline (vault en memoria, SEC-001/003
   XPASS, evals); (b) Docker Compose con Redis + servicio de tokenización, demostrando que el agente
   recibe `id_ref`+`mostrar` y que el vault no es alcanzable desde el borde ni es target del Gateway.

**Output**: `data-model.md`, `contracts/*`, `quickstart.md`.

### Paso de mantenimiento (final de la fase)

Actualizar `CLAUDE.md` con las decisiones de diseño y convenciones nuevas de esta feature, una línea
por decisión, con referencia a la spec (p. ej. "[008] ..."). Incluir solo información **transversal**
y reutilizable por futuras features (p. ej.: el servicio de tokenización es interno y nunca va al
Gateway; patrón cliente transversal `shared/tokenizacion_cliente.py` con Http+Fake y toggle
`MANUBANK_TOKENIZACION_FAKE`; orden fijo del handler con el paso "tokenizar"; `ResumenCuenta`/
`ResumenTarjeta` exponen `id_ref`+`mostrar`, no el número; red privada `manubank-vault`; cierre de
SEC-001/003 y alta de SEC-005). No añadir entradas por rellenar.

## Complexity Tracking

> Desviaciones respecto al mínimo, justificadas.

| Violación / Añadido | Por qué se necesita | Alternativa más simple rechazada porque |
|---------------------|---------------------|------------------------------------------|
| Nuevo servicio HTTP separado (no in-process en el MCP) | Principio X exige un vault interno aislado, alcanzable solo por red privada; separar acota el radio de impacto y evita que el core/vault se expongan | Tokenizar in-process dentro de cada MCP mezclaría el vault con la capa de negocio y no permitiría aislarlo/revocarlo ni compartirlo entre MCP |
| Nueva dependencia `redis` + red `manubank-vault` | Almacén con TTL nativo y partición por conversación; red privada separada del borde y del Gateway | Guardar en memoria del proceso del MCP no sobrevive reinicios, no comparte entre réplicas y no modela el TTL de conversación de forma robusta |
| Nuevas deps `fastapi`+`uvicorn` | Servicio HTTP contract-first con validación pydantic, alineado con `tokenizacion.yaml` | Un servidor stdlib a mano aumentaría el código de validación y de manejo de errores sin ganancia |
| Modo auth relajado MCP→vault en pruebas (SEC-005) | No hay authorization server real en entorno de prueba; se apoya en aislamiento de red (igual que SEC-002) | Montar un authorization server real excede el alcance del entorno de prueba actual; se registra la brecha en vez de ocultarla |
