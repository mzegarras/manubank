# Implementation Plan: Core de Tarjetas (microservicio real) + consumo por HTTP

**Branch**: `031-core-tarjetas` | **Date**: 2026-12-12 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/031-core-tarjetas/spec.md`

## Summary

Crear `src/core_tarjetas/` como **microservicio interno FastAPI + SQLite durable**, **espejo
estructural de `src/core_cuentas/` (`021`)** pero **de solo lectura** (tarjetas no tiene operaciones con
efecto: no hay reservas/captura/cancelación ni ciclo de vida de pago). El core es dueño de toda la
lógica de negocio de tarjetas (pertenencia por `sub`, filtro por tipo, acotación por tarjeta propia,
periodo de movimientos) y expone **exactamente** el contrato de lectura que `CoreTarjetasHttp` ya
consume: `GET /tarjetas` y `GET /tarjetas/movimientos` (drop-in, FR-014). El MCP de tarjetas pasa a
consumir **siempre** el core real: se **elimina del arranque** la rama al doble en memoria
(`CoreTarjetasFake`), que queda confinado a pruebas e inyectado explícitamente (FR-018, clarificación
Q3). El tramo MCP→core adopta **OBO completo** (clarificación Q1): token delegado
`aud=manubank-core-tarjetas` + scope por capacidad, verificado por el core como resource server
fail-closed. El core vive en la red existente **`manubank-core`** (clarificación Q2), sin puerto de
host y **no** target del Gateway (Principio X). No cambian los handlers del MCP (salvo el transporte de
credencial del cliente), los schemas de tools, el system prompt ni `gateway/agentgateway/config.yaml`.

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos `src.`, raíz en PYTHONPATH).

**Primary Dependencies**: FastAPI + uvicorn (servidor), Pydantic v2 (modelos), `sqlite3` (stdlib,
durable), `pyjwt[crypto]` (verificación OIDC RS256 del token delegado). Reutiliza
`src/shared/seguridad/{verificacion,token_exchange,credencial_entrante,contexto}.py`,
`src/shared/auditoria.py`, `src/shared/identificadores.py`. **Sin dependencias nuevas** respecto a `021`
(el core de tarjetas NO necesita `httpx`: es de solo lectura, no es cliente OAuth como el de `030`).

**Storage**: SQLite durable en volumen (`MANUBANK_CORE_DB_PATH`, default `/data/core_tarjetas.db`);
decimales como texto, flags tri-estado como `INTEGER` nullable (0/1/NULL). Siembra solo-si-vacía.

**Testing**: pytest (unidad, contrato con `fastapi.testclient.TestClient`, integración drop-in), offline
con dobles. Evals estructurales (Principio X/III/VII).

**Target Platform**: Linux (contenedor Docker), red privada `manubank-core`.

**Project Type**: microservicio interno (backend) + cambio de cableado en un MCP ya publicado.

**Performance Goals**: SC-006 — 95% de consultas < 1 s con BD sembrada de demo.

**Constraints**: servicio interno sin puerto de host ni target del Gateway (Principio X); salida del
core en claro (uso interno del MCP); tokenización/enmascarado y saneo de glosa permanecen en el borde
del MCP (Principios VI/VII); auditoría sin PII (Principio XI).

**Scale/Scope**: datos de demo (3 titulares, ~2 tarjetas, ~20 movimientos). Alcance: un módulo nuevo +
cableado de `mcp-tarjetas`, realm Keycloak y `docker-compose`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Cumplimiento |
|-----------|--------------|
| **I. System prompt mínimo** | No se toca el system prompt (cambio de fuente de datos, no de interfaz). FR-014. |
| **II. Tools autodescriptivas** | No cambian descripciones ni schemas de las tools de tarjetas. FR-014. |
| **III. Resultados autodescriptivos** | La forma `{estado, mensaje, datos}` la sigue produciendo la tool del MCP; el core devuelve su formato interno (listas JSON) como hoy. Sin estados nuevos. |
| **IV. Identidad desde la sesión** | La identidad va en el token (delegado) verificado por el core; la pertenencia se filtra por `sub`, nunca por un número recibido como argumento. FR-001. |
| **V. Controles fuera del modelo** | Verificación resource-server y pertenencia en código (core), fail-closed. |
| **VI. Datos no confiables** | La glosa cruda sale del core y se **sanea en el MCP** (`016`); el core no la interpreta. FR-020. |
| **VII. Normalización determinista** | Flags tri-estado (`habilitada/deshabilitada/no disponible`) se resuelven en la tool del MCP; el core preserva `bool\|None` sin asumir default. FR-005. |
| **VIII. Operaciones con efecto** | **N/A**: el core de tarjetas es de solo lectura (FR-015); no introduce escritura. |
| **IX. Evals obligatorias** | Las evals estructurales existentes se mantienen verdes; se añade un caso que afirma que `core-tarjetas` NO es target del Gateway (Principio X) y que el arranque del MCP no instancia el fake. |
| **X. Frontera de confianza** | Core interno: sin puerto de host, no target del Gateway, solo alcanzable por `mcp-tarjetas` en `manubank-core`. Tramo MCP→core con **token delegado OBO** audience-bound (`manubank-core-tarjetas`) + scope por capacidad + cadena de actor, verificado fail-closed. FR-001/FR-013. |
| **XI. Auditoría sin PII** | El core audita con `auditoria.registrar` (identidad hasheada, `num_items`, `periodo`, `capacidad`), sin número de tarjeta, glosa ni montos. FR-021. |

**Resultado**: PASA. Sin violaciones que justificar (tabla de Complexity Tracking vacía).

## Project Structure

### Documentation (this feature)

```text
specs/031-core-tarjetas/
├── plan.md              # Este archivo
├── research.md          # Fase 0: decisiones (drop-in, OBO, red, confinar fake, tri-estado en SQLite)
├── data-model.md        # Fase 1: entidades + esquema SQLite + invariantes INV-CT*
├── quickstart.md        # Fase 1: verificación viva end-to-end
├── contracts/
│   └── core-tarjetas.http.md   # Contrato HTTP exacto que consume CoreTarjetasHttp
├── checklists/
│   └── requirements.md  # (de /speckit-specify)
└── tasks.md             # (de /speckit-tasks — NO lo crea /speckit-plan)
```

### Source Code (repository root)

```text
src/core_tarjetas/                      # NUEVO — espejo de src/core_cuentas/ (read-only)
├── __init__.py
├── db.py                 # conexión SQLite durable + esquema (tarjetas, movimientos) + esta_vacia
├── models.py             # TarjetaOut, MovimientoTarjetaOut (espejo del contrato del cliente)
├── repositorio.py        # tarjetas_del_sub / movimientos_del_sub (pertenencia + filtros, RLock)
├── seed.py               # datos demo (espejo de CoreTarjetasFake._datos_demo/_movimientos_demo)
├── seguridad.py          # resource-server: aud=manubank-core-tarjetas + scope, fail-closed
├── server.py             # FastAPI: GET /tarjetas, GET /tarjetas/movimientos (init perezosa)
└── docker/Dockerfile     # imagen interna (build context = raíz); sin httpx

src/mcp_tarjetas/
├── server.py             # MODIF: _construir_core() → SOLO CoreTarjetasHttp (sin rama fake), OBO gated
└── clients/core_tarjetas.py  # MODIF: CoreTarjetasHttp gana delegado/core_audiencia/_auth/http inyectable
                              #        CoreTarjetasFake permanece para tests (no lo importa el server)

src/shared/config.py       # (sin cambios de estructura; reutiliza core_tarjetas_url y vars OIDC/OBO)

keycloak/realms/manubank-realm.json   # MODIF: scope aud-core-tarjetas + core:tarjetas:{leer,movimientos:leer}
                                      #        añadidos a mcp-tarjetas; cliente manubank-core-tarjetas (RS)

docker-compose.yml         # MODIF: servicio core-tarjetas (red manubank-core, vol durable, :9001);
                           #        mcp-tarjetas → core real + red manubank-core + OBO

tests/
├── contract/test_core_tarjetas_api.py         # NUEVO (espejo de test_core_cuentas_api.py)
├── integration/test_core_tarjetas_drop_in.py  # NUEVO (espejo de test_core_drop_in.py)
└── unit/ + evals/estructurales/               # ajustes aditivos (config default, FR-018, Principio X)
```

**Structure Decision**: módulo nuevo `src/core_tarjetas/` (convención "un módulo = una carpeta bajo
`src/`", imagen en `src/<modulo>/docker/`). Es un **espejo recortado** de `src/core_cuentas/`: se omiten
`servicio.py`, `cliente_oidc.py` y toda la maquinaria de reservas/pagos (read-only, FR-015).

## Complexity Tracking

> Sin violaciones de la constitución que justificar.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| — | — | — |

## Fase final — Mantenimiento

Actualizar `CLAUDE.md` con las decisiones de diseño y convenciones nuevas de esta feature, una línea por
decisión, con referencia a la spec (`[031] ...`). Solo información transversal y reutilizable por futuras
features (p. ej.: core de tarjetas read-only espejo de `021`; MCP de tarjetas sin rama fake en el
arranque; tramo MCP→core-tarjetas con OBO `aud=manubank-core-tarjetas`; red `manubank-core` compartida).
Registrar en `WARNING.MD` la entrada de seguridad del tramo MCP→core de tarjetas (ver research D6).
