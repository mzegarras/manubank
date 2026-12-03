# Contrato — Delegación OBO (invariantes verificables)

Invariantes que las pruebas de contrato/integración y las evals estructurales comprueban. Agrupadas
por tramo. `INV-G*` gateway, `INV-M*` MCP resource-server, `INV-V*` vault, `INV-R*` realm, `INV-A*`
agente/borde, `INV-SEC*` brechas.

## Gateway (agente→MCP) — `INV-G*`

- **INV-G1**: La ruta MCP (:3000) tiene una **política route-level JWT auth** que valida el JWT de
  usuario (`aud=manubank-gateway`, firma, `exp`) leído de `x-user-authorization`, y **rechaza** antes
  de cualquier canje si es inválido/ausente/expirado.
- **INV-G2**: La ruta MCP conserva la **apiKey de borde** (`$MANUBANK_GATEWAY_API_KEY`) en
  `Authorization` como identidad de servicio del agente (no se elimina).
- **INV-G3**: Cada target declara `backendAuth.oauthTokenExchange` con `grantType: tokenExchange`,
  `subjectToken` = cabecera `x-user-authorization`, `audiences` = la audiencia **de ese** MCP, y
  `scopes` = los de las capacidades de ese MCP; el `clientAuth` es el del cliente `gateway-manubank`.
- **INV-G4**: El token reenviado al MCP lleva `aud` del target, `scope` solicitado y `act`=gateway;
  **ningún** target recibe la audiencia de otro.
- **INV-G5**: La ruta del **modelo (:4000) no cambia** (sin JWT-auth de usuario ni token-exchange).
- **INV-G6**: El vault y el core **no** son targets del gateway (Principio X; se mantiene de `[011]`).

## MCP resource-server (cada MCP) — `INV-M*`

- **INV-M1**: Antes de la lógica de negocio, el MCP valida el token entrante: firma (JWKS), `iss`,
  **`aud`=su propia audiencia**, `exp`/`nbf`, `alg` seguro (rechaza `none`).
- **INV-M2**: El MCP exige el **scope de la capacidad** invocada (tabla D5); un token sin ese scope
  ⇒ rechazo, **sin** tocar el core/vault.
- **INV-M3** (anti passthrough): un token con `aud` de **otro** MCP ⇒ rechazo por audiencia.
- **INV-M4** (fail-closed): token ausente/inválido/expirado, o JWKS inalcanzable sin clave vigente ⇒
  rechazo; nunca procede "anónimo".
- **INV-M5**: El rechazo **no** revela motivo técnico; mapea a `no_autenticado` (credencial) o
  `error_origen` (indisponibilidad), y audita `token_invalido` **sin** token/`sub` en claro
  (Principio XI).
- **INV-M6**: La **pertenencia** sobre el recurso sigue validándose por `sub` en el core (el scope
  **no** sustituye el ownership): token con scope correcto pero recurso ajeno ⇒ `no_pertenece`
  indistinguible (patrón `[005]`/`[009]`).

## Vault (MCP→vault) — `INV-V*`

- **INV-V1**: El vault exige `aud=manubank-vault` en el token delegado entrante (verificación de
  firma/`iss`/`exp`); audiencia ajena ⇒ rechazo.
- **INV-V2**: El vault **exige** el scope de tipo (`tokens:{tipo}:{emitir|resolver}`) según la
  operación/tipo; token sin el scope ⇒ rechazo. **Fin del modo relajado** (SEC-005).
- **INV-V3**: Fallo de verificación/canje ⇒ el MCP responde `error_origen`, **nunca** número en claro.

## Realm Keycloak — `INV-R*`

- **INV-R1**: Existen audiencias `manubank-mcp-cuentas`/`-tarjetas`/`-reclamos` y `manubank-vault`; la
  audiencia compartida `manubank-mcp` **ya no** se asigna a los MCP de cuentas/tarjetas.
- **INV-R2**: El JWT de usuario (`app-agente`) lleva `aud=manubank-gateway`.
- **INV-R3**: Los clientes `gateway-manubank`, `mcp-cuentas`, `mcp-tarjetas` tienen **token-exchange
  habilitado**; existen los clientScopes de capacidad (tabla §6 del data-model).
- **INV-R4**: Keycloak arranca con `--features=token-exchange-delegation,parameterized-scopes`
  (preview) en el compose.

## Agente / borde — `INV-A*`

- **INV-A1** (Principio IV, eval estructural): **ninguna** tool del agente declara un parámetro de
  identidad; `jwt_usuario` **ya no** se inyecta como argumento del `tools/call`.
- **INV-A2**: El cliente del gateway envía el JWT de usuario por `x-user-authorization` (por
  petición) y el app-token por `Authorization`; la sesión MCP persistente sigue
  **identidad-agnóstica** (`[014]`).
- **INV-A3**: El LLM **nunca** ve el token delegado ni el JWT de usuario (ni en schema, ni en
  argumentos, ni en resultados).

## Brechas — `INV-SEC*`

- **INV-SEC002**: El test objetivo de SEC-002 afirma que un call gateway→MCP **sin** token delegado
  válido audience-bound se rechaza antes del core ⇒ **CERRADA**.
- **INV-SEC005**: El test objetivo de SEC-005 afirma que el vault rechaza sin scope de tipo ⇒
  **CERRADA**.
- **INV-SEC013**: WARNING.MD registra la dependencia de features preview de Keycloak (nueva,
  aceptada, solo prueba).
