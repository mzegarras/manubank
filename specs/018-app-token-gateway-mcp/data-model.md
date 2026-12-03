# Data Model — 018 Delegación OBO / token-exchange

Fuente canónica de las restricciones de campos. No hay entidades de negocio nuevas; las "entidades"
son **tokens, claims y configuración de identidad**. Las invariantes verificables viven en
`contracts/`.

## 1. Token de usuario delegado (OBO) — credencial principal agente→MCP

JWT firmado por Keycloak, emitido por **token-exchange** y reenviado por el gateway al MCP.

| Claim | Tipo | Regla |
|---|---|---|
| `sub` | string | Identidad del usuario final (del JWT de usuario original). Obligatorio. |
| `aud` | string | **Audiencia del MCP destino** (`manubank-mcp-cuentas` \| `-tarjetas` \| `-reclamos`). Obligatorio; el resource server exige `aud`=su propia audiencia. |
| `scope` | string (espacio-sep) | Debe **contener** el scope de la capacidad invocada (tabla D5). Mínimo privilegio. |
| `act` | object | Cadena de actor: `{ "sub": "<cliente gateway>" }` (y encadenada `{sub: mcp, act:{sub: gateway}}` en el hop al vault). Obligatorio (Principio X v2.0.0). |
| `azp` | string | Cliente autorizado (requester del canje). |
| `exp`/`nbf`/`iat` | int | Vigencia corta (≤ `accessTokenLifespan`). `exp` obligatorio. |
| `iss` | string | Emisor del realm (`$MANUBANK_OIDC_ISSUER`). |
| `conversacionId` | string | Preservado del JWT de usuario (terna sub/azp/conversacionId). |

**Prohibido**: no lleva número de producto ni PII. El LLM **nunca** lo ve (viaja en transporte).

## 2. Token de servicio delegado MCP→vault

Igual que (1) pero `aud`=`manubank-vault`, `scope`∈{`tokens:{tipo}:emitir`,`tokens:{tipo}:resolver`},
`act` encadenado (`gateway→mcp-cuentas`/`-tarjetas`). Emitido por el `ProveedorTokenDelegado` del MCP.

## 3. JWT de usuario (subject token) — entrada al gateway

Emitido por el cliente `app-agente` (direct-grant). **Cambio de realm**: su `aud` pasa de `manubank`
a **`manubank-gateway`** (el party que canjea debe ser audiencia válida del subject). Mantiene
`sub`/`azp`/`conversacionId`. Viaja en la cabecera **`x-user-authorization`** (no en `Authorization`).

## 4. App-token de servicio del agente (borde) — sin cambio funcional

Client-credentials del cliente `agente-manubank`, `aud=manubank-gateway`, en `Authorization: Bearer`.
Sigue siendo la **identidad de servicio del agente** en el borde (política apiKey de la ruta MCP).

## 5. Taxonomía de audiencias (realm)

| Audiencia | Consumidor (valida `aud`=esta) | Emisor del token |
|---|---|---|
| `manubank-gateway` | Gateway (route-level JWT auth del subject) | `app-agente` (usuario), `agente-manubank` (servicio) |
| `manubank-mcp-cuentas` | MCP de Cuentas | token-exchange del gateway |
| `manubank-mcp-tarjetas` | MCP de Tarjetas | token-exchange del gateway |
| `manubank-mcp-reclamos` | MCP de Reclamos | token-exchange del gateway |
| `manubank-vault` | Vault de tokenización | token-exchange del MCP |

> `manubank-mcp` (compartida) **se elimina**; la reemplazan las tres por-MCP.

## 6. Taxonomía de scopes (realm)

- **Capacidad** (nuevos clientScopes): `cuentas:leer`, `cuentas:movimientos:leer`, `tarjetas:leer`,
  `tarjetas:movimientos:leer`, `reclamos:preparar`, `reclamos:presentar`, `reclamos:leer`.
- **Tipo (vault, existentes)**: `tokens:cuenta:emitir`, `tokens:cuenta:resolver`,
  `tokens:tarjeta:emitir`, `tokens:tarjeta:resolver`.

Cada requester (gateway / mcp-*) solo puede obtener en el canje los scopes/audiencias que su política
permita (Client Policies + parameterized-scopes).

## 7. Clientes del realm (cambios)

| Cliente | Hoy | Cambio 018 |
|---|---|---|
| `app-agente` (usuario, direct-grant) | `aud=manubank` | `aud=manubank-gateway` |
| `gateway-manubank` (servicio) | `aud=manubank-mcp` | **token-exchange habilitado (V2 + delegation)**; puede pedir audiencias `manubank-mcp-*` y scopes de capacidad |
| `mcp-cuentas` (servicio) | `aud=manubank-vault`, scopes tipo cuenta | **token-exchange habilitado** para el hop al vault (subject=token entrante) |
| `mcp-tarjetas` (servicio) | `aud=manubank-vault`, scopes tipo tarjeta | **token-exchange habilitado** para el hop al vault |
| `mcp-reclamos` (servicio) | `aud=manubank-mcp` | `aud=manubank-mcp-reclamos` (no usa vault) |
| `agente-manubank` (servicio) | `aud=manubank-gateway` | sin cambio (app-token de borde) |

## 8. Configuración (`src/shared/config.py`, aditivo)

| Var de entorno | Significado |
|---|---|
| `MANUBANK_APP_TOKEN_AUDIENCE` (ya existe) | `aud` esperada del token delegado entrante en cada servicio (por-servicio: `manubank-mcp-cuentas`/…/`manubank-vault`). |
| `MANUBANK_SCOPE_REQUERIDO_*` (nuevo, por tool) | Scope de capacidad que exige cada tool (o derivado en código del nombre de la tool). |
| `MANUBANK_TOKEN_EXCHANGE_URL` (nuevo) | Endpoint de token-exchange del STS (para el `ProveedorTokenDelegado` del MCP). |
| `MANUBANK_OIDC_CLIENT_ID`/`_SECRET` (ya existen) | Identidad del requester del canje (p. ej. `mcp-cuentas`). |
| `MANUBANK_AUTH_FAKE` (ya existe) | Ruta de prueba: sin firma; el middleware **igual** comprueba `aud`/`scope` sobre claims. |

## 9. Auditoría (`src/shared/auditoria.py`, aditivo)

Reutiliza `token_invalido` para rechazos de credencial. **Opcional**: campo neutro `capacidad`/`scope`
exigido (no PII) para el intento rechazado. Nunca el token, el `act`, el `sub` en claro ni el número.
