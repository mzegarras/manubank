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
| 003 | mcp-tarjetas | Segundo producto: consulta de tarjetas vía una 2.ª tool del agente (`consultar_tarjetas`) → MCP Gateway → **MCP de Tarjetas** (segundo target) → core, con pertenencia por JWT y auditoría sin PII. Reporta por tarjeta si las **compras por internet** y las **compras en el extranjero** están habilitadas/deshabilitadas (tri-estado). Generaliza la auditoría de 001 a neutra de capacidad (`num_items`) y extiende el gateway de 002 a multi-target. Registra **SEC-003** (número de tarjeta en claro hacia el LLM, sin tokenización — solo entorno de prueba). | Publicado (004 amplía su auditoría de forma aditiva —`sin_movimientos`/`periodo_invalido`/`periodo`— y refina su convención: el cliente MCP es por-target, no por capacidad) | `003-mcp-tarjetas` |
| 004 | consulta-movimientos | Consulta de **movimientos** de cuenta y de tarjeta vía dos tools nuevas (`consultar_movimientos_cuenta`, `consultar_movimientos_tarjeta`) → MCP Gateway → MCP de Cuentas/Tarjetas → core. Por movimiento: fecha, hora, glosa, moneda, **importe** (cargo/abono con signo) y **saldo** resultante; por defecto el **mes actual**, con meses previos (reloj inyectado). Establece el patrón complementario a 003: una capacidad nueva puede ser **una operación dentro de un MCP existente** (sin nuevos targets ni cambios en gateway/compose). Añade un **chat interactivo** (`python -m src.agent.main -i`). Registra **SEC-004** (referencia de producto y **glosa** en claro hacia el LLM; la glosa es, además, vector de prompt injection almacenado — solo entorno de prueba). | Publicado (005 **supersede** su invariante INV-AMV5 "la tool no recibe número": ahora las tools de movimientos aceptan un `numero` de producto con validación de pertenencia) | `004-consulta-movimientos` |
| 005 | movimientos-pertenencia | Las tools de movimientos de cuenta y tarjeta aceptan un **número de producto** opcional como **selector** y validan **pertenencia** aguas arriba con el JWT (Principio III): un número ajeno o inexistente ⇒ `no_pertenece`, respuesta **indistinguible** entre ambos (anti-enumeración) y distinta de `sin_movimientos`; el intento se audita sin el número. Cambio aditivo sobre `004` (sin nuevos targets ni cambios en gateway/compose). Añade el helper transversal `shared/identificadores.py` (`normalizar_numero`). **Supersede** INV-AMV5 de `004`. Añade la **nota aditiva** a SEC-004 (el número entra ahora como entrada del LLM; no abre brecha nueva). | Publicado | `005-movimientos-pertenencia` |

## Estados

- **Draft** — en especificación/implementación.
- **Publicado** — feature cerrada y mergeada a `main`.
