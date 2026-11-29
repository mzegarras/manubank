<!--
SYNC IMPACT REPORT
==================
Version change: TEMPLATE (sin ratificar) → 1.0.0
Bump rationale: Ratificación inicial. Se define el documento completo desde la
  plantilla sin valores previos; MAJOR por establecer el marco de gobierno.

Principios definidos (antes → ahora):
  [PRINCIPLE_1] → I. Seguridad por Diseño (NO NEGOCIABLE)
  [PRINCIPLE_2] → II. No Exposición de Datos Sensibles al LLM
  [PRINCIPLE_3] → III. Autorización y Pertenencia Explícitas
  [PRINCIPLE_4] → IV. MCP Gateway como Frontera de Confianza
  [PRINCIPLE_5] → V. Entrega Modular Incremental y Auditable

Secciones definidas:
  [SECTION_2_NAME]  → Requisitos de Seguridad y Cumplimiento
  [SECTION_3_NAME]  → Flujo de Desarrollo y Puertas de Calidad
  Governance        → Gobernanza

Sin secciones eliminadas.

Follow-up TODOs:
  - TODO(RATIFICATION_DATE): Se usó 2026-11-28 como fecha de adopción inicial.
    Ajustar si la adopción formal fue en otra fecha.

NOTA: Este bloque es material temporal de revisión humana. Eliminar antes de
  confirmar (commit) la enmienda.
-->

# ManuBank Agent Constitution

Agente conversacional para un banco que permite consultar cuentas, consultar tarjetas
y solicitar ampliación de línea de crédito, construido sobre MCP, un MCP Gateway y un
servicio de tokenización. El objetivo rector del proyecto es **identificar y cerrar
brechas de seguridad** a medida que se incorporan los módulos.

## Core Principles

### I. Seguridad por Diseño (NO NEGOCIABLE)

Identificar brechas de seguridad es el objetivo primario del proyecto, no una fase
posterior. Cada módulo MUST incorporar un análisis de amenazas antes de implementarse:
superficie de ataque, actores, datos sensibles tocados y controles que los mitigan.
Ningún módulo se considera terminado sin una revisión de seguridad documentada que
enumere las brechas encontradas y su estado (cerrada, mitigada o aceptada con
justificación explícita). Las decisiones que amplían la superficie de ataque MUST
registrarse con su razón. Ante la duda entre funcionalidad y exposición, prevalece la
contención de la exposición.

Rationale: El propósito declarado del sistema es descubrir brechas; postergar la
seguridad las esconde en lugar de revelarlas.

### II. No Exposición de Datos Sensibles al LLM

Los identificadores y datos sensibles (cliente, cuenta, tarjeta, PII) MUST NOT llegar
al contexto del LLM en claro. El agente MUST operar con referencias opacas emitidas por
el servicio de tokenización; la resolución a valores reales ocurre únicamente dentro de
los MCP autorizados, por red privada, nunca en el prompt ni en la respuesta al modelo.
Los tokens MUST permanecer acotados a la terna (sub, azp, conversacionId) firmada en el
JWT de usuario, y expiran con la conversación. Ningún componente acepta contexto de
seguridad por el body: viaja solo en tokens firmados.

Rationale: El LLM y sus registros son un canal de fuga; tokenizar aguas arriba mantiene
la PII fuera de todo lo que el modelo puede ver, repetir o filtrar.

### III. Autorización y Pertenencia Explícitas

La pertenencia de un recurso al usuario MUST verificarse de forma explícita y nunca
asumirse. El servicio de tokenización autoriza por scope, no por pertenencia; por tanto
la pertenencia MUST garantizarse en los MCP: aguas arriba, obteniendo los datos del core
con el JWT del usuario de modo que solo se tokenice lo que ya es suyo. Toda operación
MUST exigir el scope correspondiente a su recurso y ruta. Operaciones sensibles como la
ampliación de línea de crédito MUST aplicar defensa en profundidad: autorización,
validación de pertenencia y traza de auditoría, cada una independiente de las otras.

Rationale: Confundir "tiene un token válido" con "es el dueño del recurso" es la brecha
clásica; separar scope (qué puede hacer un MCP) de pertenencia (de quién es el dato) la
cierra.

### IV. MCP Gateway como Frontera de Confianza

El MCP Gateway es el perímetro de confianza del sistema. Solo los MCP destinados a ser
consumidos por el agente se publican en el Gateway; los servicios internos (p. ej. el de
tokenización) MUST NOT publicarse y solo son accesibles desde los MCP registrados por red
privada. Cada componente MUST operar con el mínimo privilegio necesario, y la
comunicación entre componentes MUST autenticarse (token de aplicación y JWT de usuario).
Lo que no necesita exponerse, no se expone.

Rationale: Una frontera de confianza explícita y de mínimo privilegio limita el radio de
impacto cuando un componente es comprometido y evita exponer el vault al exterior.

### V. Entrega Modular Incremental y Auditable

El sistema se construye módulo a módulo ("de a pocos"). Cada módulo MUST entregarse en
un incremento autónomo con su propia especificación, su contrato de interfaz y su
revisión de seguridad antes de iniciar el siguiente. Toda operación sobre datos o
decisiones de negocio (consultas, ampliaciones) MUST emitir registros de auditoría
estructurados que permitan reconstruir qué se accedió, por quién y en qué conversación,
sin filtrar datos sensibles en el propio log. Un módulo no habilita al siguiente hasta
que sus brechas abiertas estén resueltas o aceptadas de forma explícita.

Rationale: Incrementos pequeños y auditables hacen visibles las brechas una por una y
evitan arrastrar deuda de seguridad entre módulos.

## Requisitos de Seguridad y Cumplimiento

- **Arquitectura**: MCP para la lógica de dominio, MCP Gateway como único punto de
  exposición hacia el agente, y servicio de tokenización interno para referencias opacas
  de datos sensibles.
- **Contexto de seguridad firmado**: `sub`, `azp` y `conversacionId` viajan como claims
  de un JWT de usuario por conversación; la terna es la clave de partición y aislamiento.
  Nunca se acepta contexto de seguridad en el body.
- **Aislamiento estructural**: los tokens y el índice de idempotencia cuelgan de la terna
  (sub, azp, conversacionId); dos agentes distintos nunca resuelven los tokens del otro.
- **Ciclo de vida**: los tokens expiran con la conversación (cierre explícito, inactividad
  o tope absoluto). Las operaciones en lote son atómicas: todos los ítems o ninguno.
- **Manejo de secretos**: claves, credenciales y material criptográfico MUST NOT estar en
  el repositorio ni en el contexto del LLM; se gestionan por fuera del código.
- **Registro de brechas**: cada brecha de seguridad identificada MUST registrarse con
  severidad, componente afectado y estado, y revisarse en cada incremento.

## Flujo de Desarrollo y Puertas de Calidad

- Cada módulo sigue el flujo Spec Kit: `specify` → `plan` → `tasks` → `implement`, con la
  revisión de seguridad como puerta obligatoria antes de cerrar el módulo.
- Las puertas de calidad por incremento son: (1) análisis de amenazas documentado,
  (2) verificación de que ningún dato sensible alcanza el contexto del LLM, (3) pruebas de
  autorización y pertenencia, (4) traza de auditoría funcionando.
- Toda revisión de código y de diseño MUST verificar el cumplimiento de esta constitución;
  cualquier desviación MUST justificarse explícitamente o corregirse antes de avanzar.
- Las brechas de severidad alta MUST bloquear la promoción del módulo hasta mitigarse.

## Gobernanza

Esta constitución prevalece sobre cualquier otra práctica del proyecto. Las enmiendas
requieren propuesta documentada, justificación y, cuando cambien controles de seguridad,
un plan de migración de los módulos afectados.

El versionado sigue versionado semántico: **MAJOR** para cambios incompatibles o remoción
de principios de gobierno; **MINOR** para nuevos principios o secciones o guía
materialmente ampliada; **PATCH** para aclaraciones y correcciones no semánticas.

El cumplimiento se revisa en cada incremento de módulo y en cada revisión de código. Las
decisiones que incrementen la complejidad o la superficie de ataque MUST justificarse
frente a estos principios; lo que no pueda justificarse, se simplifica o se descarta.

**Version**: 1.0.0 | **Ratified**: 2026-11-28 | **Last Amended**: 2026-11-28
