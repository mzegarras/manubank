# Implementation Plan: Delegación OBO — tokens de usuario audience-bound y de mínimo privilegio hacia los MCP

**Branch**: `018-app-token-gateway-mcp` | **Date**: 2026-12-03 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/018-app-token-gateway-mcp/spec.md`

## Summary

El agente deja de propagar identidad como argumento y pasa a presentar el **JWT de usuario** en
`Authorization`. El **gateway** (agentgateway, `backendAuth.oauthTokenExchange` nativo OSS) valida
ese JWT con una política route-level y, **por target**, hace **token-exchange RFC 8693** contra
Keycloak para obtener un **token delegado** (`sub`=usuario, `aud`=MCP concreto, `scope`=capacidad
mínima, `act`=gateway) que reenvía al MCP. Cada MCP valida ese token como **resource server**
(firma, emisor, `aud`=sí mismo, vigencia, scope) **antes** de la lógica de negocio, fail-closed. El
tramo **MCP→vault** replica el patrón pero el **canje lo ejecuta el MCP en código** (el vault no es
target del gateway, Principio X), exigiendo `aud=manubank-vault` + scope por tipo (cierra el "modo
relajado"). Cierra **SEC-002** y **SEC-005**; implementa el Principio X enmendado (v2.0.0).

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos `src.`); YAML de agentgateway; JSON de realm
Keycloak.

**Primary Dependencies**: agentgateway (imagen fijada, `backendAuth.oauthTokenExchange`),
Keycloak (bump desde 26.0), PyJWT + `PyJWKClient` (ya presente, sin dependencias nuevas), httpx,
MCP 2.x, LangChain 1.x, FastAPI (vault).

**Storage**: N/A (sin cambios de persistencia; Redis del vault intacto; caché de tokens en memoria
del gateway y del `ProveedorTokenServicio`/nuevo proveedor delegado).

**Testing**: pytest (unit/contract/integration + evals estructurales), dobles en memoria y
`VerificadorSinFirma`/fakes; sin red ni Keycloak en la suite (`MANUBANK_AUTH_FAKE=true`).

**Target Platform**: contenedores Docker orquestados por `docker-compose.yml`; redes
borde/interna/vault/observabilidad.

**Project Type**: plataforma multi-servicio (agente + 3 MCP + vault + gateway + Keycloak).

**Performance Goals**: el token-exchange añade a lo sumo una ida/vuelta al STS por (usuario, target)
**cacheada** (gateway in-memory; proveedor delegado del MCP cacheado hasta ~`exp`); objetivo: no
añadir latencia por petición en caliente (reuso de token delegado vigente).

**Constraints**: fail-closed en todo punto; sin PII en auditoría/trazas; el LLM nunca ve el token;
sesión MCP persistente e identidad-agnóstica del cliente del gateway debe seguir válida
(`Authorization` por petición).

**Scale/Scope**: 3 MCP (cuentas, tarjetas, reclamos) + vault; 6 capacidades (3 de solo lectura de
cuentas/tarjetas/movimientos + preparar/presentar/consultar reclamos) → scopes por capacidad.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Constitución **v2.0.0** (Principio X ya enmendado por esta feature en `/speckit-constitution`).

| Principio | Cumplimiento |
|-----------|--------------|
| I. System prompt mínimo | ✅ No se toca el system prompt; la delegación es transporte/config. |
| II. Tools autodescriptivas | ✅ Las descripciones (docstrings MCP) no cambian; `jwt_usuario` deja de ser argumento. |
| III. Resultados `{estado,mensaje,datos}` | ✅ Rechazos mapean a `no_autenticado`/`error_origen`; sin estados nuevos. |
| IV. Identidad desde la sesión | ✅ **Reforzado**: la identidad viaja en el token de transporte, nunca como argumento ni visible al LLM. |
| V. Controles fuera del modelo | ✅ Verificación y canje en código/config, no en prompt. |
| VI. Datos no confiables | ✅ Sin cambios (glosa ya saneada en [016]). |
| VII. Normalización determinista | ✅ Sin cambios. |
| VIII. Operaciones con efecto | ✅ Reclamos sigue con confirmación/idempotencia; scope `reclamos:presentar` añade mínimo privilegio. |
| IX. Evals obligatorias | ✅ Se añaden evals estructurales (Principio IV sin argumento de identidad; rechazo por audiencia/scope). |
| X. Frontera de confianza (v2.0.0) | ✅ **Es la implementación directa**: token delegado audience-bound, downscoped, con `act`, verificado como recurso fail-closed; canje por el componente de confianza de cada tramo. |
| XI. Auditoría sin PII | ✅ Rechazos auditan `token_invalido`/resultado sin el token ni `sub` en claro. |

**Resultado del gate**: PASA. Sin violaciones → `Complexity Tracking` vacío.

## Project Structure

### Documentation (this feature)

```text
specs/018-app-token-gateway-mcp/
├── plan.md              # Este archivo
├── research.md          # Phase 0 (decisiones: versión Keycloak, forma config agentgateway, borde, scopes)
├── data-model.md        # Phase 1 (token delegado, taxonomía de audiencias y scopes, config)
├── quickstart.md        # Phase 1 (escenarios de validación end-to-end)
├── contracts/           # Phase 1 (INV-* verificables: gateway, MCP resource-server, vault, borde)
└── tasks.md             # Phase 2 (/speckit-tasks — NO en este comando)
```

### Source Code (repository root)

```text
gateway/agentgateway/
└── config.yaml                      # route-level JWT auth (valida JWT usuario aud=manubank-gateway)
                                     # + backendAuth.oauthTokenExchange por target (aud+scope por MCP)

keycloak/
└── realms/manubank-realm.json       # audiencias POR MCP (manubank-mcp-cuentas/-tarjetas/-reclamos),
                                     # scopes por capacidad, token-exchange en gateway/mcp clients,
                                     # user JWT aud=manubank-gateway

src/shared/
├── config.py                        # nuevas vars: audiencias por consumidor, scopes por capacidad,
│                                     # token_exchange_url, flags; auth_fake intacto
├── seguridad/verificacion.py        # reuso VerificadorOIDC + helper de verificación de SCOPE
└── seguridad/token_exchange.py      # NUEVO: ProveedorTokenDelegado (RFC 8693) para el hop MCP→vault
                                     # (+ fake para tests)

src/mcp_cuentas/ , src/mcp_tarjetas/ , src/mcp_reclamos/
├── server.py                        # middleware: validar token delegado (aud=self + scope) ANTES
│                                     # de la lógica; fail-closed; audita rechazo
└── handlers/*                       # el canje MCP→vault usa ProveedorTokenDelegado (cuentas/tarjetas)

src/tokenizacion/
└── server.py                        # verificar app-token delegado aud=manubank-vault + EXIGIR scope
                                     # por tipo (fin del modo relajado)

src/agent/
├── clients/gateway_bridge.py        # Authorization pasa a llevar el JWT de usuario (subject token)
├── contexto_identidad.py            # el JWT por-petición alimenta el header, no el argumento
├── tools/fabrica.py                 # deja de inyectar jwt_usuario como argumento del tools/call
└── main.py / aplicacion.py          # cableado del borde

tests/
├── unit/                            # verificación de scope, proveedor delegado (fake), config
├── contract/                        # INV-* (gateway config, resource-server MCP, vault scope, realm)
├── integration/                     # SEC-002/SEC-005 objetivo → pasan a CERRADAS; no regresión
└── evals/estructurales/             # Principio IV (sin argumento de identidad), rechazo audiencia/scope
```

**Structure Decision**: plataforma multi-servicio existente; esta feature **no añade módulos**:
amplía config (gateway/realm/compose), un helper transversal nuevo (`token_exchange.py`), y toca el
borde de entrada de cada servicio (middleware de verificación) y el borde del agente. Reutiliza el
verificador JWKS y el patrón fake/real de `017`.

## Post-Design Constitution Re-Check

Tras Phase 1 (data-model, contracts, quickstart): **sigue pasando**. El diseño es la implementación
directa del Principio X v2.0.0 (token delegado audience-bound, downscoped, con `act`, verificado
fail-closed; canje por el componente de confianza de cada tramo). Refuerza el Principio IV (identidad
fuera del schema del LLM, ahora en transporte por cabecera dedicada). Sin violaciones nuevas → sin
entradas en *Complexity Tracking*. Única desviación de gobierno: **dependencia de features preview de
Keycloak** → se tramita como brecha aceptada **SEC-013** (documentada en WARNING.MD), no como
excepción a un principio.

## Phasing & Final Maintenance Step

Fases de implementación (el detalle accionable lo genera `/speckit-tasks`):

1. **Realm + compose** (INV-R*): audiencias por MCP, scopes de capacidad, token-exchange en clientes,
   bump de Keycloak 26.0→≥26.8 con features preview, `aud` del JWT de usuario.
2. **Gateway config** (INV-G*): route-level JWT auth (`x-user-authorization`) + `oauthTokenExchange`
   por target; `Authorization` conserva el app-token de borde.
3. **Transversal** (`shared`): `verificar_scope`, `ProveedorTokenDelegado` (+ fake), config aditiva.
4. **Resource servers** (INV-M*/INV-V*): middleware de verificación `aud`+scope en los 3 MCP y el
   vault; canje encadenado MCP→vault en handlers de cuentas/tarjetas; fail-closed + auditoría.
5. **Agente/borde** (INV-A*): el JWT de usuario deja de ser argumento (supersede `[012]`/`[014]`) y
   viaja por `x-user-authorization`; cliente del gateway y cableado de `main`.
6. **Tests/evals** (INV-SEC*): SEC-002/SEC-005 pasan a CERRADAS; alta de SEC-013; evals estructurales
   (Principio IV, rechazo por audiencia/scope).

**Último paso de la fase final (mantenimiento, obligatorio)**: **Actualizar `CLAUDE.md`** con las
decisiones y convenciones transversales de esta feature, una línea por decisión con referencia
`[018]` (p. ej.: delegación OBO/token-exchange ejecutada por el gateway por target; audiencias por
MCP + scopes por capacidad; `ProveedorTokenDelegado` para el hop MCP→vault; identidad del usuario por
cabecera `x-user-authorization` superseding `jwt_usuario` como argumento de `[012]`/`[014]`; cierre de
SEC-002/SEC-005 y alta de SEC-013; Principio X v2.0.0). Solo información transversal y reutilizable por
futuras features; no entradas por incluir.

## Complexity Tracking

> Sin violaciones de constitución que justificar. Sección vacía a propósito.
