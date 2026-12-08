# Contrato — Inventario verificable de "cero referencia"

El resultado central de la feature (US1, FR-003, SC-001) es verificable con **grep**: tras el retiro, los
términos del mecanismo retirado **no** aparecen en código/config/documentación activa. Las únicas apariciones
permitidas están en `specs/` históricos (`019`/`024`/`025`), marcados *Retirado*.

## Términos que DEBEN desaparecer de código/config/docs activos

Ámbito de búsqueda: **código y configuración viva** — `src/`, `tests/`, `docker-compose.yml`, `keycloak/`,
`.env.example`. La **documentación** (`WARNING.MD`, `CLAUDE.md`, `README.md`, `specs/`) describe lo retirado
en **pasado** (registro de la brecha/decisión, Q2); no es parte del ámbito de "cero referencia viva".

| Término / patrón | Dónde vivía |
|---|---|
| `device` / `Device Grant` / `device_code` / RFC 8628 | handlers, cliente de autorización, modelos, docs |
| `oidc-provider` / `node-oidc-provider` | compose, README, CLAUDE |
| `pago-stepup-as` / `pago_stepup_as` / `stepup-as` | compose, keycloak realm, README |
| `AutorizacionStepUp` / `autorizacion_stepup` | MCP (cliente), agente (interacción) |
| `binding_coincide` / `src/mcp_cuentas/binding` | handler `confirmar_pago` |
| `token_transaccion` / `beneficiario_hash` / `derivar_hash_beneficiario` | intent, preparar, core client |
| `validar_url_autorizacion` / `url_allowlist` (si se retira) | handler, interacción del agente |
| `PAGO_AS` / `MANUBANK_PAGO_AS_URL` / `MANUBANK_PAGO_AS_VERIFY_TLS` / `MANUBANK_STEPUP_OIDC_*` | config, compose, .env |
| estados `requiere_autorizacion` / `pago_pendiente` / `pago_no_autorizado` | resultado, auditoría |

## Elementos de infraestructura que DEBEN eliminarse

- **Servicio** `pago-stepup-as` en `docker-compose.yml` (build, env, `ports: 9005`, alias `auth.manubank.test`).
- **`depends_on: pago-stepup-as`** y el bloque de env `MANUBANK_PAGO_AS_*` del servicio `mcp-cuentas`.
- **Cliente `stepup-as`** en `keycloak/realms/manubank-realm.json` (clientId, secret, redirectUris).
- **Archivos** `src/mcp_cuentas/clients/autorizacion_stepup.py`, `src/mcp_cuentas/binding.py`,
  `src/agent/autorizacion/interaccion_stepup.py` (y `url_allowlist.py` / `derivar_hash_beneficiario` si quedan
  sin uso).

## Invariantes verificables

- **INV-029-10 (cero referencia viva)**: un grep de los términos de la tabla sobre el ámbito de código/config
  (`src/`, `tests/`, `docker-compose.yml`, `keycloak/`, `.env.example`) devuelve **0 coincidencias**. La
  documentación (WARNING/CLAUDE/README/specs) puede nombrarlos en pasado (registro del retiro).
- **INV-029-11 (compose válido)**: `docker compose config` resuelve sin referencias colgantes y **no** define
  `pago-stepup-as`; `mcp-cuentas` **no** tiene `ports` ni `depends_on: pago-stepup-as`.
- **INV-029-12 (realm limpio)**: `manubank-realm.json` no contiene el cliente `stepup-as`; el resto del realm
  (identidad/OBO/audiencias) permanece.
- **INV-029-13 (suite verde)**: `pytest -q` pasa sin red, sin archivos de prueba rotos ni *imports* colgantes.
- **INV-029-14 (specs históricos marcados)**: `specs/024-*` y `specs/025-*` tienen **Status**: *Retirado*.
  Los términos solo pueden seguir apareciendo en documentación (specs históricos, WARNING/CLAUDE/README), en
  **pasado**; nunca en código/config viva.
