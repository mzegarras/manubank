# Contrato — Token de aplicación y autenticación de los 3 tramos `[017]`

Ámbito: `ProveedorTokenServicio` (adquisición client-credentials) y la **autenticación verificada** en
los tramos agente→gateway, gateway→MCP y MCP→vault (C3). Pruebas:
`tests/contract/test_tokens_servicio_y_hops.py` (+ unit del proveedor).

## `ProveedorTokenServicio` (`src/shared/seguridad/cliente_credenciales.py`)

```text
token() -> str   # access_token cacheado; renueva si quedan < margen_seg para exp
```

- **INV-K9** — `token()` hace client-credentials contra `OIDC_TOKEN_URL` con `client_id`/`client_secret`
  y **cachea** el `access_token` hasta ~`exp` (renovación esporádica, no por petición).
- **INV-K10** — **Fail-closed** (FR-011b): si Keycloak no responde y no hay token vigente ⇒ lanza
  `TokenServicioNoDisponible`; el egress **no** procede sin token (nunca “anónimo”).
- **INV-K11** — El token de aplicación viaja **solo** en `Authorization: Bearer`; el **JWT de usuario
  nunca** va en `Authorization` (IV / FR-010). En el cliente del vault, el JWT de usuario sigue en
  `X-User-Token`.

## Tramo agente→gateway (borde, D6)

- **INV-K12** — El agente presenta el token de servicio de `agente-manubank`; el gateway **verifica**
  el JWT (JWKS del realm, `aud=manubank-gateway`). Una petición de borde **sin** token verificable es
  rechazada **antes** de alcanzar MCP o modelo.

## Tramo gateway→MCP (middleware del MCP, D7)

- **INV-K13** — El gateway presenta a cada MCP un token de servicio (`gateway-manubank`,
  `aud=manubank-mcp`). El MCP **verifica** ese `Authorization: Bearer` (JWKS) en un middleware; sin
  token verificable ⇒ **401**, sin ejecutar el handler. Una invocación **directa** al MCP (sin pasar por
  el gateway) sin ese token también es rechazada.
- **INV-K14** — El JWT de **usuario** sigue llegando como **argumento** `jwt_usuario` del `tools/call`,
  **no** en `Authorization` (coexisten sin confundirse; presentar el app-token como JWT de usuario falla
  por `aud`, INV-K5).
- **INV-K14f** — Con `MANUBANK_AUTH_FAKE=true` el middleware se **desactiva** (ruta de prueba), sin
  afectar la lógica de las tools.

## Tramo MCP→vault (fin del modo relajado, D7/FR-009)

- **INV-K15** — El vault **verifica** el `Authorization: Bearer` entrante (JWKS, `aud=manubank-vault`) y
  **exige** el scope de la acción/tipo (`tokens:{tipo}:{accion}`). Un token sin el scope requerido ⇒
  **403**; un token no verificable ⇒ **401**. Se elimina la rama “scopes `None` ⇒ se permite” (SEC-005).
- **INV-K16** — `mcp-cuentas` resuelve/emite solo `cuenta`; `mcp-tarjetas` solo `tarjeta` (mínimo
  privilegio, X). `mcp-reclamos` no presenta token al vault (no tokeniza). Ante 401/403 del vault, el MCP
  mapea a `error_origen`, **nunca** devuelve el valor en claro.
- **INV-K16f** — Con `MANUBANK_AUTH_FAKE=true` la exigencia de verificación/scope del vault se relaja
  (ruta de prueba) para los tests que no levantan Keycloak.

## Idempotencia (sin regresión de `013`)

- **INV-K17i** — Un reintento del egress tras **renovar** el token de servicio no duplica efectos: la
  idempotencia de escritura de reclamos (token→folio) sigue garantizando reclamo único.
