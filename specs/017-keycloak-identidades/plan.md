# Implementation Plan: Identidades de servicio (agente y MCPs) y de usuario con Keycloak

**Branch**: `017-keycloak-identidades` | **Date**: 2026-12-03 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/017-keycloak-identidades/spec.md`

## Summary

Introducir un **authorization server** (Keycloak) que **firme** el **JWT de usuario** y los **tokens
de aplicación** de servicio, y **verificarlos offline** (JWKS) en cada frontera, cerrando la identidad
autoafirmada y la falta de authorization server que hoy obligan a confiar en el aislamiento de red.
Concretamente: (1) el JWT de usuario deja de aceptarse sin firma — se verifica firma + `exp`/`nbf` +
`iss` + `aud` contra el JWKS del realm (**cierra SEC-011**), manteniéndose **invisible al modelo**
(Principio IV) y ligado **fuera de banda** por `ContextVar`; (2) el **agente** y **cada MCP/el vault**
obtienen su propia **identidad de servicio** (client-credentials) y los **tres tramos**
agente→gateway, gateway→MCP y MCP→vault presentan un token de aplicación **verificado** (**cierre
parcial de SEC-002 y SEC-005**; remanente: mTLS). Enfoque técnico: un verificador transversal
`src/shared/seguridad/verificacion.py` (PyJWT + `PyJWKClient`, **sin dependencias nuevas**) inyectado
en los handlers; un proveedor de token de servicio `src/shared/seguridad/cliente_credenciales.py`;
políticas JWT + backend-auth en `agentgateway`; middleware de verificación en los MCP; scope **exigido**
en el vault (fin del modo relajado); y un servicio **`keycloak`** con realm versionado
(`--import-realm`) multi-homeado en las redes existentes para **preservar la frontera de confianza**
(Principio X). **Fail-closed en arranque** fuera de modo prueba; la ruta sin verificar queda tras el
flag explícito `MANUBANK_AUTH_FAKE`. **No** cambia el system prompt (I) ni el contrato
`{estado, mensaje, datos}` (III): se reutiliza `no_autenticado` (sin estados nuevos).

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos con prefijo `src.`).

**Primary Dependencies**: **PyJWT** (ya presente; se usa `jwt.PyJWKClient` para JWKS/RS256), `httpx`
(ya presente; client-credentials), FastAPI/uvicorn (vault, ya presente), `agentgateway` v1.7.0 (ya
presente). **Componente nuevo de infraestructura**: **Keycloak** (imagen oficial, tag fijado).
**Sin dependencias Python nuevas.**

**Storage**: N/A para el código de la feature (Keycloak gestiona su propio estado; en `start-dev` es
efímero/H2, suficiente para prueba). El vault sigue en Redis (sin cambios de almacén).

**Testing**: pytest (unit/contract/integration) + evals (`tests/evals/estructurales` sin red, puerta
automática de I/III/IV/VII/X/XI; `comportamiento` se omite sin `ANTHROPIC_API_KEY`). Las pruebas de
identidad usan un realm/JWKS **no** necesariamente real: verificador con claves de prueba inyectables
(par RSA de test) y `VerificadorSinFirma` para el resto.

**Target Platform**: Contenedores Linux orquestados por `docker-compose.yml` (agente, gateway, 3 MCP,
vault, redis, jaeger, **keycloak**) + ejecución local.

**Project Type**: Proyecto único modular (un módulo = carpeta bajo `src/`), con transversal en
`src/shared/` (aquí viven la verificación y el proveedor de token de servicio).

**Performance Goals**: Verificación JWT **offline** O(1) con JWKS cacheado (sin round-trip por
petición, C2). Adquisición de token de servicio **cacheada** hasta ~`exp` (renovación esporádica).

**Constraints**: **Invisibilidad del JWT al modelo** (IV, FR-005: nunca argumento de tool ni en el
prompt; `Authorization` reservado al app-token). **Separación de credenciales** (FR-010: app-token vs
JWT de usuario, audiencias distintas). **Fail-closed** en arranque y en ejecución (FR-011).
**Frontera de confianza** intacta (X: Keycloak no es target del gateway; vault/core no expuestos; el
agente no alcanza MCP/vault). **Sin** cambios de system prompt (I) ni de contrato de resultado (III,
FR-013). **Auditoría sin PII** (XI: nunca el `sub` en claro ni tokens; intento denegado sin revelar la
credencial, FR-014). **Determinismo testeable**: verificador y proveedor inyectables (claves/reloj de
prueba).

**Scale/Scope**: 1 realm, 6 clientes (5 de servicio + 1 de usuario de prueba), 1 usuario de prueba;
3 tramos a autenticar; ~2 módulos transversales nuevos en `shared`; cambios de wiring en agente,
3 MCP, vault, gateway y `docker-compose`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Estado | Justificación |
|-----------|--------|---------------|
| I — System prompt mínimo | ✅ PASS | El prompt no cambia (FR-013); la identidad es transporte/código, no texto del prompt. |
| II — Tools autodescriptivas | ✅ PASS | No cambian descripciones ni schemas de las tools; la auth es de transporte (borde/middleware). |
| III — Resultados autodescriptivos | ✅ PASS | Se reutiliza `no_autenticado`; sin estados nuevos ni cambio de `{estado,mensaje,datos}` (FR-013). |
| IV — Identidad desde la sesión | ✅ PASS (refuerza) | El JWT sigue fuera de banda (`ContextVar`→argumento), excluido del schema; ahora además **verificado** (FR-005). Eval `test_principio_iv_identidad` debe seguir verde. |
| V — Controles fuera del modelo | ✅ PASS (refuerza) | Verificación criptográfica + fail-closed en código; nada se delega al prompt. |
| VI — Datos no confiables | ✅ N/A | No cambia el tratamiento de texto del origen. |
| VII — Normalización determinista | ✅ N/A | No aplica (no hay normalización de dato de negocio nueva). |
| VIII — Operaciones con efecto | ✅ N/A | No añade escritura; la confirmación de reclamos (`013`) no cambia; un reintento con token renovado no duplica (idempotencia token→folio). |
| IX — Evals obligatorias | ✅ PASS | Es cambio de comportamiento de seguridad → evals de identidad (JWT válido/forjado/expirado/aud-iss) + se preserva la eval estructural IV. |
| X — Frontera de confianza del Gateway | ✅ PASS (núcleo) | Keycloak **no** es target del gateway; vault/core no se exponen; token de aplicación verificado en **los 3 tramos** (C3); Keycloak multi-homeado sin co-locar agente↔MCP (D9). **Cierra parcialmente SEC-002/SEC-005.** |
| XI — Auditoría sin PII | ✅ PASS | La auditoría sigue hasheando identidad; nunca registra tokens ni `sub` en claro; intento denegado sin revelar credencial (FR-014). |

**Resultado del gate**: **limpio**. Ningún principio se suspende → **sin** entradas en Complexity
Tracking. Es una feature **remediadora** (refuerza V/X/XI).

**Nota de gobierno (brechas)**: la feature **cierra SEC-011** y **cierra parcialmente SEC-002 y
SEC-005** (remanente: mTLS entre servicios), y **abre SEC-012** (consola de admin de Keycloak y
credenciales del realm de prueba sin endurecer; clase SEC-006, solo entorno de prueba). Detalle en
[research.md](./research.md) D10; las fichas se actualizan en la fase final.

## Project Structure

### Documentation (this feature)

```text
specs/017-keycloak-identidades/
├── plan.md              # Este archivo
├── research.md          # Fase 0 (D1..D10: PyJWT/JWKS, VerificadorJwt, fail-closed, realm, conversacionId, hops, red)
├── data-model.md        # Fase 1 (entidades: realm/clientes/scopes, VerificadorJwt, ProveedorTokenServicio, config)
├── quickstart.md        # Fase 1 (escenarios de validación ejecutables + spikes T0 de agentgateway/MCP/Keycloak)
├── contracts/
│   ├── verificacion-identidad.md   # VerificadorJwt + INV-K1..K8 (JWT de usuario)
│   ├── tokens-servicio-y-hops.md   # ProveedorTokenServicio + auth de los 3 tramos + INV-K9..K16
│   └── keycloak-realm.md           # Realm export: clientes, scopes, mappers, usuario y helper de prueba + INV-K17..K20
└── checklists/
    └── requirements.md  # (de /speckit-specify)
```

### Source Code (repository root)

```text
src/
├── shared/
│   ├── config.py                     # + OIDC (issuer/jwks/aud/token_url), client_id/secret por servicio, auth_fake; fail-closed
│   └── seguridad/
│       ├── contexto.py               # validar_jwt se conserva (best-effort conversacionId); ContextoDeSeguridad sin cambios
│       ├── verificacion.py           # NUEVO: Protocolo VerificadorJwt + VerificadorOIDC (PyJWKClient) + VerificadorSinFirma + verificador_desde_config() (fail-closed, D2/D3)
│       └── cliente_credenciales.py   # NUEVO: ProveedorTokenServicio (client-credentials, cacheo+refresco, fail-closed) + TokenServicioNoDisponible (D8)
├── agent/
│   ├── main.py / aplicacion.py       # arranque: guardia fail-closed; construye ProveedorTokenServicio; obtiene JWT de usuario (helper C1)
│   ├── app.py                        # _construir_llm presenta el token de servicio (Bearer/x-api-key, D6) en la ruta LLM
│   └── clients/gateway_bridge.py     # recibe el ProveedorTokenServicio (no string estático); _cabeceras pide token() (D8)
├── mcp_cuentas/ | mcp_tarjetas/ | mcp_reclamos/
│   ├── server.py                     # inyecta VerificadorJwt al handler; middleware de verificación del app-token entrante (D7); guardia fail-closed en __main__
│   └── handlers/*.py                 # reciben `verificador: VerificadorJwt` en vez de jwt_secret/jwt_algoritmo (D2)
└── tokenizacion/
    ├── server.py                     # _contexto usa VerificadorJwt; _exigir_scope EXIGE scope (fin del modo relajado); verifica app-token entrante vía JWKS (D7); guardia fail-closed
    └── (resto sin cambios)

keycloak/
└── realms/manubank-realm.json        # NUEVO: realm versionado (clientes de servicio + scopes de vault + usuario/cliente direct-grant + mappers aud/conversacionId)

scripts/ (o tests/util)
└── token_usuario.(py|sh)             # NUEVO: helper de prueba que mina el JWT de usuario vía direct-grant (C1/D5)

docker-compose.yml                    # + servicio keycloak (multi-homeado borde/interna/vault); vars OIDC por servicio; gateway backend-auth
gateway/agentgateway/config.yaml      # política JWT de borde (mcp + llm) + backend-auth a cada target MCP (D6)
.env.example                          # + MANUBANK_OIDC_*, client_id/secret por servicio, MANUBANK_AUTH_FAKE

tests/
├── unit/
│   ├── test_verificacion.py          # NUEVO: VerificadorOIDC (par RSA de prueba): válido/firma mala/exp/nbf/iss/aud; alg=none rechazado; fail-closed de la fábrica
│   └── test_cliente_credenciales.py  # NUEVO: cacheo/refresco/fail-closed del proveedor (httpx mockeado)
├── contract/
│   ├── test_verificacion_identidad.py    # INV-K1..K8
│   ├── test_tokens_servicio_y_hops.py    # INV-K9..K16 (incl. vault exige scope; middleware MCP rechaza sin token)
│   └── test_keycloak_realm.py            # INV-K17..K20 (estructura del realm export: clientes, scopes, mappers)
├── integration/
│   └── test_sec011_identidad_verificada.py  # objetivo SEC-011: sub forjado / JWT expirado rechazados con verificación activa
└── evals/
    └── estructurales/
        └── test_identidad_no_visible.py     # refuerza IV: el JWT (de usuario y app-token) no aparece en schema/descripciones de tools
```

**Structure Decision**: Proyecto único modular. La **verificación de identidad** y la **adquisición de
token de servicio** son transversales → viven en `src/shared/seguridad/` (junto a `contexto.py`) y se
**inyectan** en los handlers/servers (patrón core/tokenizador). La auth de los tramos es **de
transporte** (borde del gateway, middleware del MCP, cabecera del cliente del vault) → **no** toca
descripciones ni schemas de tools (II/IV). Keycloak es **infraestructura** (servicio + realm
versionado), **no** un módulo de `src/` ni un target del gateway (X).

## Complexity Tracking

> Gate de constitución **limpio** (sin principios suspendidos). Sección no aplicable.

## Fase final — Mantenimiento

Como último paso de la implementación (antes de cerrar la feature):

- **Actualizar `CLAUDE.md`** con las decisiones transversales y reutilizables de esta feature, una
  línea por decisión, con referencia `[017]`. Candidatas (solo si transversales y relevantes para
  futuras features):
  - `[017]` **Keycloak como authorization server**: realm versionado (`keycloak/realms/manubank-realm.json`,
    `--import-realm`), identidad de servicio por componente (client-credentials) y cliente direct-grant
    de usuario de prueba; Keycloak **multi-homeado** en `borde/interna/vault` (NO target del gateway,
    X), nunca co-loca agente↔MCP.
  - `[017]` **Verificación de JWT transversal** `src/shared/seguridad/verificacion.py`: `VerificadorJwt`
    (`VerificadorOIDC` con `PyJWKClient`/RS256 offline, refresco en rotación; `VerificadorSinFirma` de
    prueba) inyectado en los handlers (reemplaza `jwt_secret`/`jwt_algoritmo`); `verificador_desde_config`
    **fail-closed** salvo `MANUBANK_AUTH_FAKE=true` (guardia en el entrypoint, no en import).
  - `[017]` **Token de aplicación en los 3 tramos**: `ProveedorTokenServicio` (client-credentials,
    cacheo+refresco, fail-closed); el app-token viaja en `Authorization` (NUNCA el JWT de usuario, IV);
    audiencias por consumidor (`manubank-mcp`/`manubank-vault`) para evitar confusión de credenciales.
  - `[017]` **Vault exige scope** (fin del “modo relajado” de SEC-005): `tokens:{tipo}:{accion}`
    verificado sobre un token de aplicación **firmado** (JWKS).
- **Actualizar `WARNING.MD`** (ver research.md D10):
  - **SEC-011 → CERRADA** por `017` (JWT de usuario verificado; fail-closed de arranque). Actualizar el
    test objetivo.
  - **SEC-002 → cierre parcial** (tramos agente→gateway y gateway→MCP con JWT verificado; remanente:
    mTLS). Nota aditiva `[017]`. Si se usó el *fallback* D6.3 en la ruta `llm`, anotarlo.
  - **SEC-005 → cierre parcial** (vault verifica app-token + exige scope; remanente: mTLS). Nota
    aditiva `[017]`.
  - **SEC-012 (NUEVA)**: consola de admin de Keycloak + credenciales del realm de prueba sin endurecer
    (clase SEC-006, solo entorno de prueba).
- **Actualizar `specs/README.md`** y el **Status** de esta spec a `Publicado` **al cerrar** la feature
  (no ahora).
