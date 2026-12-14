# Research: Integración vía MCP Gateway (agentgateway)

**Feature**: 002-gateway-agentgateway | **Date**: 2026-11-29

Fase 0. Resuelve las decisiones técnicas y documenta el análisis de amenazas que exige el
Principio I. Los detalles de configuración de agentgateway se verificaron contra su documentación
oficial (ver §Fuentes), no de memoria. No quedan marcadores NEEDS CLARIFICATION.

## Decisiones

### D1 — Implementación del gateway: agentgateway

- **Decision**: Usar **agentgateway** (imagen `cr.agentgateway.dev/agentgateway:latest`) como la
  pieza que materializa el MCP Gateway del Principio IV. Se configura por `config.yaml` montado en
  el contenedor (`-f /config.yaml`); no se escribe código de gateway.
- **Rationale**: Indicado explícitamente por el usuario. Es un proxy construido para tráfico
  agéntico que entiende MCP de forma nativa: recibe MCP del agente y lo reenvía a MCP servers
  aguas abajo, con políticas (CORS, apiKey, jwtAuth, authorization) adjuntables por ruta.
- **Alternatives considered**: un proxy HTTP genérico (nginx/Envoy) — rechazado: no entiende la
  semántica MCP (sesión, multiplexado de targets) y obligaría a reimplementarla; un gateway
  propio — rechazado por costo/alcance frente a una pieza existente.

### D2 — Modo de proxy MCP: streamable-http extremo a extremo

- **Decision**: El agente se conecta al **puerto MCP** del gateway (`mcp.port: 3000`) por
  streamable-http; el gateway define un `target` MCP cuyo `host` apunta al MCP de Cuentas por
  streamable-http en la red interna (`http://mcp-cuentas:8000/mcp`).
- **Rationale**: El MCP de Cuentas ya corre como servicio streamable-http (`server.py`,
  `MANUBANK_MCP_TRANSPORT=streamable-http`). Mantener el mismo transporte a ambos lados minimiza
  cambios y conserva la sesión MCP (`Mcp-Session-Id`).
- **⚠️ Hallazgo verificado en ejecución (agentgateway v1.7.0)**: el `host` del target va **sin
  barra final** (`/mcp`, no `/mcp/`). Este MCP server (`MCPServer`) sirve en `/mcp` y responde
  **307** a `/mcp/`; con barra final el gateway propaga ese 307 como `upstream error` y la
  consulta falla. Con `/mcp` el proxy funciona de extremo a extremo.
- **Config (verificada)**:
  ```yaml
  # gateway/agentgateway/config.yaml
  # yaml-language-server: $schema=https://agentgateway.dev/schema/config
  mcp:
    port: 3000
    policies:
      cors:
        allowOrigins: ["*"]
        allowHeaders: ["*"]
        exposeHeaders: ["Mcp-Session-Id"]
      apiKey:                    # ver D3
        mode: strict
        keys:
          - key: "$MANUBANK_GATEWAY_API_KEY"   # inyectada por entorno, no inline real
    targets:
      - name: mcp-cuentas
        mcp:
          host: http://mcp-cuentas:8000/mcp
  ```
- **Alternatives considered**: lanzar el MCP como subproceso stdio desde el gateway — rechazado:
  rompe la separación en contenedores y el aislamiento de red que buscamos.

### D3 — Autenticación de borde: política `apiKey` (`mode: strict`)

- **Decision**: El gateway exige una **credencial de aplicación** del agente mediante la política
  `apiKey` con `mode: strict` (una clave válida DEBE estar presente; si falta, se rechaza). El
  agente la envía en cada conexión MCP. agentgateway **elimina** la credencial validada antes de
  reenviar al MCP, por lo que no se filtra aguas abajo.
- **Rationale**: Honra el Principio IV ("token de aplicación + JWT de usuario") en el borde
  expuesto, que es donde más importa, sin introducir políticas pesadas. Cumple FR-011 y SC-007.
- **Tramo interior (gateway→MCP)**: NO lleva token de aplicación; se apoya en aislamiento de red
  (D4). Esto es una desviación parcial del Principio IV, registrada como **SEC-002** y aceptada de
  forma temporal (ver `WARNING.MD`).
- **Cabecera**: la credencial viaja como cabecera de autorización en la conexión streamable-http
  del cliente MCP del agente. El nombre/formato exacto de la cabecera se fija al implementar
  contra la versión de agentgateway en uso (`Authorization: Bearer <clave>` por defecto); el
  contrato (`contracts/agent-gateway-conexion.md`) fija el comportamiento observable, no el
  detalle de cabecera.
- **Alternatives considered**: `jwtAuth`/`oidc` en el gateway — más robusto pero requiere emisor y
  más configuración; se difiere. `apiKey mode: optional` — rechazado: no garantiza el rechazo que
  exige SC-007.

### D4 — Aislamiento de red: dos redes Docker; MCP sin puerto de host

- **Decision**: Definir dos redes en `docker-compose.yml`:
  - `manubank-borde`: `agent` + `agentgateway`.
  - `manubank-interna`: `agentgateway` + `mcp-cuentas`.
  El `agent` **no** está en `manubank-interna`; `mcp-cuentas` **no** está en `manubank-borde` y
  **no** publica puerto de host. Solo el gateway pertenece a ambas.
- **Rationale**: Hace real y verificable FR-006/SC-002: el contenedor del agente no tiene ninguna
  ruta de red hacia `mcp-cuentas` que no pase por el gateway. Depuración local del MCP vía
  `docker exec`, no por puerto publicado (decisión de `/speckit-clarify`, opción A).
- **Alternatives considered**: una sola red confiando solo en la configuración del agente —
  rechazado: el agente podría alcanzar `mcp-cuentas:8000` por nombre y saltarse el gateway;
  SC-002 sería inverificable. Mantener el puerto de host del MCP "solo para pruebas" — rechazado
  por la misma razón (abre una ruta directa).

### D5 — Reconfiguración del agente: apuntar al gateway + enviar credencial

- **Decision**: `MANUBANK_MCP_GATEWAY_URL` del agente pasa a `http://agentgateway:3000/mcp`
  (antes `http://mcp-cuentas:8000`). Se añade `MANUBANK_GATEWAY_APP_TOKEN` (credencial de
  aplicación) en `config.py`; el cliente `McpCuentasHttp` la envía como cabecera al abrir la
  sesión streamable-http.
- **Rationale**: Reutiliza el punto de configuración existente (FR-002: el agente solo conoce la
  URL del gateway). El cambio en el cliente es aditivo (una cabecera); no toca la lógica de la tool
  ni el reenvío del `jwt_usuario` (que sigue como argumento propagado, intacto — FR-004).
- **Alternatives considered**: hardcodear la URL/credencial — rechazado (constitución: secretos
  fuera del repo; configurable por entorno).

### D6 — Secretos fuera del repo

- **Decision**: La credencial de aplicación se inyecta por entorno/secreto: el agente la lee de
  `MANUBANK_GATEWAY_APP_TOKEN` (de `.env`, ya en `.gitignore`) y el gateway espera
  `$MANUBANK_GATEWAY_API_KEY`. En el `config.yaml` committeado solo hay la **referencia**, nunca
  una clave real; en entorno de prueba se usa un valor ficticio documentado en `.env.example`.
- **Rationale**: Constitución §Manejo de secretos. Evita credenciales en el repositorio.
- **✅ Verificado en ejecución (agentgateway v1.7.0)**: la sustitución de `$MANUBANK_GATEWAY_API_KEY`
  en la clave de `apiKey` **funciona**: con la cabecera `Authorization: Bearer <valor>` correcta el
  gateway autentica y proxya (HTTP 200); sin cabecera o con valor incorrecto responde **401** y la
  petición no alcanza el MCP. No fue necesario generar el `config.yaml` en arranque.

## Threat Model (Principio I)

Alcance: la frontera agente ⇄ agentgateway ⇄ MCP de Cuentas y su orquestación en Docker Compose.
Hereda el contexto de 001; aquí se analiza **lo que cambia** al introducir el gateway.

| ID | Amenaza | Vector | Control en este diseño | Estado |
|----|---------|--------|------------------------|--------|
| TG1 | El agente (o quien controle su red) alcanza el MCP **saltándose** el gateway | Llamada directa a `mcp-cuentas:8000` | Aislamiento de red (D4): el MCP no está en la red del agente ni publica puerto de host | Mitigada |
| TG2 | Un cliente no autorizado usa el gateway como MCP abierto | Conexión al puerto MCP del gateway sin credencial | Política `apiKey mode: strict` (D3): rechazo si falta credencial válida (SC-007) | Mitigada |
| TG3 | El gateway expone servicios internos (core, tokenización) | Target mal configurado / ruta de más | Solo se declara el `target` de cuentas (D2, FR-005); core y tokenización no son targets ni están en la red del gateway hacia el exterior | Mitigada |
| TG4 | El gateway altera/descarta el contexto de seguridad | Reescritura de cabeceras/argumentos | El `jwt_usuario` viaja como argumento de la tool, que el gateway reenvía sin tocar; la terna llega intacta al MCP (FR-004, INV-G3) | Mitigada |
| TG5 | Fuga de la credencial de aplicación hacia el MCP/core | Reenvío de la cabecera de auth aguas abajo | agentgateway **elimina** la credencial validada antes de reenviar (D3, INV-G5) | Mitigada |
| TG6 | Credencial de aplicación committeada en el repo | Clave inline en `config.yaml` | Secretos por entorno/secreto; solo referencia `$VAR` en el YAML (D6) | Mitigada |
| TG7 | Movimiento lateral dentro de la red interna invoca el MCP sin token de aplicación | Carga de trabajo comprometida en `manubank-interna` | Parcial: mitigado por aislamiento de red + JWT de usuario obligatorio aguas arriba; el tramo interior no exige token de aplicación | **Aceptada — SEC-002** |
| TG8 | PII en claro hacia el LLM (heredada) | El MCP devuelve datos en claro | Sin cambio en esta feature | **Aceptada — SEC-001** |
| TG9 | Caída/indisponibilidad del gateway tomada como "sin cuentas" | El agente interpreta mal un fallo de transporte | El cliente trata el fallo de transporte como `error_origen`; el agente informa sin inventar (FR-008, edge cases) | Mitigada |

**Brechas abiertas/aceptadas**: TG7 → **SEC-002** (nueva, Media); TG8 → **SEC-001** (heredada,
Alta). Ambas en [`WARNING.MD`](../../docs/WARNING.MD). El resto queda mitigado por el diseño.

## Fuentes (agentgateway)

Configuración verificada contra la documentación oficial (noviembre 2026):

- Proxy MCP streamable-http y estructura `mcp.port` / `targets[].mcp.host`:
  <https://agentgateway.dev/docs/standalone/latest/integrations/mcp/servers/http/>
- Estructura de `config.yaml`, gateways, rutas y políticas adjuntables (jwtAuth, apiKey, cors,
  authorization, …): <https://agentgateway.dev/docs/standalone/latest/configuration/gateways/>
- Política `apiKey` (`mode: strict`, definición de claves, eliminación de la clave validada antes
  del reenvío):
  <https://agentgateway.dev/docs/standalone/latest/documentation/configuration/security/apikey-authn/>
- Imagen Docker `cr.agentgateway.dev/agentgateway:latest` y uso con `-f /config.yaml` montado:
  <https://agentgateway.dev/docs/standalone/latest/documentation/quickstart/mcp/>
