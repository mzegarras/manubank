# Specs de ManuBank

Índice de features (Spec Kit). El desarrollo es módulo a módulo; cada feature vive en
`specs/<NNN-nombre>/` con sus artefactos (`spec.md`, `plan.md`, `research.md`,
`data-model.md`, `contracts/`, `quickstart.md`, `tasks.md`).

Objetivo rector del proyecto: **identificar brechas de seguridad**. Las brechas aceptadas
se registran en [`../WARNING.MD`](../WARNING.MD) con IDs `SEC-NNN`.

| Nº | Nombre | Qué aporta | Estado | Rama |
|----|--------|------------|--------|------|
| 001 | consulta-cuentas | Primer módulo (MVP): el cliente consulta sus cuentas vía una única tool del agente (LangChain + Claude) → MCP Gateway → MCP de Cuentas → core, con pertenencia por JWT y auditoría sin PII. Introduce y registra **SEC-001** (datos en claro hacia el LLM, sin tokenización — solo entorno de prueba). | Publicado | `001-consulta-cuentas` |

## Estados

- **Draft** — en especificación/implementación.
- **Publicado** — feature cerrada y mergeada a `main`.
