# Implementation Plan: Autorización fuerte del pago por enlace (Auth Code + PAR + PKCE sobre Keycloak, banco como cliente)

**Branch**: `030-pago-stepup-authcode-par` | **Date**: 2026-12-08 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/030-pago-stepup-authcode-par/spec.md`

## Summary

Remediar **SEC-019** (el pago quedó sin segundo factor al retirar el step-up en `029`) re-introduciendo la
**autorización fuerte out-of-band**, pero por un camino **estándar y cerrable** sobre el Keycloak que ya está
en el stack: **Authorization Code + PAR (RFC 9126) + PKCE (RFC 7636) + private_key_jwt (RFC 7523) + `iss` (RFC
9207) + verificación de access token (RFC 9068) + `acr`**. **El banco (core) es el cliente OAuth**: empuja la
petición por PAR, canjea el código, verifica el token **offline** y **autoriza + captura en una transacción**.
Un **borde de pagos fino** (`pagos.manubank.test`), detrás de **nginx** (TLS, exactamente 2 rutas públicas:
`/pagar/{payment_id}` y `/callback`), recibe el navegador y **relaya** al core. El MCP de cuentas **sigue sin
puerto de host** y vuelve a ser *pollable*: `confirmar_pago` devuelve `requiere_autorizacion` (con el enlace) y
luego resuelve **consultando el estado de la reserva** en el core hasta un estado terminal.

**Binding del lado del banco (decisión de clarify)**: Keycloak **no** soporta RAR nativo (RFC 9396) y las dos
vías que lo daban quedaron descartadas (node-oidc-provider en `029`, extensión Java de `026` revertida). Por
eso el **detalle del pago no viaja al AS ni se atestigua en el token**: el banco liga la autorización a la
reserva por su **mapa `state`↔reserva** (lado servidor, nunca al navegador) y **muestra el importe +
beneficiario enmascarado en su propia página** (`/pagar`, tomado de la reserva, que es la fuente de verdad).
El token atestigua **quién** (`sub`==dueño), **`acr`**, **`iss`** y **un-solo-uso** (`state`).

## Technical Context

**Language/Version**: Python 3.11+ (core, MCP, agente, borde de pagos). nginx como reverse proxy (TLS). Sin
Node, sin device flow, sin node-oidc-provider (se conserva la limpieza de `029`).

**Primary Dependencies**: `httpx` (cliente OAuth del core: PAR, token), `PyJWT` + `PyJWKClient` (ya presentes;
verificación del token y firma del `private_key_jwt`), FastAPI (core + borde), `cryptography` (ya transitiva;
firma RS256 del client-assertion). nginx (imagen oficial). **Keycloak** como AS (ya en el stack).

**Storage**: la tabla `reservas` del core (SQLite durable, `021`) gana columnas de correlación OAuth (`state`,
`code_verifier`, `state_usado`, `acr_exigido`, `autorizador_sub`, `auth_expira_en`). El estado temporal de la
autorización **vive en la reserva**, vence con ella; se borra tras verificar.

**Testing**: pytest **offline** con dobles — core con un AS **fake** (emite tokens de prueba con `sub`/`acr`
controlables, como el patrón de `024`), MCP con core fake *pollable*, agente con la interacción inyectable. El
flujo vivo (PAR+callback real contra Keycloak + navegador) se valida por quickstart.

**Target Platform**: contenedores; el borde de pagos + nginx con TLS `pagos.manubank.test` (self-signed demo).

**Constraints**: MCP **sin puerto de host**; el borde **no** es target del gateway y solo alcanza al core; el
core no se expone al agente/gateway; **2** endpoints públicos tras nginx; el enlace **no** entra al modelo;
contrato de tools / system prompt sin cambios de forma; binding + identidad **en el banco**, fail-closed.

**Scale/Scope**: nuevo servicio de borde + nginx + el core como cliente OAuth (PAR/token/verify/capture) +
columnas de correlación en la reserva + `confirmar_pago` *pollable* de nuevo + interacción del agente revivida
+ cliente Keycloak nuevo. Amplio; mayormente **verificable offline** (core con AS fake, MCP con core fake).

## Constitution Check

*GATE: pasa antes de Phase 0. Re-chequeo tras Phase 1.*

- **I. System prompt mínimo** — ✅ no cambia; sigue sin nombrar tools/estados.
- **II. Tools autodescriptivas** — ✅ la descripción de `confirmar_pago` (fuente de verdad en el MCP) **vuelve
  a incluir** los estados del step-up (`requiere_autorizacion`, `pago_pendiente`, `pago_rechazado`); es cambio
  aditivo del contrato, no del schema de parámetros.
- **III. Resultados autodescriptivos** — ✅ `{estado, mensaje, datos}` intacto; reaparecen estados retirados en
  `029` de forma coherente.
- **IV. Identidad desde la sesión** — ✅ **refuerza**: la aprobación la hace el dueño; el `sub` del token de
  step-up (mismo realm Keycloak) == dueño del pago. El enlace **no** es parámetro del LLM.
- **V. Controles fuera del modelo** — ✅ binding (`state`↔reserva), identidad, `acr`, `iss` y un-solo-uso se
  verifican **en el core**, no en el LLM.
- **VI/VII. Datos no confiables / normalización** — ✅ beneficiario **enmascarado** y concepto **saneado**; el
  importe se muestra en la página del banco; el número de origen nunca sale.
- **VIII. Operaciones con efecto** — ✅ **refuerza**: confirmación fuerte out-of-band, binding, idempotencia por
  `payment_id`, el **banco es fuente de verdad** (autoriza+captura atómico, rechaza capturar no autorizada).
- **IX. Evals** — ✅ se reintroducen los casos del step-up (adaptados): aprobación OK, identidad ajena, detalle
  alterado, reutilización, `iss` ajeno, `acr` insuficiente (con dobles); offline.
- **X. Frontera de confianza** — ✅ el MCP sigue **sin puerto**; el **borde de pagos** es de borde (2 endpoints
  tras nginx), **no** target del gateway, alcanza **solo** al core; el **core** es el cliente OAuth y alcanza
  Keycloak (backchannel), pero **no** se expone al agente/gateway ni publica puerto de host; Keycloak intacto
  (identidad/OBO). El vault y otros MCP no se tocan.
- **XI. Auditoría sin PII** — ✅ nunca enlace/importe/beneficiario/código/token/`state`; sí folio + capacidad.

**Brechas nuevas (a registrar en `WARNING.MD`)**:
- **SEC-020** — superficie pública del **borde de pagos** (2 endpoints tras nginx) + **TLS self-signed** del
  demo + **material de clave** del `private_key_jwt` del cliente del core (clase SEC-006/SEC-012/SEC-018).
- **SEC-021** — **`acr`/MFA aceptado como residual** (el IdP del demo da un solo nivel; el core verifica `acr`
  fail-closed pero la exigencia real de MFA no se prueba en vivo) **y** el **AS no atestigua
  importe/beneficiario** (binding sostenido por el banco, no por el token; reducción deliberada frente a RAR).

**Cierra**: **SEC-019** (vuelve el segundo factor) y **re-cierra SEC-015** (binding verificado a la vuelta,
ahora del lado del banco). **SEC-018** sigue cerrada (no reaparece el AS node).

**Resultado**: PASA. Refuerza IV/VIII/X; introduce SEC-020/021 (demo).

## Project Structure

### Documentation (this feature)

```text
specs/030-pago-stepup-authcode-par/
├── plan.md · research.md · data-model.md · quickstart.md
├── contracts/
│   ├── borde-endpoints.md       # los 2 endpoints públicos del borde (tras nginx) + relay al core (INV-030-*)
│   ├── core-autorizacion.md     # /autorizacion (start PAR) + /autorizacion/vuelta (callback) + estado reserva
│   └── confirmar-pago-estados.md# contrato pollable de confirmar_pago tras 030 (estados)
└── checklists/requirements.md
```

### Source Code (repository root)

```text
pagos-borde/                          # [NUEVO] borde de pagos (Python/FastAPI, fino, sin secretos ni crypto)
├── server.py                         #   GET /pagar/{payment_id}  y  GET /callback  → relay al core
├── docker/Dockerfile
└── nginx/                            #   [NUEVO] reverse proxy: TLS pagos.manubank.test, SOLO 2 rutas públicas
    ├── nginx.conf
    └── tls/ (cert self-signed demo, gen-cert.sh)

src/core_cuentas/                     # [MODIFICAR] el banco pasa a ser cliente OAuth + estado de autorización
├── db.py                             #   columnas nuevas en `reservas` (state, code_verifier, state_usado, …)
├── repositorio.py                    #   persistir/leer correlación; autorizar+capturar atómico
├── servicio.py                       #   iniciar_autorizacion(), procesar_vuelta() (verif. offline), estado()
├── cliente_oidc.py                   #   [NUEVO] PAR + token + private_key_jwt + verificación (RFC 9068/9207)
├── server.py                         #   POST …/{payment_id}/autorizacion, POST …/autorizacion/vuelta, GET estado
└── seguridad.py                      #   reuso verificación OIDC/JWKS

src/mcp_cuentas/
├── handlers/confirmar_pago.py        # [MODIFICAR] pollable: requiere_autorizacion (enlace) → pago_pendiente →
│                                     #   pago_realizado/pago_expirado leyendo el ESTADO de la reserva (core)
├── models_pago.py                    # [MODIFICAR] EstadoIntent recupera `autorizando`
├── clients/core_cuentas.py           # [MODIFICAR] + estado_reserva(payment_id) (http + fake)
└── server.py                         # [MODIFICAR] confirmar_pago_tool devuelve url/dominio en requiere_autorizacion

src/agent/
├── autorizacion/interaccion_stepup.py# [NUEVO/REVIVIR] intercepta el enlace (HTTPS+allowlist), lo imprime, poll
└── tools/confirmar_pago.py           # [MODIFICAR] compone routing + interacción (deja de ser routing puro)
src/shared/seguridad/url_allowlist.py # [NUEVO/REVIVIR] validar_url_autorizacion (HTTPS + allowlist)
src/shared/config.py                  # [MODIFICAR] + pago_borde_url, pago_dominios_permitidos, pago_poll_*

keycloak/realms/manubank-realm.json   # [MODIFICAR] cliente nuevo del core-como-cliente (auth-code + PAR + PKCE
│                                     #   + private_key_jwt + redirect del borde + acr)
docker-compose.yml                    # [MODIFICAR] + servicios pagos-borde y su nginx; redes; MCP sin puerto
.env.example                          # [MODIFICAR] + MANUBANK_PAGO_BORDE_URL, dominios, poll, claves del cliente
```

**Structure Decision**: **Keycloak** es el AS (reuso; nada de AS nuevo ni node). El **core** es el cliente
OAuth (dueño de la instrucción y de la verificación), un **borde fino + nginx** encapsula el callback entrante
(el MCP no puede, Principio X) y el **MCP** cambia solo *dónde* se entera (estado de reserva), no su schema. El
binding del detalle lo sostiene el banco (mapa `state`↔reserva + página propia), no el token.

## Complexity Tracking

> Decisiones no triviales (clarify + research), con su residual de seguridad explícito.

| Decisión | Por qué | Alternativa descartada / Residual |
|---|---|---|
| Keycloak + binding del lado del banco (sin RAR en el token) | Keycloak ya está en el stack y da todo menos RAR; las vías de RAR se descartaron (node-oidc `029`, Java `026` revertida) | AS nuevo RAR-capaz (nuevo scaffold de borde, clase 024); ext. Java (revertida). **Residual SEC-021**: el AS no atestigua importe/beneficiario |
| El **core** es el cliente OAuth (no un servicio aparte) | El banco es la fuente de verdad de la instrucción y de la verificación; evita un 3.er componente con secretos | Servicio de confirmación aparte (028, descartado): más superficie y otro poseedor de secretos |
| Borde fino + **nginx** (2 rutas) para el navegador | El MCP no puede exponer callback (Principio X); el borde encapsula el entrante y nginx acota la superficie + TLS | Callback en el MCP (viola Principio X); borde sin proxy (superficie/TLS sin acotar) |
| `confirmar_pago` vuelve a ser *pollable* | Hay un paso out-of-band otra vez; el MCP se entera por polling del estado de la reserva (sin callback entrante) | Captura directa de `029` (no hay segundo factor → SEC-019) |

## Phases

### Phase 0: Research (→ research.md) — hecho

D1 AS = Keycloak (capacidades nativas vs RAR). D2 binding del lado del banco (`state`↔reserva) + consent en la
página del banco. D3 el core como cliente OAuth (PAR/token/verify offline). D4 borde fino + nginx (2 rutas,
TLS, split front/backchannel de Keycloak, lección D3 de `025`). D5 `confirmar_pago` pollable + estado de
reserva. D6 `acr`/identidad (`sub` nativo mismo realm) + residual. D7 pruebas offline con AS fake.

### Phase 1: Design & Contracts (→ data-model.md, contracts/, quickstart.md)

- `data-model.md`: columnas de correlación en `reservas`, estados, `IntentPago.autorizando`, invariantes
  INV-030-*.
- `contracts/`: endpoints del borde (2, tras nginx); endpoints del core (autorizacion/vuelta/estado); contrato
  pollable de `confirmar_pago`.
- `quickstart.md`: verificación viva (enlace → login fuerte → aprobar → captura) + negativas (identidad ajena,
  detalle alterado, `state` reusado, `iss` ajeno, `acr` bajo) + offline (dobles).

### Phase final: Mantenimiento

- **`CLAUDE.md [030]`**: autorización fuerte del pago = Auth Code + PAR + PKCE sobre **Keycloak**, **banco como
  cliente OAuth**, **borde fino + nginx** (2 rutas) para el navegador; **binding del lado del banco**
  (`state`↔reserva, sin RAR), identidad por `sub` del mismo realm, `acr` verificado; `confirmar_pago` pollable;
  MCP sin puerto. Cierra SEC-019, re-cierra SEC-015; abre SEC-020/021.
- **`WARNING.MD`**: cerrar SEC-019; re-cerrar SEC-015; registrar SEC-020 (borde/nginx/TLS/clave del cliente) y
  SEC-021 (`acr` residual + AS no atestigua detalle).
- **`specs/README.md`**: fila de `030`; anotar en `029` que `030` remedia SEC-019.
