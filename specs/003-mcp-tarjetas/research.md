# Research: Consulta de Tarjetas (MCP de Tarjetas)

**Feature**: 003-mcp-tarjetas | **Date**: 2026-11-29

Fase 0. Resuelve las decisiones técnicas y documenta el análisis de amenazas que exige el
Principio I. No quedan marcadores NEEDS CLARIFICATION.

## Decisiones

### D1 — Nuevo MCP de Tarjetas, segundo target del mismo gateway

- **Decision**: Crear `src/mcp_tarjetas/` como módulo independiente (una carpeta = un módulo) y
  publicarlo como **segundo target** del agentgateway existente (`mcp-tarjetas` →
  `http://mcp-tarjetas:8000/mcp`), junto al de cuentas.
- **Rationale**: Principio IV y FR-014; además **valida en la práctica** la invariante de
  extensibilidad de la feature 002 (FR-010: añadir capacidades tras el gateway sin que el agente
  conozca la dirección interna del MCP). Mantiene el aislamiento de red (MCP en
  `manubank-interna`, sin puerto de host).
- **Alternatives considered**: (a) Añadir la operación de tarjetas dentro del MCP de Cuentas —
  rechazado: mezcla dominios y rompe "un módulo = una carpeta / un MCP". (b) Un segundo gateway —
  innecesario: el gateway de 002 es multi-target por diseño.

### D2 — Segunda tool del agente: `consultar_tarjetas`

- **Decision**: Añadir una tool `consultar_tarjetas` en `src/agent/tools/`, cliente del MCP de
  Tarjetas vía gateway, con su propio cliente `src/agent/clients/mcp_tarjetas_http.py` (en
  paralelo al de cuentas). `construir_agente` registra ahora **ambas** tools.
- **Rationale**: Patrón del proyecto "una tool por capacidad"; el LLM elige la tool según la
  intención. La identidad (JWT) se liga a la tool desde el contexto de la conversación, nunca
  como argumento del LLM (evita suplantación, T2).
- **Alternatives considered**: Un cliente MCP genérico `call_tool(nombre, args)` compartido —
  más DRY pero se aparta del patrón existente (cuentas tiene su cliente dedicado); se deja como
  posible refactor futuro. Por ahora prima la consistencia y el bajo riesgo.

### D3 — Auditoría neutra de capacidad (refactor transversal de `src/shared/auditoria.py`)

- **Decision**: Generalizar `auditoria` para que sea **agnóstica de la capacidad**: el campo
  `num_cuentas` pasa a `num_items` y el `Literal Resultado` se amplía con `sin_tarjetas`
  (quedando `ok | sin_cuentas | sin_tarjetas | no_autenticado | error_origen`). Se actualiza el
  sitio de llamada del MCP de Cuentas y sus pruebas.
- **Rationale**: `src/shared` es transversal y reutilizado por futuros módulos (Principio V, FR-013).
  Tarjetas, y más adelante préstamos/movimientos, auditan con la misma función sin duplicarla ni
  forzar un nombre de campo de otro dominio.
- **Alternatives considered**: Duplicar un `auditoria_tarjetas.py` — rechazado: divergencia y
  riesgo de que un módulo registre PII por su cuenta. Reutilizar `num_cuentas` con semántica de
  "ítems" — rechazado: nombre engañoso en el log de auditoría.

### D4 — Datos en claro en esta iteración (gap SEC-003 aceptado) ⚠️

- **Decision**: Por indicación explícita del usuario, **esta iteración NO integra el servicio de
  tokenización**. El MCP de Tarjetas devuelve los datos **en claro**, incluido el número de
  tarjeta (PAN) completo, que por tanto llega al contexto de Claude.
- **Rationale**: Avanzar "de a pocos": validar primero el flujo agente → Gateway → MCP de
  Tarjetas → core y el reporte de flags, antes de montar la tokenización. Alineado con el
  objetivo del proyecto: construir el flujo y luego **identificar/cerrar la brecha**.
- **Impacto en seguridad**: Incumple el **Principio II** y el **FR-007**. Registrado como brecha
  **SEC-003** (severidad Alta: el PAN es dato sensible, categoría PCI). Uso restringido a
  datos/entorno de prueba hasta remediar. Los dos flags **no** son sensibles.
- **Remediación (diferida)**: reintroducir el servicio de tokenización conforme a
  `tokenizacion.yaml` — referencias opacas acotadas a la terna (sub, azp, conversacionId) que
  expiran con la conversación — más enmascaramiento del PAN (`****1234`), en un módulo posterior
  (misma remediación que SEC-001).
- **Alternatives considered**: Tokenizar/enmascarar ya (la opción segura y la remediación
  planificada) — pospuesta por decisión de alcance del usuario.

### D5 — Pertenencia: JWT del usuario aguas arriba (reutiliza `shared/seguridad`)

- **Decision**: El MCP de Tarjetas obtiene las tarjetas llamando al core con el JWT del usuario;
  devuelve solo lo que el core atribuye a ese `sub`. La identidad nunca se toma del texto del
  mensaje. Reutiliza `validar_jwt` y `ContextoDeSeguridad` de `src/shared/seguridad/contexto.py`.
- **Rationale**: Principio III, FR-005. Evita "token válido ≠ dueño del recurso".
- **Alternatives considered**: Filtrar por un id de tarjeta/cliente recibido en el mensaje —
  rechazado: permite enumerar/suplantar tarjetas de terceros.

### D6 — Flags de control de uso con tri-estado; alcance solo lectura

- **Decision**: Modelar **compras por internet** y **compras en el extranjero** como
  `bool | None` por tarjeta: `True` = habilitado, `False` = deshabilitado, `None` = no informado
  por el origen → el agente lo comunica como "no disponible". La feature es **solo lectura**: no
  hay operación para activar/desactivar (FR-010).
- **Rationale**: FR-003, FR-004 y el edge case de "flag con valor desconocido". Evita que el
  agente asuma un valor cuando el core no lo informa. El tri-estado deja la puerta abierta a una
  futura feature de activación/desactivación sin reinterpretar el dato.
- **Alternatives considered**: Modelar como `bool` estricto con default `False` — rechazado:
  confunde "deshabilitado" con "no informado"; peligroso para una capacidad de control de uso.
- **Nota de redacción**: la traducción a lenguaje natural ("compras por internet: habilitadas")
  es responsabilidad del system prompt / LLM (FR-008), no de la tool, que devuelve datos
  estructurados.

## Threat Model (Principio I)

Alcance: flujo cliente → agente (LangChain+Claude) → MCP Gateway → MCP de Tarjetas → core, con
el servicio de tokenización en red privada (no usado en esta iteración).

| ID | Amenaza | Vector | Estado en este módulo | Principio |
|----|---------|--------|-----------------------|-----------|
| TT1 | Fuga de PII al contexto/registros del LLM | La tool devuelve el número de tarjeta (PAN) en claro | **NO MITIGADA — gap SEC-003.** Datos en claro por decisión del usuario; remediación con tokenización/enmascarado diferida | II |
| TT2 | Acceso a tarjetas de terceros | El cliente indica otro número/nombre/id en el mensaje | Mitigada: pertenencia por JWT aguas arriba; identidad no se lee del texto (D5, FR-005) | III |
| TT3 | Consulta sin autenticación / sesión expirada | Petición sin JWT válido | Mitigada: validación de contexto de seguridad antes de llamar al MCP (FR-006) | III |
| TT4 | Exposición del vault de tokenización o del core por el gateway | Servicio interno alcanzable desde fuera / publicado como target | Mitigada: solo se publican MCP de agente; core y tokenización no son targets ni comparten red de borde (Principio IV, FR-014). La tokenización no participa en esta iteración | IV |
| TT5 | Prompt injection que fuerza datos crudos o una operación fuera de alcance | Mensaje manipula al LLM para exfiltrar o "activar/desactivar" un flag | **Parcial.** La autorización no depende del prompt; la feature es solo lectura (no hay tool de escritura que activar). Pero como el PAN SÍ está en el contexto del LLM (SEC-003), una inyección puede exfiltrarlo | I, II, III |
| TT6 | Reutilización de tokens entre conversaciones/agentes | Token emitido en otra conversación | N/A esta iteración (sin tokens opacos). Reaplicará al remediar SEC-003 | II |
| TT7 | Fuga de PII por logs/trazas | Logging de request/response completo | Auditoría de negocio sin PII (D3, FR-013). **Riesgo residual**: los logs del propio LLM/trazas de la tool pueden contener el PAN en claro mientras exista SEC-003 | V |
| TT8 | Fuga de información de control de uso (flags) | Los flags llegan al LLM | Aceptada por diseño: los flags NO son identificadores sensibles; son el dato que el cliente pidió consultar. Sin brecha | II |

Brechas abiertas al cierre de Fase 0: **SEC-003 (Alta)** — número de tarjeta en claro hacia el
LLM, aceptada y registrada en la bitácora central [`WARNING.MD`](../../docs/WARNING.MD). Amplía el
impacto de TT1, TT5 y TT7. Uso limitado a entorno de prueba hasta remediar. Se revisará en la
puerta de seguridad previa al cierre.
