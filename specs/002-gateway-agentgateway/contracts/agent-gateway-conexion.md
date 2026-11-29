# Contrato — Conexión del agente al gateway

**Feature**: 002-gateway-agentgateway | **Componente**: `src/agent/clients/mcp_cuentas_http.py`,
`src/shared/config.py`

Describe cómo el agente se conecta a su **único** destino MCP (el gateway) y qué credenciales
presenta. No cambia la interfaz de la tool `consultar_cuentas` (sigue según el contrato de 001).

## Configuración del agente

| Clave | Valor | Regla |
|-------|-------|-------|
| `MANUBANK_MCP_GATEWAY_URL` | `http://agentgateway:3000/mcp` | El agente MUST apuntar al gateway, no al MCP (FR-002) |
| `MANUBANK_GATEWAY_APP_TOKEN` | (secreto) | Credencial de aplicación; de `.env`/secreto, no del repo |

## Conexión

1. El cliente `McpCuentasHttp` abre una sesión MCP streamable-http contra `MANUBANK_MCP_GATEWAY_URL`.
2. Envía la **credencial de aplicación** (`MANUBANK_GATEWAY_APP_TOKEN`) como cabecera de
   autorización en la conexión (p. ej. `Authorization: Bearer <token>`).
3. Invoca `consultar_cuentas_tool` con `jwt_usuario` (y `tipo` opcional), igual que en 001.
4. El `jwt_usuario` es el único portador del contexto de seguridad; la credencial de aplicación
   es independiente y MUST NOT reemplazarlo.

## Comportamiento observable (estados)

| Situación | Observado por el agente | Mensaje al cliente |
|-----------|-------------------------|--------------------|
| Credencial válida + JWT válido + cuentas | `ok` (del MCP) | Resumen de cuentas (tono amable) |
| Credencial válida + JWT válido + sin cuentas | `sin_cuentas` (del MCP) | Aviso cortés de que no hay cuentas |
| Credencial válida + JWT inválido | error de auth del MCP ⇒ `no_autenticado` | Pedir autenticación con cortesía |
| **Credencial ausente/inválida** | rechazo del gateway ⇒ fallo de transporte ⇒ `error_origen` | Indisponibilidad, invitar a reintentar (FR-008) |
| Gateway caído / no listo | fallo de transporte ⇒ `error_origen` | Indisponibilidad, invitar a reintentar (FR-008) |

## Invariantes (verificables)

- **INV-A1**: El agente NO referencia ni usa la dirección interna del MCP de Cuentas; su único
  destino MCP es `MANUBANK_MCP_GATEWAY_URL` (FR-002). *Verif.*: `grep` del código/compose no
  muestra `mcp-cuentas:8000` como destino del agente.
- **INV-A2**: El agente envía la credencial de aplicación en cada invocación; sin ella la consulta
  no tiene éxito (SC-007). *Verif.*: test de contrato con credencial ausente ⇒ `error_origen`.
- **INV-A3**: La credencial de aplicación nunca aparece en respuestas al cliente ni en logs de
  auditoría (sin regresión de la auditoría sin PII de 001).
