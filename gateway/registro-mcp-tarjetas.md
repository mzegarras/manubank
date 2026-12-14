# Registro del MCP de Tarjetas en el MCP Gateway (T020 de 003)

Documenta cómo se publica el **MCP de Tarjetas** en el MCP Gateway (agentgateway) como
**segundo target**, junto al MCP de Cuentas. Su configuración declarativa vive en
[`agentgateway/config.yaml`](./agentgateway/config.yaml).

Esta feature **valida en la práctica** la invariante de extensibilidad de la feature 002
(FR-010): añadir una capacidad = añadir un `target` al gateway, sin que el agente conozca la
dirección interna del nuevo MCP.

## Qué se publica

- **MCP de Tarjetas** (`src/mcp_tarjetas/server.py`), operación `consultar_tarjetas`, como
  **segundo** `target` del gateway (`mcp-tarjetas` → `http://mcp-tarjetas:8000/mcp`).
- Devuelve, por tarjeta, su resumen (tipo, marca, moneda, estado, número) y el estado de dos
  flags de control de uso: **compras por internet** y **compras en el extranjero** (tri-estado
  `true`/`false`/`null`).
- El agente solo accede a este MCP **a través del gateway** (Principio IV). Su único destino MCP
  sigue siendo `http://agentgateway:3000/mcp`; no conoce la dirección interna del MCP.

## Qué NO se publica

- El **servicio de tokenización** NO se registra en el gateway. (En esta iteración, además, no
  se usa — ver brecha **SEC-003** en [`../WARNING.MD`](../docs/WARNING.MD)).
- El **core bancario** NO se expone al agente; solo el MCP de Tarjetas lo consulta, por red
  privada, usando el JWT del usuario.
- Ni el core ni la tokenización son `target` del gateway ni comparten su red de borde
  (`manubank-borde`) — FR-014 / INV-G4.

## Autenticación en la frontera

- **Borde (agente→gateway)**: política `apiKey` con `mode: strict` — el agente presenta una
  **credencial de aplicación** (`MANUBANK_GATEWAY_APP_TOKEN`); el gateway la exige. La misma
  credencial sirve para ambos targets (cuentas y tarjetas).
- **JWT de usuario**: con claims `sub`, `azp`, `conversacionId`, viaja como argumento de la tool
  y el gateway lo reenvía **sin alterar**. El contexto de seguridad viaja en tokens firmados,
  **nunca en el body**.
- **Interior (gateway→MCP)**: ⚠️ **SEC-002** (heredada) — no lleva token de aplicación; se apoya
  en el aislamiento de red (MCP en `manubank-interna`, sin puerto de host).

## Aislamiento de red (docker-compose.yml)

- `manubank-borde`: `agent` + `agentgateway`.
- `manubank-interna`: `agentgateway` + `mcp-cuentas` + `mcp-tarjetas` (el agente **no** está aquí).
- `mcp-tarjetas` no publica puerto de host; depuración vía `docker exec` (FR-006).

> ⚠️ **SEC-003 vigente**: mientras no se integre la tokenización, el MCP de Tarjetas devuelve el
> número de tarjeta (PAN) en claro. Usar solo en entorno de prueba (`MANUBANK_CORE_FAKE=true`).
