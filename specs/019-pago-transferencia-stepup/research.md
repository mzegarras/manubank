# Research: Pago/transferencia con autorización step-up por URL

**Feature**: 019-pago-transferencia-stepup | **Date**: 2026-12-05

Decisiones **D1–D10** (Decision / Rationale / Alternatives) + **Threat Model** (Principio I). No
quedan marcadores NEEDS CLARIFICATION.

## D1 — Transporte de la "carga de URL": NO elicitation MCP

- **Decision**: La URL de autorización se transporta como **resultado normal de la tool**
  `confirmar_pago` (estado `requiere_autorizacion` con `datos.url`), sobre el canal **cliente→servidor**.
  Se **descarta** la elicitation del protocolo MCP (`ctx.elicit_url`).
- **Rationale**: Se verificó que **agentgateway v1.7.0** no soporta ni **gobierna** peticiones
  servidor→cliente (elicitation/sampling/roots): (a) no figuran en su documentación de compatibilidad
  de spec; (b) en la práctica atraviesan el gateway **sin pasar por el response hook** → ni política CEL
  ni auditoría (hueco de confianza contrario al **Principio X**); (c) nuestro gateway corre
  `statefulMode: stateless` (`[014]`) **sin `Mcp-Session-Id`**, lo que rompe el enrutamiento
  servidor→cliente que la elicitation necesita. El canal cliente→servidor sí es soportado, auditado y
  compatible con *stateless*.
- **Alternatives considered**: (i) `ctx.elicit_url` nativo → bloqueado por el gateway y rompería
  `stateless`; (ii) pasar a `stateful` + aceptar el hueco de auditoría → revierte `[014]` y abre brecha;
  (iii) un canal lateral fuera del MCP → viola la frontera única del Gateway (X). El SDK **sí** expone
  `ElicitRequestURLParams`/`UrlElicitationCapability`/`ElicitCompleteNotification`, por lo que el
  descarte es por el **transporte** (gateway), no por el SDK.

## D2 — Ubicación de la capacidad: operación nueva en `mcp_cuentas` (caso (b))

- **Decision**: Añadir **dos tools** (`preparar_pago`, `confirmar_pago`) al MCP de Cuentas ya publicado;
  **no** se crea un MCP ni se toca `gateway/agentgateway/config.yaml` ni la topología del compose para
  publicar un target (FR-021).
- **Rationale**: El pago opera sobre cuentas (origen por `id_ref` que ya resuelve `mcp_cuentas` contra el
  vault). "Una capacidad nueva = operación nueva en un MCP ya publicado" es el caso (b) de la
  arquitectura; el cliente del gateway (`GatewayMcpBridge`, `[014]`) es genérico y sirve las tools nuevas
  vía `tools/list` sin cambios de infraestructura.
- **Alternatives considered**: MCP nuevo `mcp_pagos` (caso (a), como `013`) → innecesario; duplicaría la
  resolución de `id_ref`/pertenencia de cuentas y añadiría un target y una cascada OBO sin beneficio.

## D3 — Principio VIII verificable en código (dos pasos + gate + idempotencia)

- **Decision**: `preparar_pago` crea un **intent** y devuelve `payment_id` + resumen; `confirmar_pago`
  solo ejecuta el pago cuando existe una **autorización aprobada** (token de transacción). El
  `payment_id` es (1) el **gate**: sin autorización aprobada el core **no** se invoca; (2) la **clave de
  idempotencia**: `payment_id`→folio (replay ⇒ mismo folio, no duplica).
- **Rationale**: Materializa la confirmación "verificable en código" que exige el Principio VIII sin
  depender de la buena fe del modelo. Reutiliza el patrón probado de `013` (token de un solo uso = gate +
  idempotencia), elevado aquí a "token de transacción aprobado por el AS".
- **Alternatives considered**: Confirmación solo conversacional (LLM pregunta "¿seguro?") → insuficiente
  para mover dinero (una instrucción en prompt es preferencia, no control, Principio V). Un único paso
  `pagar(...)` → no permite el gate de autorización fuera de banda.

## D4 — Step-up = Device Authorization Grant (RFC 8628) + RAR (RFC 9396)

- **Decision**: La autorización fuerte usa un **Device Authorization Grant** contra **Keycloak
  (expuesto)**: `confirmar_pago` inicia el device-auth con `authorization_details` (RAR) que **liga
  monto+beneficiario**, obtiene `verification_uri_complete` (la URL que ve el cliente) y un
  `device_code`; el MCP hace **polling saliente** al token endpoint con ese `device_code`.
- **Rationale**: El Device Grant está pensado para "autoriza en otro dispositivo/navegador y el servicio
  espera"; encaja 1:1 con el flujo del usuario (abrir URL, aprobar, el servicio completa por detrás) y
  **no requiere redirect_uri entrante**. RAR (RFC 9396) ata el consentimiento al **monto y beneficiario**
  concretos (no un scope genérico), de modo que aprobar autoriza *esta* transferencia.
- **Alternatives considered**: (i) Authorization Code + redirect/callback → exige exponer un endpoint
  entrante alcanzable por el navegador (ver D5); (ii) CIBA (OIDC) → válido pero menos directo para
  "abrir una URL"; el `verification_uri_complete` del Device Grant es exactamente la URL a cargar.
  **Preview de Keycloak**: RAR/`parameterized-scopes` son features *preview* → extiende SEC-013.

## D5 — Sin callback entrante (resuelve la pregunta abierta de la spec)

- **Decision**: El MCP se entera de la aprobación **solo por polling saliente** al AS. **No** se expone
  ningún puerto de host en `mcp_cuentas` ni se añade un servicio de callback.
- **Rationale**: `mcp_cuentas` vive en `manubank-interna`/`manubank-vault` **sin `ports:`** (aislamiento,
  Principio X). Un redirect/callback entrante obligaría a exponerlo (o a un servicio de borde) con puerto
  de host → ingress a un componente interno. El Device Grant por *polling* convierte el "callback" en una
  **llamada saliente** `mcp_cuentas → keycloak` (ya alcanzable por `manubank-interna`); el navegador solo
  habla con **Keycloak**, que ya está expuesto. Decisión del usuario: **exponer Keycloak**, no el MCP.
- **Alternatives considered**: exponer `mcp_cuentas`/un callback de borde → más piezas y nueva superficie
  de ingress (tensión con X, nueva SEC). Rechazado.

## D6 — Interacción de autorización en el cliente (no en el LLM)

- **Decision**: Un módulo de cliente (`src/agent/autorizacion/interaccion_stepup.py`) intercepta el
  estado `requiere_autorizacion`: valida la URL (HTTPS + allowlist), pide `¿Abrir en el navegador?
  [s/N]`, abre el navegador del sistema e imprime la URL completa (+QR en remoto), y hace **polling** de
  `confirmar_pago` hasta un estado terminal. La **URL nunca** entra al contexto del LLM; el LLM solo ve
  el resultado terminal (`pago_realizado`/`pago_rechazado`/`pago_expirado`) o la cancelación.
- **Rationale**: Seguridad (la URL/el *loop* son responsabilidad del cliente, no del modelo) y fidelidad
  al flujo del usuario (pasos 5–8, 11–13). El wrapper de `confirmar_pago` compone `construir_tool_mcp`
  con esta interacción (desviación justificada en el plan).
- **Alternatives considered**: delegar el *polling* al LLM (no fiable, expone la URL) o al bucle del REPL
  (no ve tool-calls individuales). Rechazados.

## D7 — QR en sesión remota: dependencia opcional degradable

- **Decision**: Si la sesión es remota (sin navegador local) se imprime un **QR ASCII** de la URL con
  `qrcode` como **dependencia opcional**; si no está instalada, se degrada a imprimir solo la URL.
- **Rationale**: El QR es conveniencia (abrir en el móvil), no un control. No debe ser dependencia dura ni
  romper la suite offline. Detección simple de "remoto" (p. ej. `SSH_CONNECTION`/sin display) con default
  conservador.
- **Alternatives considered**: QR siempre (dependencia dura) → innecesario; servicio web para el QR →
  sobreingeniería.

## D8 — Almacén de intents interno al MCP; origen por `id_ref`, beneficiario enmascarado

- **Decision**: El **intent de pago** vive en un almacén **interno del MCP** (en memoria inyectable con
  reloj y fábrica de `payment_id`, patrón `almacen_tokens.py` de `013`; **Redis** como opción real). La
  cuenta **origen** se referencia por `id_ref` y se resuelve contra el **vault** (`[009]`); el
  **beneficiario** (cuenta externa de tercero) **no** se tokeniza —se **enmascara** (`[010]`)— y el
  **concepto** se **sanea** (`[016]`).
- **Rationale**: Como **no hay callback externo** (D5), el intent lo toca solo el proceso del MCP → no
  exige Redis para el MVP (coherente con `013`). El origen es PII tokenizable (ya lo es en cuentas); el
  beneficiario externo no está en el vault del usuario, así que se minimiza por enmascarado.
- **Alternatives considered**: tokenizar el beneficiario externo en el vault → el vault parte por la
  terna del usuario y no "posee" cuentas de terceros; forzar Redis siempre → innecesario sin callback.

## D9 — Auditoría aditiva sin PII

- **Decision**: Ampliar `shared/auditoria.py` de forma **aditiva**: `Resultado +=
  {pago_preparado, pago_realizado, pago_rechazado, pago_expirado}`; `referencia` = **folio** (no PII);
  `capacidad` = **scope** (`cuentas:pagos:preparar`/`cuentas:pagos:confirmar`). **Nunca** se registra la
  URL, el `payment_id`, el beneficiario, el importe ni el `sub` en claro (identidad hasheada).
- **Rationale**: Deja auditable "qué se preparó/ejecutó" (Principio VIII) sin convertir el log en vía de
  fuga (Principio XI). Reutiliza el campo `referencia` de `013` y el `capacidad` de `018`.
- **Alternatives considered**: registrar el importe "para conciliación" → viola XI (monto = dato
  sensible); usar un log por-módulo → se prohíbe duplicar auditoría.

## D10 — Threat Model y brechas (`WARNING.MD`)

- **TM del flujo** cliente→agente→gateway→`mcp_cuentas`→(AS Keycloak / core): el agente nunca ve el
  número de origen ni el beneficiario completo (X); la URL no entra al LLM (D6); el beneficiario/concepto
  son dato no confiable (VI, TM9 prompt injection); el gate de ejecución es el token de transacción
  aprobado (VIII); identidad fuera de banda (IV, OBO `[018]`).
- **SEC-004 [019]** (se extiende): beneficiario/concepto en claro hacia el LLM; mitigado por enmascarado +
  saneo; residual del concepto = clase **SEC-008** (aceptada, prueba).
- **SEC-013 [019]** (se extiende): Device Grant + RAR usan features **preview** de Keycloak y el AS corre
  **fake** en el demo (como OBO→vault de `[018]`). Solo prueba.
- **SEC-012 [019]** (se extiende): **Keycloak expuesto** (puerto de host) + consola/realm de prueba sin
  endurecer (clase SEC-006). Remediación con el endurecimiento de SEC-002/005.
- **SEC-002/005**: **cerradas** por `[018]`; se heredan. Las 2 tools pasan por la verificación OBO de
  resource server ya vigente; la llamada MCP→core del pago usa el **token de transacción** verificado.

**Output**: todas las incógnitas resueltas; no hay NEEDS CLARIFICATION.
