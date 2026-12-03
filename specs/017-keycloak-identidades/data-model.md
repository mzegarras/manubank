# Data Model — Identidades con Keycloak (`017`)

Entidades y estructuras de esta feature. No hay entidades de negocio nuevas: son **identidades**,
**tokens** y **configuración** de seguridad. La fuente canónica de restricciones de campos es este
archivo; los invariantes verificables viven en `contracts/`.

## 1. Realm y clientes (Keycloak) — `keycloak/realms/manubank-realm.json`

### Realm
- `realm`: `manubank`
- `enabled`: `true`
- Emisor efectivo (`iss`): `{MANUBANK_OIDC_ISSUER}` = `http://keycloak:8080/realms/manubank` (en
  Docker) — valor exacto fijado en el export y en `docker-compose`.

### Clientes de servicio (client-credentials)
Todos: `serviceAccountsEnabled=true`, `standardFlowEnabled=false`, `publicClient=false`,
`clientAuthenticatorType=client-secret`. Una identidad por componente (mínimo privilegio, X / FR-007).

| client_id | Lo usa | Presenta token a | Scopes / audiencia |
|-----------|--------|------------------|--------------------|
| `agente-manubank` | Agente (egress) | Gateway (rutas `mcp` y `llm`) | `aud=manubank-gateway` |
| `gateway-manubank` | agentgateway (backend-auth) | MCPs | `aud=manubank-mcp` |
| `mcp-cuentas` | MCP de cuentas | Vault | `aud=manubank-vault`; scopes `tokens:cuenta:emitir`, `tokens:cuenta:resolver` |
| `mcp-tarjetas` | MCP de tarjetas | Vault | `aud=manubank-vault`; scopes `tokens:tarjeta:emitir`, `tokens:tarjeta:resolver` |
| `mcp-reclamos` | MCP de reclamos | (no tokeniza) | sin scopes de vault |

### Cliente y usuario de prueba (direct-grant, C1/D5)
- Cliente `app-agente`: `directAccessGrantsEnabled=true` (público o confidencial de prueba).
- Usuario de prueba: `username=cli-001` (alineado con el `sub` de las fixtures), con credenciales de
  prueba; `sub` del token = id del usuario (o un mapper que fije `sub=cli-001` para alinear con el core
  fake — ver INV-K18).
- **Mappers**:
  - `aud`: fija la audiencia según el consumidor (mapper *Audience*).
  - `azp`: el claim estándar `azp` = client_id autorizado (`app-agente`).
  - `conversacionId`: mapper que proyecta el valor pedido en la petición de token al claim
    `conversacionId` (D5); *fallback* de prueba: atributo de usuario.

## 2. `VerificadorJwt` (contrato transversal) — `src/shared/seguridad/verificacion.py`

```text
Protocol VerificadorJwt:
    validar(token: str | None) -> ContextoDeSeguridad   # lanza ContextoInvalido si no es utilizable
```

Implementaciones:
- **`VerificadorOIDC`** — campos: `jwks_client: PyJWKClient`, `issuer: str`, `audience: str | list`,
  `algoritmos: list[str] = ["RS256"]`. `validar`:
  1. `signing_key = jwks_client.get_signing_key_from_jwt(token)` (cachea por `kid`, refetch si `kid`
     desconocido → rotación, FR-012);
  2. `claims = jwt.decode(token, signing_key.key, algorithms=algoritmos, audience=audience,
     issuer=issuer, options={"require": ["exp"]})`;
  3. extrae y valida la terna (`sub`, `azp`, `conversacionId`) → `ContextoDeSeguridad`.
  Cualquier fallo (`PyJWTError`, `PyJWKClientError`, terna ausente) ⇒ `ContextoInvalido`.
- **`VerificadorSinFirma`** — solo prueba: decodifica sin verificar firma y extrae la terna (equivale a
  la rama actual de `validar_jwt` sin secreto). Validación de `exp`: NO (es ruta de prueba explícita).

Fábrica **`verificador_desde_config(config) -> VerificadorJwt`** (D3):
- `config.auth_fake` → `VerificadorSinFirma`;
- else si falta `oidc_issuer`/`jwks` → **lanza `ConfiguracionInsegura`** (fail-closed de arranque);
- else → `VerificadorOIDC(...)`.

`ContextoDeSeguridad` (existente) **no cambia**: `sub`, `azp`, `conversacion_id`, `particion`.

## 3. `ProveedorTokenServicio` — `src/shared/seguridad/cliente_credenciales.py`

```text
class ProveedorTokenServicio:
    __init__(token_url, client_id, client_secret, *, margen_seg=30, http=None, ahora=None)
    token() -> str            # access_token cacheado; renueva si quedan < margen_seg para exp
```
- Hace `POST {token_url}` `grant_type=client_credentials` (+ `client_id`/`client_secret`); cachea
  `access_token` y su `exp`.
- **Fail-closed** (FR-011b): si Keycloak no responde y no hay token vigente ⇒ lanza
  `TokenServicioNoDisponible`. El consumidor del egress deja fallar seguro (agente/MCP → `error_origen`
  o rechazo), **nunca** procede sin token.
- `ahora`/`http` inyectables (determinismo en tests; sin red).

Consumidores:
- `GatewayMcpBridge._cabeceras()` → `Authorization: Bearer {proveedor.token()}` (reemplaza el string
  estático `app_token`). El JWT de usuario **no** va aquí (IV).
- `TokenizacionHttp._headers()` → `Authorization: Bearer {proveedor.token()}` (token con scopes del
  MCP). `X-User-Token` sigue llevando el JWT de usuario.
- `app._construir_llm()` → token en la ruta LLM (D6; limitación de refresco en vivo documentada).

## 4. Configuración (`src/shared/config.py`) — campos nuevos

| Campo (env) | Tipo | Default | Uso |
|-------------|------|---------|-----|
| `MANUBANK_OIDC_ISSUER` | str\|None | None | Emisor del realm; base para JWKS/token URL y claim `iss` esperado |
| `MANUBANK_OIDC_JWKS_URL` | str\|None | `{issuer}/protocol/openid-connect/certs` | Claves públicas (verificación offline) |
| `MANUBANK_OIDC_TOKEN_URL` | str\|None | `{issuer}/protocol/openid-connect/token` | Endpoint client-credentials |
| `MANUBANK_JWT_AUDIENCE` | str\|None | None | `aud` esperada del JWT de **usuario** en esta frontera |
| `MANUBANK_APP_TOKEN_AUDIENCE` | str\|None | None | `aud` esperada del **app-token** entrante (gateway→MCP: `manubank-mcp`; MCP→vault: `manubank-vault`) |
| `MANUBANK_OIDC_CLIENT_ID` | str\|None | None | Identidad de servicio del componente (egress) |
| `MANUBANK_OIDC_CLIENT_SECRET` | str\|None | None | Secreto de cliente (por entorno, nunca en código) |
| `MANUBANK_AUTH_FAKE` | bool | **false** | Ruta de prueba sin verificar (desactiva guardia y middleware). Seguro por defecto (D3) |
| `jwt_algoritmo` (`MANUBANK_JWT_ALG`) | str | `HS256`→`RS256` con OIDC | Algoritmo fijado en `decode` (rechaza `alg=none`) |

`jwt_secret` (HS256) se conserva solo para `VerificadorSinFirma`/best-effort de `conversacionId`.
Propiedad nueva sugerida: `config.oidc_configurado` = `bool(oidc_issuer y jwks_url)`.

## 5. Relaciones y flujo (resumen)

```text
Usuario(cli-001) --direct-grant--> Keycloak --JWT(sub,azp,conversacionId, firmado)--> [helper/borde]
    --(fuera de banda, ContextVar)--> Agente --(argumento jwt_usuario del tools/call)--> MCP.verifica(JWKS)

Agente --cc-token(agente-manubank)--> Gateway.verifica(JWKS, aud=manubank-gateway)
Gateway --cc-token(gateway-manubank)--> MCP.verifica(JWKS, aud=manubank-mcp)   [middleware D7]
MCP(cuentas/tarjetas) --cc-token(mcp-*, scope tokens:*)--> Vault.verifica(JWKS, aud=manubank-vault) + exige scope
```

Separación de credenciales (FR-010): `Authorization` = **app-token** (servicio, audiencia de servicio);
JWT de **usuario** = argumento/`X-User-Token` (identidad de usuario). Audiencias distintas ⇒ presentar
uno como el otro **falla** la verificación de `aud`.

## 6. Estados / contrato

- **Sin estados nuevos** (FR-013). Fallo de identidad del usuario ⇒ `no_autenticado` (reutilizado).
- Fallo del app-token entrante (gateway→MCP / MCP→vault) ⇒ **401** HTTP en el borde del destino
  (antes del handler); el cliente lo mapea como corresponde (el bridge del agente → `error_origen`; el
  MCP ante vault 401/403 → `error_origen`, nunca valor en claro).
- `auditoria.Resultado` **no** suma estados nuevos; reutiliza `no_autenticado`/`token_invalido`
  existentes. La auditoría nunca registra tokens ni `sub` en claro (XI / FR-014).
