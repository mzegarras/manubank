# Specs de ManuBank

Índice de features (Spec Kit). El desarrollo es módulo a módulo; cada feature vive en
`specs/<NNN-nombre>/` con sus artefactos (`spec.md`, `plan.md`, `research.md`,
`data-model.md`, `contracts/`, `quickstart.md`, `tasks.md`).

Objetivo rector del proyecto: **identificar brechas de seguridad**. Las brechas aceptadas
se registran en [`../WARNING.MD`](../WARNING.MD) con IDs `SEC-NNN`.

| Nº | Nombre | Qué aporta | Estado | Rama |
|----|--------|------------|--------|------|
| 001 | consulta-cuentas | Primer módulo (MVP): el cliente consulta sus cuentas vía una única tool del agente (LangChain + Claude) → MCP Gateway → MCP de Cuentas → core, con pertenencia por JWT y auditoría sin PII. Introduce y registra **SEC-001** (datos en claro hacia el LLM, sin tokenización — solo entorno de prueba). | Publicado (su MCP Gateway era un marcador; hecho efectivo por 002) | `001-consulta-cuentas` |
| 002 | gateway-agentgateway | Hace **efectivo** el MCP Gateway (Principio IV) con **agentgateway** en Docker Compose: todo el tráfico agente→MCP pasa por el gateway, que exige credencial de aplicación (apiKey strict); el MCP queda aislado en red interna sin puerto de host. Sustituye la conexión directa agente→MCP de 001. Registra **SEC-002** (tramo gateway→MCP sin token de aplicación, por aislamiento de red). | Publicado | `002-gateway-agentgateway` |

## Estados

- **Draft** — en especificación/implementación.
- **Publicado** — feature cerrada y mergeada a `main`.
