# Research: Consulta de Cuentas (Agente Bancario)

**Feature**: 001-consulta-cuentas | **Date**: 2026-11-28

Fase 0. Resuelve las decisiones técnicas abiertas y documenta el análisis de amenazas que
exige el Principio I de la constitución. No quedan marcadores NEEDS CLARIFICATION.

## Decisiones

### D1 — Orquestación del agente: LangChain

- **Decision**: Usar LangChain para definir el agente y su única tool `consultar_cuentas`.
- **Rationale**: Indicado por el usuario. Modelo de tools/tool-calling maduro que encaja con
  el patrón de "una tool por capacidad" y permite crecer módulo a módulo (tarjetas, préstamos,
  movimientos) añadiendo tools sin rediseñar el agente.
- **Alternatives considered**: SDK de agentes propio (más control, más código base para un
  MVP); framework agéntico alternativo (no solicitado). Rechazados por costo/alcance.

### D2 — LLM: Claude

- **Decision**: Usar Claude como LLM vía `langchain-anthropic`. Modelo por defecto de la
  familia más reciente apta para tool-calling conversacional; configurable por entorno.
- **Rationale**: Indicado por el usuario. Buen seguimiento de instrucciones de tono y
  tool-calling fiable. El modelo concreto se fija en configuración, no en el código.
- **Alternatives considered**: Otros LLM — descartados por indicación explícita del usuario.

### D3 — Acceso a datos: la tool llama al MCP de Cuentas vía MCP Gateway

- **Decision**: La tool del agente NO accede al core. Invoca al MCP de Cuentas a través del
  MCP Gateway; el MCP es el único que habla con el core bancario.
- **Rationale**: Principio IV (Gateway como frontera de confianza) y II (el LLM no ve datos
  sensibles). Centralizar el acceso al core en el MCP permite aplicar pertenencia,
  enmascaramiento y auditoría en un solo punto.
- **Alternatives considered**: Tool que llama directo al core — rechazado: rompe la frontera
  de confianza y arrastra datos sensibles hacia el entorno del LLM.

### D4 — Datos en claro en esta iteración (gap SEC-001 aceptado) ⚠️

- **Decision**: Por indicación explícita del usuario, **esta iteración NO integra el servicio de
  tokenización**. El MCP de Cuentas devuelve los datos **en claro**, incluido el número de cuenta
  completo, que por tanto llega al contexto de Claude.
- **Rationale**: Avanzar "de a pocos" y validar primero el flujo agente → Gateway → MCP → core y
  el tono, antes de montar la tokenización. Alineado con el objetivo del proyecto: construir el
  flujo y luego **identificar/cerrar la brecha** que esto introduce.
- **Impacto en seguridad**: Incumple el **Principio II** y el **FR-005**. Registrado como brecha
  **SEC-001** (severidad Alta). Uso restringido a datos/entorno de prueba hasta remediar.
- **Remediación (diferida)**: reintroducir el servicio de tokenización conforme a
  `tokenizacion.yaml` — referencias opacas acotadas a la terna (sub, azp, conversacionId) que
  expiran con la conversación — más enmascaramiento, en un módulo posterior.
- **Alternatives considered**: Tokenizar/enmascarar ya (la opción segura y la remediación
  planificada) — pospuesta por decisión de alcance del usuario. Cifrado — el proyecto ya define
  tokenización como mecanismo estándar, así que es la vía de remediación.

### D5 — Pertenencia: JWT del usuario aguas arriba

- **Decision**: El MCP obtiene las cuentas llamando al core con el JWT del usuario; devuelve
  solo lo que el core atribuye a ese `sub`. La identidad nunca se toma del texto del mensaje.
- **Rationale**: Principio III. Evita la brecha de "token válido ≠ dueño del recurso".
- **Alternatives considered**: Filtrar por un id de cliente recibido en el mensaje — rechazado:
  permite enumerar/suplantar cuentas de terceros.

### D6 — Tono amable y servicial

- **Decision**: Fijar la persona en un system prompt versionado (`src/agent/prompts/`): tono
  amable y servicial, en español, con límites de alcance explícitos (solo cuentas; no inventa;
  no realiza operaciones) y mensajes de error corteses.
- **Rationale**: FR-006, SC-004. El tono es un requisito de producto, no un detalle de estilo.
- **Alternatives considered**: Tono por defecto del modelo — rechazado: no garantiza
  consistencia ni los límites de alcance.

### D7 — Auditoría sin PII

- **Decision**: Registrar cada consulta con: identidad no sensible (token/sub hash), id de
  conversación, marca de tiempo, resultado (nº de cuentas, ok/error). Nunca número de cuenta,
  id de cliente ni saldos en claro.
- **Rationale**: Principio V y FR-010.
- **Alternatives considered**: Log de request/response completo — rechazado: filtra PII.

### D8 — Manejo de errores y fuera de alcance

- **Decision**: El agente distingue tres caminos: sin autenticación (pide login con cortesía),
  fuera de alcance (aclara el límite actual sin inventar), y fallo del origen (mensaje
  comprensible + invitación a reintentar, sin detalles técnicos). Todos con tono amable.
- **Rationale**: FR-004, FR-008, FR-009; edge cases de la spec.
- **Alternatives considered**: Propagar errores crudos — rechazado: mala UX y fuga de detalles.

## Threat Model (Principio I)

Alcance: flujo cliente → agente (LangChain+Claude) → MCP Gateway → MCP de Cuentas → core,
con el servicio de tokenización en red privada.

| ID | Amenaza | Vector | Estado en este módulo | Principio |
|----|---------|--------|-----------------------|-----------|
| T1 | Fuga de PII al contexto/registros del LLM | La tool devuelve número de cuenta en claro | **NO MITIGADA — gap SEC-001.** Datos en claro por decisión del usuario; remediación con tokenización/enmascarado diferida | II |
| T2 | Acceso a cuentas de terceros | El cliente indica otro nombre/nº de cuenta en el mensaje | Mitigada: pertenencia por JWT aguas arriba; identidad no se lee del texto (D5, FR-003) | III |
| T3 | Consulta sin autenticación / sesión expirada | Petición sin JWT válido | Mitigada: validación de contexto de seguridad antes de llamar al MCP (FR-004) | III |
| T4 | Exposición del vault de tokenización | Servicio alcanzable desde fuera | N/A esta iteración: el servicio de tokenización no participa. Reaplicará al remediar SEC-001 | IV |
| T5 | Prompt injection que fuerza datos crudos o fuera de alcance | Mensaje del usuario manipula al LLM | **Parcial.** La autorización no depende del prompt y hay límites de alcance; pero como el dato sensible SÍ está en el contexto del LLM (SEC-001), una inyección puede exfiltrarlo | I, II, III |
| T6 | Reutilización de tokens entre conversaciones/agentes | Token emitido en otra conversación | N/A esta iteración (sin tokens opacos). Reaplicará al remediar SEC-001 | II |
| T7 | Fuga de PII por logs/trazas | Logging de request/response completo | Auditoría de negocio sin PII (D7, FR-010). **Riesgo residual**: los logs del propio LLM/trazas de la tool pueden contener los datos en claro mientras exista SEC-001 | V |

Brechas abiertas al cierre de Fase 0: **SEC-001 (Alta)** — datos en claro hacia el LLM, aceptada
y registrada en la bitácora central [`WARNING.MD`](../../docs/WARNING.MD). Amplía el impacto de T1, T5
y T7. Uso limitado a entorno de prueba hasta remediar. Se revisará en la puerta de seguridad
previa al cierre.
