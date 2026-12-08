# Implementation Plan: Step-up con RAR nativo en Keycloak (extensión Java) y retiro del AS node

**Branch**: `026-stepup-keycloak-rar` | **Date**: 2026-12-08 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/026-stepup-keycloak-rar/spec.md`

## Summary

Reemplazar el AS node (`pago-stepup-as`) por **Keycloak como único authorization server** del step-up,
haciendo que el token del **Device Authorization Grant** porte el `authorization_details` (RAR) que el banco
reverifica (binding, **SEC-015** intacta). Como Keycloak **no soporta RAR en device grant de serie**
(research R1), se implementa una **extensión Java empaquetada en una imagen custom de Keycloak** que (a)
**captura** el `authorization_details` que el MCP envía en la petición device (hoy Keycloak lo descarta) y
(b) lo **emite como claim** en el token vía un **protocol mapper** propio. Se **elimina** `pago-stepup-as`
por completo y se **reutilizan sin cambios de lógica** `binding.py` y `AutorizacionStepUpHttp` del MCP.

**Riesgo central (ruta Y, aceptada por el usuario):** la extensión Java **no es compilable/validable en
este entorno** y el combo *device-grant + RAR* es **terreno no soportado** por Keycloak → el plan entrega un
**scaffold** (proyecto Maven + imagen custom) que requiere **build real + iteración en vivo**; es plausible
que el mecanismo de captura necesite ajustes profundos (incluso aproximarse a un fork de endpoint).

## Technical Context

**Language/Version**: Python 3.11+ (MCP, cambios mínimos de cableado) + **Java 17** (extensión Keycloak,
provider SPI/ProtocolMapper); Maven para el build del JAR.

**Primary Dependencies**: Keycloak server SPI (`keycloak-server-spi`, `-spi-private`) para la extensión;
imagen base `quay.io/keycloak/keycloak:26.8`. Sin dependencias Python nuevas.

**Storage**: ninguna nueva (el `authorization_details` se asocia al device code / sesión en Keycloak).

**Testing**: pytest offline (binding + identidad con el **fake**, sin red); verificación viva = build de la
imagen custom + Device Grant real contra Keycloak (quickstart). La extensión Java **no** tiene test automatizado en este repo (se valida en vivo).

**Target Platform**: contenedores; Keycloak con **imagen custom** y **TLS en `*.manubank.test`** para el
navegador.

**Constraints**: NO relajar SEC-015 (el token DEBE llevar el detalle verificable); NO cambiar el `iss`
central (`keycloak:8080`); el MCP sigue **sin puerto de host**; `AutorizacionStepUpHttp`/`binding.py` sin
cambios de lógica.

**Scale/Scope**: extensión Java + imagen custom + realm + compose + **retiro de node**. Cero cambios en
contrato de tools/system prompt.

## Constitution Check

- **I/II/III/VII** — ✅ sin cambios de prompt, tools ni forma de resultado.
- **IV/V** — ✅ el match de identidad de `025` (`sub` == dueño) se **conserva** en `confirmar_pago`; controles en código.
- **VIII** — ✅ **refuerza**: binding completo (SEC-015) + autorización real; idempotencia intacta.
- **IX** — ✅ offline con el fake; la extensión Java se valida en vivo (quickstart).
- **X. Frontera del Gateway** — ✅ Keycloak ya era AS de borde (expuesto, no target del gateway). La imagen
  custom **no** cambia topología; el MCP sigue sin puerto (polling saliente). El `iss` central no cambia.
- **XI** — ✅ auditoría sin cambios.

**Brechas**: **SEC-018 se ELIMINA** (desaparece el AS node, su TLS y su login local). **SEC-013** cierra su
parte **Device-Grant+RAR** con solución **real** (extensión propia, **sin** features preview). Residuo:
Keycloak con **TLS self-signed** del demo + consola/secretos (clase **SEC-006/SEC-012**, ya existente).

**Resultado**: PASA. Refuerza VIII; elimina SEC-018; cierra parte de SEC-013. Sin violaciones nuevas.

## Project Structure

### Documentation (this feature)

```text
specs/026-stepup-keycloak-rar/
├── plan.md · research.md · data-model.md · quickstart.md
├── contracts/rar-token.md     # forma del token que Keycloak debe emitir (lo que binding.py exige) + INV-026-*
└── checklists/requirements.md
```

### Source Code (repository root)

```text
keycloak-rar-extension/              # [NUEVO] extensión Java (Maven) para RAR en device grant
├── pom.xml
├── src/main/java/…/PaymentAuthorizationDetailsMapper.java   # protocol mapper: emite el claim authorization_details
├── src/main/java/…/DeviceRarCapture.java                    # captura/preserva authorization_details del device request (RIESGO)
├── src/main/resources/META-INF/services/…                   # registro del provider SPI
└── README.md                        # build + riesgos (scaffold no validado)

keycloak/
├── docker/Dockerfile                # [NUEVO] imagen custom: build del JAR → providers/ → `kc.sh build`
├── realms/manubank-realm.json       # [MODIFICAR] cliente device público `stepup-device` + mapper asignado;
│                                     #   QUITAR el cliente `stepup-as` (del AS node)
└── tls/                             # [NUEVO] cert self-signed `*.manubank.test` para Keycloak (browser)

docker-compose.yml                   # [MODIFICAR] keycloak build custom + TLS + hostname browser; mcp-cuentas
                                     #   MANUBANK_PAGO_AS_URL → Keycloak; QUITAR servicio pago-stepup-as
src/shared/config.py                 # [MODIFICAR] MANUBANK_PAGO_AS_CLIENT_ID (cliente device de Keycloak)
src/mcp_cuentas/server.py            # [MODIFICAR mínimo] pasar pago_as_client_id a AutorizacionStepUpHttp

# ELIMINAR por completo:
pago-stepup-as/                      # servicio node + federacion.js + server.js + Dockerfile + tls + README

# SIN CAMBIOS de lógica:
src/mcp_cuentas/binding.py · src/mcp_cuentas/clients/autorizacion_stepup.py · confirmar_pago.py (match sub)
```

**Structure Decision**: nueva carpeta de infraestructura `keycloak-rar-extension/` (Java/Maven) + una
**imagen custom de Keycloak** (`keycloak/docker/Dockerfile`) que hornea el provider. El MCP solo cambia a
**qué AS** apunta (y el `client_id` del cliente device). Todo el core Python de pago/binding se reutiliza.

## Complexity Tracking

| Decisión | Por qué es necesaria | Alternativa descartada porque |
|---|---|---|
| **Extensión Java + imagen custom de Keycloak** | Keycloak no lleva RAR en device grant (research R1); es la única vía para no relajar SEC-015 (ruta Y) | Ruta Z (sin RAR) relaja SEC-015; ruta X (binding parcial) necesita preview (reabre SEC-013). El usuario eligió Y. |
| **Captura del `authorization_details` del device request** | Keycloak lo **descarta**; hay que preservarlo para el mapper | Dejar que Keycloak lo maneje: no lo soporta. **Mayor riesgo del plan** (puede requerir fork de endpoint). |
| **Cliente device público `stepup-device`** | El MCP envía solo `client_id` (sin secreto) al device/token | Reusar `mcp-cuentas` (confidencial): el device grant exigiría auth de cliente que el MCP no envía. |

## Phases

### Phase 0: Research (→ research.md) — **ya hecho**

R1 (Keycloak no RAR en device grant), R2 (auth-code+PAR descartado por callback/Principio X), R3 (carrier
parcial descartado), R4 (TLS/allowlist fijado). **Decisión: ruta Y** (extensión Java).

### Phase 1: Design & Contracts (→ data-model.md, contracts/, quickstart.md)

- `data-model.md`: forma del `authorization_details` que la extensión debe emitir (= lo que `binding.py`
  lee), config del cliente device, config del MCP, invariantes INV-026-*.
- `contracts/rar-token.md`: contrato del token que Keycloak debe producir + endpoints que el MCP consume
  (device-authorization + token poll) + invariantes verificables.
- `quickstart.md`: build de la imagen custom, levantar, Device Grant real, verificar el claim en el token,
  captura; prueba negativa (binding/identidad); retiro de node confirmado.

### Phase final: Mantenimiento

- **`CLAUDE.md [026]`**: step-up con RAR nativo en Keycloak vía extensión Java (imagen custom); se elimina
  `pago-stepup-as`; se reutilizan `binding.py`/`AutorizacionStepUpHttp`; `iss` central intacto; cierra la
  parte Device-Grant+RAR de SEC-013; **SEC-018 eliminada**.
- **`WARNING.MD`**: marcar **SEC-018** como **cerrada/eliminada** (se va el AS node); actualizar **SEC-013**
  (Device-Grant+RAR cerrada con extensión real; OBO-preview sigue). Nota de riesgo: extensión no validada en
  este entorno (integración viva diferida).
