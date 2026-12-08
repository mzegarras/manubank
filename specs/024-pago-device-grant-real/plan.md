# Implementation Plan: Autorización fuerte de pago con Device Grant + RAR reales (AS de step-up dedicado)

**Branch**: `024-pago-device-grant-real` | **Date**: 2026-12-08 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/024-pago-device-grant-real/spec.md`

## Summary

El step-up de pago (`019`/`020`) ya tiene el cliente de polling (`AutorizacionStepUpHttp`) y la
reverificación del binding (`binding.py`), pero el authorization server es **fake** y no completa el flujo;
apuntar a Keycloak no sirve porque **no soporta RAR (RFC 9396)** de forma nativa (**SEC-013**). Esta feature
añade un **authorization server de step-up dedicado en el borde** —un miniservicio Node con
**node-oidc-provider**— que soporta **Device Authorization Grant (RFC 8628) + RAR nativo** y emite un
**access token JWT** con el `authorization_details` (`payment_initiation`: paymentId + importe + moneda +
hash del beneficiario). Así el usuario autoriza **de verdad** el pago viendo su detalle, y el banco (MCP)
reverifica el binding a la vuelta **sin cambios** en `binding.py` ni en `AutorizacionStepUpHttp`
(se igualan las **rutas** del provider a las que el cliente ya consume). Keycloak queda **intacto**.

Riesgo asumido: la integración viva (issuer/host dual, TLS, rutas, formato del token) **no es verificable
en este entorno** (sin `ANTHROPIC_API_KEY` ni stack vivo iterable); el diseño se entrega con los puntos de
integración explícitos y es probable que requiera un ajuste en la primera corrida real.

## Technical Context

**Language/Version**: Python 3.11+ (sin cambios en el código Python); **Node.js (LTS)** para el nuevo AS de
step-up (node-oidc-provider)

**Primary Dependencies**: node-oidc-provider (AS de step-up). Sin dependencias Python nuevas. El cliente
`AutorizacionStepUpHttp` y `binding.py` existentes se reutilizan sin tocar.

**Storage**: ninguna persistencia nueva relevante (el AS puede usar su almacén en memoria para device
codes/sesiones; el estado del pago vive en el MCP y el core como hasta ahora)

**Testing**: pytest (suite offline con el **AS fake**, dobles, sin red) + quickstart de verificación viva
con `docker compose` (Device Grant real en el navegador)

**Target Platform**: contenedores (Docker Compose); el AS de step-up expuesto al **navegador del host** por
TLS

**Project Type**: microservicios + agente; se añade un servicio de **borde** (AS de step-up), análogo a
Keycloak en topología (expuesto + multi-homed), pero **NO** target del gateway

**Performance Goals**: sin objetivos nuevos (el polling ya existe; cadencia `pago_poll_seg`/`pago_poll_max_seg`)

**Constraints**: la URL de verificación DEBE ser **HTTPS + dominio en allowlist** (`manubank.test`), porque
el validador del cliente (`validar_url_autorizacion`) es **https-only** y fail-closed; el MCP sigue **sin
puerto de host** y **no** target del gateway; el AS **tampoco** es target del gateway

**Scale/Scope**: un servicio nuevo del borde + cableado de compose/redes/TLS; **cero** cambios en el
contrato de tools, system prompt, `binding.py`, `AutorizacionStepUpHttp` ni el realm de Keycloak

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. System prompt mínimo** — ✅ no se toca (la política "confirmar antes de ejecutar" ya está, sin nombrar
  tools).
- **II. Tools autodescriptivas** — ✅ no cambian descripciones ni schemas.
- **III. Resultados autodescriptivos** — ✅ estados de pago sin cambios; un AS caído ⇒ `error_origen`.
- **IV. Identidad desde la sesión** — ✅ el step-up no añade parámetro de identidad de cliente a ninguna
  tool; el `payment_id` es selector de instancia, no identidad.
- **V. Controles fuera del modelo** — ✅ el gate (binding + aprobación) se verifica en código; la URL nunca
  entra al LLM.
- **VI/VII. Datos no confiables / normalización** — ✅ el beneficiario viaja **enmascarado**; el AS recibe
  solo hash + masked (FR-006).
- **VIII. Operaciones con efecto** — ✅ **refuerza** el principio: autorización real + binding verificable +
  idempotencia/reserva-captura intactas; registro auditable sin PII.
- **IX. Evals obligatorias** — ✅ las evals/pruebas offline siguen con el **AS fake** (dobles); la verificación
  del AS real es el quickstart (requiere stack vivo).
- **X. Frontera de confianza del Gateway** — ✅ **con matices**. El AS de step-up es un **authorization server
  de borde** (como Keycloak): alcanzable por el **navegador del cliente** y por el **polling saliente** del
  MCP, **pero NO es target del gateway** y **no** da acceso del agente a servicios internos. El MCP sigue sin
  puerto de host. No hay *passthrough* de tokens internos. El token de step-up es **material de
  verificación**, no una credencial de acceso a componentes.
- **XI. Auditoría sin PII** — ✅ sin cambios; la auditoría de pago ya es neutra (folio, capacidad; nunca
  importe/beneficiario/sub).

**Nueva brecha (a registrar en `WARNING.MD` durante implement)**: **SEC-018** — el **AS de step-up del demo**
no está endurecido (TLS **self-signed** para `manubank.test`, **login/consentimiento mínimo**, issuer http/dev
tolerado); clase SEC-006/SEC-012. Solo entorno de prueba; remediación junto al endurecimiento del borde.

**SEC-013**: esta feature **cierra la parte Device-Grant+RAR** (el step-up ya no depende de funciones en
preview para RAR). La parte **OBO-preview** (`token-exchange-delegation`/`parameterized-scopes` de `[018]`)
**permanece abierta** y fuera de alcance.

**Resultado**: PASA. Refuerza el Principio VIII; introduce una brecha de **entorno de prueba** (SEC-018)
documentada; no introduce violaciones estructurales.

## Project Structure

### Documentation (this feature)

```text
specs/024-pago-device-grant-real/
├── plan.md
├── research.md          # Fase 0: tech del AS, topología/redes, issuer/host dual, HTTPS+allowlist, rutas, RAR-en-JWT, auth usuario
├── data-model.md        # Fase 1: config afectada + objeto RAR + registro de cliente del AS + invariantes
├── contracts/
│   └── as-stepup.md      # Endpoints que el MCP consume + forma del authorization_details en el token (INV-024-*)
├── checklists/
│   └── requirements.md
└── tasks.md             # (/speckit-tasks)
```

### Source Code (repository root)

```text
pago-stepup-as/                      # [NUEVO] AS de step-up (Node + node-oidc-provider), servicio de BORDE
├── server.js                        #   provider: issuer, routes estilo Keycloak, deviceFlow, RAR payment_initiation, AccessToken=jwt
├── config.js / clients.js           #   cliente público device-grant; tipo RAR; usuario demo
├── interactions/                    #   vistas de login + CONSENTIMIENTO (muestra importe + beneficiario enmascarado, FR-003)
├── tls/                             #   cert self-signed para https://*.manubank.test (SEC-018)
├── package.json
└── docker/Dockerfile

docker-compose.yml                   # [MODIFICAR] nuevo servicio `pago-stepup-as` (manubank-interna + puerto host + TLS);
                                     #   mcp-cuentas: MANUBANK_PAGO_AS_URL → el AS; agent: MANUBANK_PAGO_DOMINIOS_PERMITIDOS (ya)
.env.example                         # [MODIFICAR] MANUBANK_PAGO_AS_URL + recordatorio de /etc/hosts manubank.test

# SIN CAMBIOS (reutilizados tal cual):
src/mcp_cuentas/clients/autorizacion_stepup.py   # AutorizacionStepUpHttp ya hace device-auth + poll con RAR
src/mcp_cuentas/binding.py                        # ya reverifica authorization_details
src/mcp_cuentas/server.py                         # ya elige Http cuando MANUBANK_PAGO_AS_URL está seteado
src/agent/autorizacion/interaccion_stepup.py      # ya valida HTTPS+allowlist, abre/QR, hace polling
gateway/agentgateway/config.yaml                  # el AS NO es target del gateway (Principio X)
keycloak/realms/manubank-realm.json               # Keycloak intacto
```

**Structure Decision**: el AS de step-up es **infraestructura no-Python**, así que vive en un directorio de
raíz propio `pago-stepup-as/` (igual que `keycloak/` y `gateway/`), con su `docker/Dockerfile`. Todo el
código Python existente del step-up se **reutiliza sin cambios**; el trabajo es el servicio nuevo + su
cableado (compose/redes/TLS). Activar el AS real es poner `MANUBANK_PAGO_AS_URL`: el `server.py` del MCP ya
construye `AutorizacionStepUpHttp` en ese caso.

## Complexity Tracking

| Decisión que añade complejidad | Por qué es necesaria | Alternativa más simple descartada porque |
|---|---|---|
| Servicio **Node nuevo** (node-oidc-provider) como AS de step-up | Keycloak **no soporta RAR** nativo (feasibility verificada); el binding `[020]` exige `authorization_details` en el token | (a) AS fake: no autoriza de verdad (estado actual). (b) Plugin/SPI Java en Keycloak: imagen custom + Java, mayor coste y mantenimiento |
| **TLS self-signed** + dominio `manubank.test` para la URL de verificación | El validador del cliente es **https-only + allowlist** (defensa anti open-redirect, `[019]`), no negociable sin debilitar SEC-004 | Servir http/localhost: el validador lo rechaza (y relajarlo debilita el control de seguridad) |
| AS de **borde** con puerto de host | El **navegador del usuario** debe abrir la URL de verificación | Un servicio solo-interno no sería alcanzable por el navegador |

## Phases

### Phase 0: Research (→ research.md)

- **D1** Tech del AS = node-oidc-provider (feasibility: Keycloak no RAR).
- **D2** Topología/redes: AS en `manubank-interna` (polling del MCP) + puerto de host (navegador); **no** target del gateway; Keycloak intacto.
- **D3** Issuer/host dual y cómo reconciliar lo que ve el navegador vs. el polling del MCP (riesgo de integración principal).
- **D4** HTTPS + allowlist: la URL de verificación en `https://…manubank.test`; TLS self-signed + resolución del host; brecha SEC-018.
- **D5** Rutas estilo Keycloak + RAR `payment_initiation` en **JWT access token** ⇒ `binding.py`/`AutorizacionStepUpHttp` sin cambios.
- **D6** Autenticación/consentimiento del usuario en el AS (demo mínimo; consentimiento muestra importe + beneficiario enmascarado).
- **D7** AS fake se conserva para pruebas offline; alcance de cierre de SEC-013 (parcial).

### Phase 1: Design & Contracts (→ data-model.md, contracts/, quickstart.md)

- `data-model.md`: config afectada (`MANUBANK_PAGO_AS_URL`, allowlist), objeto RAR `payment_initiation`, registro del cliente device-grant en el AS, modelo de interacción; invariantes INV-024-*.
- `contracts/as-stepup.md`: endpoints que el MCP consume (`/protocol/openid-connect/auth/device`, `/token`) y **forma del `authorization_details`** que el token debe portar para que el binding coincida; invariantes verificables.
- `quickstart.md`: verificación viva end-to-end (preparar → autorizar en navegador → capturar), binding negativo, AS caído.

### Phase final: Mantenimiento

- **Actualizar `CLAUDE.md`** con las decisiones transversales de esta feature (una línea por decisión, con
  referencia `[024]`): AS de step-up real del borde (node-oidc-provider) con Device Grant + RAR; reutiliza
  `binding.py`/`AutorizacionStepUpHttp` sin cambios; Keycloak intacto; SEC-013 parcial; nueva SEC-018. Solo
  info transversal y relevante para futuras features.
- **Registrar SEC-018** en `WARNING.MD` y actualizar la ficha de **SEC-013** (cierre parcial).
