# Specs de ManuBank

Índice de features (Spec Kit). El desarrollo es módulo a módulo; cada feature vive en
`specs/<NNN-nombre>/` con sus artefactos (`spec.md`, `plan.md`, `research.md`,
`data-model.md`, `contracts/`, `quickstart.md`, `tasks.md`).

Objetivo rector del proyecto: **identificar brechas de seguridad**. Las brechas aceptadas
se registran en [`../WARNING.MD`](../WARNING.MD) con IDs `SEC-NNN`.

| Nº | Nombre | Qué aporta | Estado | Rama |
|----|--------|------------|--------|------|
| 001 | consulta-cuentas | Primer módulo (MVP): el cliente consulta sus cuentas vía una única tool del agente (LangChain + Claude) → MCP Gateway → MCP de Cuentas → core, con pertenencia por JWT y auditoría sin PII. Introduce y registra **SEC-001** (datos en claro hacia el LLM, sin tokenización — solo entorno de prueba). | Publicado (su MCP Gateway era un marcador; hecho efectivo por 002; su auditoría la generalizó 003) | `001-consulta-cuentas` |
| 002 | gateway-agentgateway | Hace **efectivo** el MCP Gateway (Principio IV) con **agentgateway** en Docker Compose: todo el tráfico agente→MCP pasa por el gateway, que exige credencial de aplicación (apiKey strict); el MCP queda aislado en red interna sin puerto de host. Sustituye la conexión directa agente→MCP de 001. Registra **SEC-002** (tramo gateway→MCP sin token de aplicación, por aislamiento de red). | Publicado (003 lo vuelve **multi-target**: valida su FR-010 añadiendo una 2.ª capacidad) | `002-gateway-agentgateway` |
| 003 | mcp-tarjetas | Segundo producto: consulta de tarjetas vía una 2.ª tool del agente (`consultar_tarjetas`) → MCP Gateway → **MCP de Tarjetas** (segundo target) → core, con pertenencia por JWT y auditoría sin PII. Reporta por tarjeta si las **compras por internet** y las **compras en el extranjero** están habilitadas/deshabilitadas (tri-estado). Generaliza la auditoría de 001 a neutra de capacidad (`num_items`) y extiende el gateway de 002 a multi-target. Registra **SEC-003** (número de tarjeta en claro hacia el LLM, sin tokenización — solo entorno de prueba). | Publicado | `003-mcp-tarjetas` |

## Estados

- **Draft** — en especificación/implementación.
- **Publicado** — feature cerrada y mergeada a `main`.
