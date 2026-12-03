# Contrato — Realm de Keycloak y helper de usuario de prueba `[017]`

Ámbito: estructura del realm versionado (`keycloak/realms/manubank-realm.json`, `--import-realm`) y el
helper de prueba que mina el JWT de usuario (C1/D5). Prueba de contrato (sobre el JSON, sin levantar
Keycloak): `tests/contract/test_keycloak_realm.py`.

## Invariantes de estructura del realm

- **INV-K17** — El realm `manubank` define **exactamente** los clientes de servicio
  `agente-manubank`, `gateway-manubank`, `mcp-cuentas`, `mcp-tarjetas`, `mcp-reclamos`
  (`serviceAccountsEnabled=true`, `standardFlowEnabled=false`, `publicClient=false`) y el cliente de
  usuario de prueba `app-agente` (`directAccessGrantsEnabled=true`).
- **INV-K18** — El token de usuario de prueba lleva la **terna**: `sub` alineado con las fixtures
  (`cli-001`), `azp=app-agente` y un claim `conversacionId` (mapper por-parámetro; *fallback*: atributo
  de usuario). Sin la terna, el verificador lo rechaza (INV-K7).
- **INV-K19** — Los scopes de vault existen y están asignados **solo** a quien los necesita:
  `mcp-cuentas` → `tokens:cuenta:{emitir,resolver}`; `mcp-tarjetas` → `tokens:tarjeta:{emitir,resolver}`;
  `mcp-reclamos` → **sin** scopes de vault (mínimo privilegio, X).
- **INV-K20** — Las **audiencias** están mapeadas por consumidor: tokens para el gateway
  (`aud=manubank-gateway`), para los MCP (`aud=manubank-mcp`) y para el vault (`aud=manubank-vault`);
  de modo que cada verificador exige su `aud` y una credencial de otro propósito falla (FR-010 / INV-K5).

## Helper de usuario de prueba (`scripts/token_usuario.*`)

- **INV-K21** — El helper obtiene el JWT de usuario por **direct-grant** (usuario+password de prueba,
  cliente `app-agente`), permitiendo indicar `sub`/`conversacionId`, y lo entrega al **borde** del
  agente (p. ej. `MANUBANK_DEMO_JWT`), **nunca** al modelo ni a un argumento visible (IV). No construye
  UI de login (C1).
- **INV-K22** — El helper **no** vive en el agente ni es invocable por el LLM; es utilidad de
  prueba/borde. El agente lo consume ya minado (fuera de banda), como hoy con `MANUBANK_DEMO_JWT`.

## Red (Principio X)

- **INV-K23** — Keycloak se multi-homea en `manubank-borde`, `manubank-interna` y `manubank-vault`;
  **no** se une a `manubank-observabilidad` ni es `target` del gateway. El agente permanece solo en
  `borde` (alcanza gateway + Keycloak) y **no** puede alcanzar MCP ni vault (D9). Verificable en el
  quickstart (el agente no resuelve `mcp-cuentas`/`tokenizacion` por red).
