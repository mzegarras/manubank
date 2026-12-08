# Implementation Plan: Federación del login del AS de step-up a Keycloak (SSO)

**Branch**: `025-federacion-keycloak-stepup` | **Date**: 2026-12-08 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/025-federacion-keycloak-stepup/spec.md`

## Summary

El AS de step-up `pago-stepup-as` (`024`) autentica hoy con un **usuario local** (SEC-018). Esta feature
**federa** su login a **Keycloak**: la interacción de login del AS actúa como **cliente OIDC (RP)** contra
Keycloak (authorization code); el usuario se autentica con su **identidad real** (SSO) y el AS obtiene su
`sub`. Ese `sub` viaja en el token de step-up y el **MCP verifica que coincide con el dueño del pago**
(US2) antes de capturar. El resto del step-up (Device Grant + RAR + binding de `024`/`020`) **no cambia**.

Esta feature **sí modifica el realm de Keycloak** (un cliente nuevo `stepup-as` con authorization-code) —a
diferencia de `024`— y añade una dependencia Node al AS (cliente OIDC). Riesgo principal: el **split de
host frontend/backend de Keycloak** para que el **navegador** alcance el endpoint de autorización sin
romper el `iss` interno que usan el resto de servicios. Como `024`, el servicio Node **no es validable en
vivo aquí**.

## Technical Context

**Language/Version**: Python 3.11+ (cambio mínimo en `mcp_cuentas` para el match de `sub`); **Node.js** en
el AS (se añade un cliente OIDC, p. ej. `openid-client`)

**Primary Dependencies**: `openid-client` (RP OIDC en el AS) — dependencia Node nueva; sin dependencias
Python nuevas

**Storage**: ninguna nueva (sesión de interacción del AS en su almacén; no se guardan usuarios)

**Testing**: pytest offline (el match de `sub` se prueba con dobles, sin red) + quickstart de verificación
viva (brokering real contra Keycloak en el navegador)

**Target Platform**: contenedores; Keycloak y el AS alcanzables por el **navegador del host**

**Project Type**: microservicios + agente; se amplía el servicio de borde `pago-stepup-as` y el realm

**Constraints**: NO cambiar el `iss` que ya usan MCP/core/vault/gateway (`http://keycloak:8080/realms/manubank`);
el AS sigue sin ser target del gateway; fail-closed si Keycloak no autentica

**Scale/Scope**: un cliente nuevo en el realm + brokering OIDC en el AS + una comparación de `sub` en el
MCP. Cero cambios en contrato de tools/system prompt.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I / II / III / VII** — ✅ sin cambios en prompt, tools ni forma de resultado.
- **IV. Identidad desde la sesión** — ✅ **refuerza**: la identidad del autorizador se obtiene de la
  autenticación en Keycloak (no de un parámetro) y se **verifica contra el dueño** del pago. Ninguna tool
  recibe identidad como argumento.
- **V. Controles fuera del modelo** — ✅ el match identidad↔dueño se verifica en código (MCP), no en el LLM.
- **VI** — ✅ sin datos nuevos no confiables al modelo.
- **VIII. Operaciones con efecto** — ✅ **refuerza**: la aprobación ahora prueba que **el dueño** autorizó,
  no "alguien". Idempotencia/reserva/captura intactas.
- **IX. Evals** — ✅ el match de `sub` se cubre con una prueba offline (doble); el brokering vivo por
  quickstart.
- **X. Frontera de confianza del Gateway** — ✅ el AS sigue de **borde**, no target del gateway; Keycloak ya
  estaba expuesto. El AS como **RP** usa el backchannel interno a Keycloak y el frontchannel por el
  navegador; no abre rutas del agente a servicios internos. El `iss` central no cambia.
- **XI. Auditoría sin PII** — ✅ sin cambios; nunca se audita el `sub` en claro (ya se hashea).

**Reduce SEC-018**: desaparece el usuario/credencial local del AS. **Residuos**: el **TLS self-signed** del
demo permanece (SEC-018 residual), y el cliente `stepup-as` usa un **secreto de prueba** (clase SEC-012).

**Resultado**: PASA. Refuerza Principios IV/VIII; no introduce brechas estructurales nuevas (residuos de
demo documentados).

## Project Structure

### Documentation (this feature)

```text
specs/025-federacion-keycloak-stepup/
├── plan.md
├── research.md          # Fase 0: brokering OIDC en el AS, cliente del realm, split host KC, propagación/match de sub
├── data-model.md        # Fase 1: cliente del realm, identidad del autorizador, config, invariantes
├── contracts/
│   └── federacion-stepup.md   # Contrato del brokering + match de sub (INV-025-*)
├── checklists/requirements.md
└── tasks.md             # (/speckit-tasks)
```

### Source Code (repository root)

```text
pago-stepup-as/                      # [MODIFICAR] el AS federa el login a Keycloak
├── server.js                        #   la interacción de login pasa de form local → RP OIDC a Keycloak;
│                                     #   accountId = sub de Keycloak; se elimina el usuario demo local
├── federacion.js                    # [NUEVO] cliente OIDC (openid-client) hacia Keycloak + callback
└── package.json                     # [MODIFICAR] + dependencia openid-client

keycloak/realms/manubank-realm.json  # [MODIFICAR] nuevo cliente `stepup-as` (confidential, standardFlow,
                                     #   redirectUris = callback del AS). ESTA feature SÍ toca el realm.

docker-compose.yml                   # [MODIFICAR] el AS gana la config del brokering (issuer KC, client
                                     #   id/secret, URL frontend de KC para el navegador); pago-stepup-as
                                     #   multi-homeado para alcanzar a Keycloak por backchannel

src/mcp_cuentas/handlers/confirmar_pago.py  # [MODIFICAR, mínimo] comparar el `sub` del token de step-up con
                                     #   el `sub` del IntentPago antes de capturar (US2); mismatch ⇒ pago_no_autorizado

# SIN CAMBIOS: binding.py (binding de importe/beneficiario), AutorizacionStepUpHttp, tools, system prompt,
#   el resto del realm, gateway config.
```

**Structure Decision**: se amplía el AS de borde `pago-stepup-as` (brokering) y el realm (cliente nuevo),
más una comparación de `sub` **contenida** en el handler de confirmación del MCP. El `iss` central de la
plataforma **no** cambia (clave para no romper MCP/core/vault/gateway).

## Complexity Tracking

| Decisión que añade complejidad | Por qué es necesaria | Alternativa más simple descartada porque |
|---|---|---|
| Brokering OIDC en el AS (`openid-client`) | Es el mecanismo de federación: el AS se autentica contra Keycloak como RP | Login local (estado `024`): es justo SEC-018, lo que se quiere eliminar |
| Cliente nuevo `stepup-as` en el realm (toca `manubank-realm.json`) | Keycloak necesita un cliente authorization-code con el redirect del AS | Reusar un cliente existente: ninguno tiene `standardFlowEnabled` ni el redirect del AS |
| Match de `sub` en `confirmar_pago` (US2) | Es el valor de seguridad: probar que **el dueño** autorizó | Omitirlo: la federación quedaría como mera comodidad (sin endurecer identidad) |

## Phases

### Phase 0: Research (→ research.md)

- **D1** Brokering OIDC en el AS: la interacción de login ejecuta auth-code contra Keycloak (RP), elimina el usuario local.
- **D2** Cliente `stepup-as` en el realm (confidential, standardFlow, redirectUris del AS; secreto de prueba, clase SEC-012).
- **D3** **Split host de Keycloak (riesgo principal)**: el navegador debe alcanzar el endpoint de autorización **sin** cambiar el `iss` interno (`http://keycloak:8080`) que usan los demás servicios.
- **D4** Propagación y **match de `sub`**: `accountId = sub` de Keycloak → `sub` del token de step-up → el MCP lo compara con `IntentPago.sub`.
- **D5** No-regresión: fake offline, Device Grant + RAR + binding de `024`/`020` intactos; alcance de reducción de SEC-018.

### Phase 1: Design & Contracts (→ data-model.md, contracts/, quickstart.md)

- `data-model.md`: cliente del realm, identidad del autorizador, config del AS; invariantes INV-025-*.
- `contracts/federacion-stepup.md`: contrato del brokering (qué pide el AS a Keycloak) + regla del match de `sub`; invariantes verificables.
- `quickstart.md`: verificación viva (SSO real + match identidad↔dueño + fail-closed con Keycloak caído).

### Phase final: Mantenimiento

- **Actualizar `CLAUDE.md`** con las decisiones transversales `[025]`: el AS de step-up federa su login a
  Keycloak (SSO, RP OIDC), elimina el usuario local; el MCP verifica `sub` del autorizador == dueño del
  pago; realm gana el cliente `stepup-as`; `iss` central sin cambios; reduce SEC-018.
- **Actualizar `WARNING.MD`**: reducir **SEC-018** (sin login local; residuos TLS + secreto de prueba) y,
  si procede, nota de clase SEC-012 por el secreto del cliente `stepup-as`.
