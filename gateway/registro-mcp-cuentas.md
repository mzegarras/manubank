# Registro del MCP de Cuentas en el MCP Gateway (T007 de 001; actualizado en feature 002)

Documenta cómo se publica el **MCP de Cuentas** en el MCP Gateway y qué queda fuera.

En la feature **002-gateway-agentgateway** el Gateway del Principio IV se materializa con
**agentgateway**; su configuración declarativa vive en
[`agentgateway/config.yaml`](./agentgateway/config.yaml).

## Qué se publica

- **MCP de Cuentas** (`src/mcp_cuentas/server.py`), operación `consultar_cuentas`, como el
  **único** `target` del gateway (`mcp-cuentas` → `http://mcp-cuentas:8000/mcp`).
- El agente (LangChain + Claude) solo accede a este MCP **a través del gateway**
  (Principio IV: el gateway es la frontera de confianza). Su único destino MCP es
  `http://agentgateway:3000/mcp`.

## Qué NO se publica

- El **servicio de tokenización** NO se registra en el gateway. (En esta iteración, además,
  no se usa — ver brecha **SEC-001** en [`../WARNING.MD`](../docs/WARNING.MD)).
- El **core bancario** NO se expone al agente; solo el MCP de Cuentas lo consulta, por red
  privada, usando el JWT del usuario.
- Ni el core ni la tokenización son `target` del gateway ni comparten su red de borde
  (`manubank-borde`): 0 servicios internos accesibles por el gateway (FR-005 / INV-G4).

## Autenticación en la frontera

- **Borde (agente→gateway)**: política `apiKey` con `mode: strict` — el agente presenta una
  **credencial de aplicación** (`MANUBANK_GATEWAY_APP_TOKEN`); el gateway la exige
  (`$MANUBANK_GATEWAY_API_KEY`). Sin credencial válida ⇒ rechazo (FR-011 / SC-007).
- **JWT de usuario**: con claims `sub`, `azp`, `conversacionId`, viaja como argumento de la
  tool y el gateway lo reenvía **sin alterar** (INV-G3). El contexto de seguridad viaja en
  tokens firmados, **nunca en el body**.
- **Interior (gateway→MCP)**: ⚠️ **SEC-002** — no lleva token de aplicación; se apoya en el
  aislamiento de red (MCP en `manubank-interna`, sin puerto de host). Aceptada (temporal);
  remediación: autenticación mutua gateway→MCP en un módulo posterior.

## Aislamiento de red (docker-compose.yml)

- `manubank-borde`: `agent` + `agentgateway`.
- `manubank-interna`: `agentgateway` + `mcp-cuentas` (el agente **no** está aquí).
- `mcp-cuentas` no publica puerto de host; depuración vía `docker exec` (FR-006).

> ⚠️ **SEC-001 vigente**: mientras no se integre la tokenización, el MCP devuelve datos en
> claro. Usar solo en entorno de prueba.
