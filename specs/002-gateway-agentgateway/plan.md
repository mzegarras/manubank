# Implementation Plan: Integración vía MCP Gateway (agentgateway)

**Branch**: `002-gateway-agentgateway` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-gateway-agentgateway/spec.md`

> ✅ **MEJORA DE SEGURIDAD**: esta feature **hace efectivo el Principio IV** (Gateway como
> frontera de confianza), que hoy está incumplido: el agente se conecta **directo** al MCP de
> Cuentas y el gateway es solo un marcador comentado en `docker-compose.yml`. Se introduce
> **agentgateway** como la frontera real, con autenticación de borde (credencial de aplicación)
> y aislamiento de red del MCP.
>
> ⚠️ **Brechas registradas en [`WARNING.MD`](../../docs/WARNING.MD)**:
> - **SEC-001** (preexistente, Alta): datos en claro hacia el LLM. **No se toca** en esta feature
>   (depende de la tokenización futura); el entorno sigue siendo de prueba (`MANUBANK_CORE_FAKE=true`).
> - **SEC-002** (nueva, Media): el tramo gateway→MCP no lleva token de aplicación; se apoya en
>   aislamiento de red (decisión de borde de `/speckit-clarify`, opción A). Aceptada temporal.

## Summary

El agente deja de hablar directamente con el MCP de Cuentas: todo su tráfico MCP pasa ahora por
**agentgateway**, que actúa como frontera de confianza. agentgateway recibe las peticiones MCP del
agente por su puerto MCP (`:3000`), exige una **credencial de aplicación** (política `apiKey`,
`mode: strict`) y las proxya por streamable-http al MCP de Cuentas, reenviando intacto el JWT de
usuario (la pertenencia se sigue verificando aguas arriba). El MCP de Cuentas se **aísla por red**:
reside en una red interna que el contenedor del agente no comparte y deja de exponer puerto de
host. Se añade el servicio `agentgateway` a `docker-compose.yml`, se reconfigura el agente para
apuntar al gateway y enviar la credencial de aplicación, y se publica únicamente la capacidad de
cuentas (ni core ni tokenización se exponen).

## Technical Context

**Language/Version**: Python 3.11+ (agente y MCP ya existentes). El gateway es un componente
externo empaquetado (imagen Docker `cr.agentgateway.dev/agentgateway:latest`), configurado por
YAML; no se escribe código de gateway.

**Primary Dependencies**:
- **agentgateway** (frontera de confianza / proxy MCP), configurado por `config.yaml`.
- Cliente MCP del agente (`src/agent/clients/mcp_cuentas_http.py`) sobre `streamable_http_client`
  — se extiende para enviar la credencial de aplicación como cabecera.
- `src/shared/config.py` — se añade el punto de configuración de la credencial de aplicación.
- **Fuera de alcance**: servicio de tokenización (sigue sin integrarse — SEC-001).

**Storage**: N/A. El gateway es sin estado de negocio (solo mantiene la sesión MCP). Las cuentas
siguen viniendo del core (hoy `CoreCuentasFake`).

**Testing**: pytest (unit/contract/integration con dobles — no requieren red ni Claude) +
validación manual de infraestructura vía `docker compose` (quickstart.md): ruta a través del
gateway, fallo controlado sin gateway, rechazo sin credencial, aislamiento de red del MCP.

**Target Platform**: Servicios Linux orquestados con Docker Compose (agente + agentgateway + MCP
de Cuentas).

**Project Type**: Infraestructura de frontera para un servicio backend agéntico ya existente
(reconfiguración de red + un nuevo servicio de gateway). No añade módulos de dominio.

**Performance Goals**: el salto adicional por el gateway añade sobrecarga despreciable; p95 de la
tool (agente → gateway → MCP → core, excluyendo el LLM) se mantiene < 2 s (igual objetivo que 001).

**Constraints** (derivadas de la constitución y de la spec clarificada):
- Todo tráfico agente→MCP cruza el gateway; no hay ruta directa. **[NUEVO — FR-001/FR-006]**
- El MCP de Cuentas en red interna, sin puerto de host; agente aislado de esa red. **[FR-006]**
- El agente presenta credencial de aplicación al gateway; sin ella, rechazo. **[FR-011 / SC-007]**
- El JWT de usuario (terna `sub`/`azp`/`conversacionId`) cruza el gateway **sin alterarse**. **[FR-004]**
- El gateway publica solo la capacidad de cuentas; ni core ni tokenización. **[FR-005]**
- Secretos (credencial de aplicación) fuera del repo; por entorno/secreto, no inline. **[Const. §Secretos]**
- No regresiones en los controles de 001 (pertenencia, auditoría sin PII). **[FR-009 / SC-006]**

**Scale/Scope**: una capacidad MCP publicada (cuentas), un gateway, dos redes. Diseñado para que
añadir futuros MCP (tarjetas, etc.) sea agregar un `target` tras el gateway sin tocar al agente.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Evaluado contra `.specify/memory/constitution.md` v1.0.0.

| Principio | Gate para este módulo | Estado |
|-----------|-----------------------|--------|
| I. Seguridad por Diseño | Análisis de amenazas del nuevo componente en `research.md §Threat Model`; brechas registradas y aceptadas de forma explícita. | PASS |
| II. No Exposición de Datos Sensibles al LLM | No cambia respecto a 001: el MCP devuelve datos en claro (SEC-001). Esta feature **no mejora ni empeora** la brecha; el gateway no reintroduce tokenización. | **FAIL preexistente — SEC-001** (no es consecuencia de esta feature) |
| III. Autorización y Pertenencia Explícitas | El JWT de usuario cruza intacto; la pertenencia se sigue resolviendo en el MCP aguas arriba con ese JWT. Sin regresión. | PASS |
| IV. MCP Gateway como Frontera de Confianza | Se **hace efectivo**: agente→MCP solo por gateway; borde con credencial de aplicación; solo se publica cuentas. Tramo interior gateway→MCP sin token de aplicación (apoyado en red privada). | PASS (mejora) **con SEC-002** en el tramo interior |
| V. Entrega Modular Incremental y Auditable | Incremento autónomo con spec/contratos/revisión de seguridad; auditoría de 001 intacta; brechas aceptadas de forma explícita. | PASS |

**Resultado**: GATE con observaciones. Esta feature **mejora** el cumplimiento del Principio IV
(hoy inefectivo). Persiste **SEC-001** (Principio II), ajena a esta feature. Se introduce
**SEC-002** (Principio IV parcial en el tramo interior), aceptada de forma explícita y registrada.
Coherente con el objetivo del proyecto (hacer visibles las brechas) y con el mecanismo de
aceptación explícita de los Principios I y V. Ver `Complexity Tracking`.

## Project Structure

### Documentation (this feature)

```text
specs/002-gateway-agentgateway/
├── plan.md              # Este archivo (/speckit-plan)
├── research.md          # Fase 0 (/speckit-plan): decisiones + threat model
├── data-model.md        # Fase 1 (/speckit-plan): config, credenciales, topología de red
├── quickstart.md        # Fase 1 (/speckit-plan): escenarios de validación E1..E4
├── contracts/           # Fase 1 (/speckit-plan)
│   ├── gateway-mcp-proxy.md       # Invariantes del gateway (INV-G*)
│   └── agent-gateway-conexion.md  # Contrato agente→gateway (credencial + JWT)
├── checklists/
│   └── requirements.md  # Checklist de calidad de la spec (ya validado)
└── tasks.md             # Fase 2 (/speckit-tasks — NO creado por /speckit-plan)
```

### Source Code (repository root)

```text
gateway/
├── registro-mcp-cuentas.md   # (existente) Se actualiza: agentgateway como implementación
└── agentgateway/
    └── config.yaml           # NUEVO: config de agentgateway (mcp proxy + apiKey + target)

src/
├── agent/
│   ├── clients/
│   │   └── mcp_cuentas_http.py   # MODIFICADO: envía la credencial de aplicación como cabecera
│   └── docker/Dockerfile          # (sin cambios funcionales)
├── mcp_cuentas/
│   └── docker/Dockerfile          # (sin cambios; el puerto deja de publicarse en compose)
└── shared/
    └── config.py                  # MODIFICADO: + credencial de aplicación del gateway

docker-compose.yml                 # MODIFICADO: + servicio agentgateway; 2 redes;
                                    #             MCP sin puerto de host; agente → gateway

tests/
├── contract/                      # + contrato agente→gateway (credencial requerida)
└── integration/                   # + ruta vía gateway / fallo sin gateway (con dobles)
```

**Structure Decision**: Se conserva la separación de confianza de 001 (`src/agent/` = lo que ve
el LLM, `src/mcp_cuentas/` = único que habla con el core, `src/shared/` = transversal). El gateway
se trata como **componente de infraestructura**: su configuración declarativa vive en
`gateway/agentgateway/config.yaml` (no es código Python). Los cambios en `src/` son mínimos y
quirúrgicos: el cliente HTTP del agente aprende a enviar la credencial de aplicación y `config.py`
gana un punto de configuración. La reconfiguración de red (dos redes, MCP sin puerto de host) vive
en `docker-compose.yml`.

## Complexity Tracking

> Se registran las desviaciones de la constitución vigentes tras esta feature.

| Violación | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| **SEC-002** — Tramo gateway→MCP sin token de aplicación (Principio IV parcial); se apoya en aislamiento de red (MCP en red interna sin puerto de host). | Decisión de `/speckit-clarify` (opción A): autenticar en el borde (agente→gateway) con credencial de aplicación y proteger el interior por red privada, sin montar aún mTLS/credenciales internas (políticas pesadas), coherente con la entrega incremental. | La opción B (doble credencial agente→gateway **y** gateway→MCP) cumple el Principio IV al pie de la letra y es la remediación planificada; se pospone por alcance, no por inviabilidad. Mientras tanto la brecha queda registrada, acotada a entorno de prueba y mitigada por aislamiento de red + auth de borde. |
| **SEC-001** — (heredada de 001) Datos en claro hacia el LLM (Principio II / FR-005). | No es objeto de esta feature; se mantiene el alcance previo para no mezclar la frontera de red con la tokenización. | Tokenizar aquí ampliaría el alcance del módulo de gateway; la remediación correcta es el módulo de tokenización dedicado. Brecha ya registrada y acotada a entorno de prueba. |

**Registro de brechas**: fichas completas (severidad, componentes, estado, condición de uso,
remediación y detección) en la bitácora central [`WARNING.MD`](../../docs/WARNING.MD). Resumen:
SEC-002 severidad Media, Aceptada (temporal), remediación vía auth mutua gateway→MCP en módulo
posterior; SEC-001 severidad Alta, Aceptada (temporal), remediación vía tokenización.
