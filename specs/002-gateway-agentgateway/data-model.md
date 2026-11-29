# Data Model: Integración vía MCP Gateway (agentgateway)

**Feature**: 002-gateway-agentgateway | **Date**: 2026-11-29

Esta feature es de **infraestructura de frontera**: no introduce entidades de dominio nuevas
(las cuentas siguen modeladas en 001). El "modelo" aquí describe los artefactos de configuración,
las credenciales y la topología de red, con sus restricciones. Es la fuente canónica de esos
campos para `contracts/` y `tasks.md`.

## Entidades de configuración

### Gateway (agentgateway)

| Campo | Valor / Restricción |
|-------|---------------------|
| Imagen | `cr.agentgateway.dev/agentgateway:latest` |
| Config | `gateway/agentgateway/config.yaml`, montada en `/config.yaml` (arranque con `-f /config.yaml`) |
| Puerto MCP | `mcp.port: 3000` (escucha MCP streamable-http del agente) |
| Redes | pertenece a `manubank-borde` **y** `manubank-interna` (única pieza en ambas) |
| Políticas | `cors` (expone `Mcp-Session-Id`), `apiKey` (`mode: strict`) |
| Targets | exactamente **uno**: `mcp-cuentas` → `http://mcp-cuentas:8000/mcp` |

**Reglas**:
- MUST declarar **solo** el target de cuentas; cualquier otro target (core, tokenización) está
  prohibido (FR-005).
- La clave de `apiKey` MUST provenir de entorno/secreto (`$MANUBANK_GATEWAY_API_KEY`), nunca una
  clave real inline committeada (Const. §Secretos / FR-011).

### Credencial de aplicación

| Atributo | Descripción / Restricción |
|----------|---------------------------|
| Propósito | Autenticar el tramo **agente→gateway** (distinta e independiente del JWT de usuario) |
| Lado agente | `MANUBANK_GATEWAY_APP_TOKEN` (leída por `config.py`, enviada por `McpCuentasHttp` como cabecera) |
| Lado gateway | clave esperada en `apiKey.keys` vía `$MANUBANK_GATEWAY_API_KEY` |
| Ciclo de vida | secreto de despliegue; fuera del repo (`.env`/secreto). Valor ficticio en `.env.example` para pruebas |
| Invariante | MUST NOT sustituir ni transportar el contexto de seguridad; el gateway la **elimina** antes de reenviar (no llega al MCP) |

### Contexto de seguridad (sin cambios respecto a 001)

| Atributo | Restricción |
|----------|-------------|
| Portador | JWT de usuario con la terna `sub` / `azp` / `conversacionId` |
| Transporte | argumento `jwt_usuario` de la tool, propagado por el gateway **sin alterar** (FR-004) |
| Validación | ocurre en el MCP de Cuentas aguas arriba (pertenencia, Principio III) |

## Topología de red (Docker Compose)

| Red | Miembros | Propósito |
|-----|----------|-----------|
| `manubank-borde` | `agent`, `agentgateway` | El agente solo alcanza el gateway |
| `manubank-interna` | `agentgateway`, `mcp-cuentas` | El gateway alcanza el MCP; el agente **no** está aquí |

**Reglas de red**:
- `agent` MUST NOT pertenecer a `manubank-interna` (no hay ruta directa agente→MCP) — FR-006.
- `mcp-cuentas` MUST NOT publicar puerto de host (`ports:`), MUST NOT pertenecer a
  `manubank-borde`. Depuración vía `docker exec` — FR-006, decisión D4.
- `agentgateway` MUST publicar su puerto MCP (`3000`) de forma alcanzable por el agente; puede
  exponerse al host solo para pruebas locales.

## Puntos de configuración (resumen de cambios)

| Clave | Antes (001) | Ahora (002) |
|-------|-------------|-------------|
| `MANUBANK_MCP_GATEWAY_URL` (agente) | `http://mcp-cuentas:8000` | `http://agentgateway:3000/mcp` |
| `MANUBANK_GATEWAY_APP_TOKEN` (agente) | — (no existía) | credencial de aplicación enviada al gateway |
| `MANUBANK_GATEWAY_API_KEY` (gateway) | — | clave esperada por la política `apiKey` |
| Puerto de host de `mcp-cuentas` | `8000:8000` | **eliminado** |

## Máquina de estados: resultado de una consulta a través del gateway

Reutiliza los estados de la respuesta del MCP de 001 (`ok` | `sin_cuentas` | `no_autenticado` |
`error_origen`) y añade el comportamiento de borde del gateway:

- **credencial de aplicación ausente/ inválida** → el gateway rechaza antes de enrutar; el cliente
  del agente lo observa como fallo de transporte → se mapea a `error_origen` → el agente informa
  indisponibilidad con cortesía (FR-008). No es `no_autenticado` (ese estado es del JWT de usuario,
  que el gateway no evalúa).
- **gateway caído / no listo** → fallo de transporte → `error_origen` (mismo tratamiento).
- **credencial válida + JWT válido** → el gateway proxya al MCP; el estado final lo determina el
  MCP igual que en 001.
