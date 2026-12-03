<!--
SYNC IMPACT REPORT
==================
Version change: 1.1.0 → 2.0.0
Bump rationale: MAJOR. Se REDEFINE un principio existente de forma incompatible hacia atrás.
  El Principio X cambia el modelo de autenticación entre componentes: de "token de aplicación
  entre servicios + JWT de usuario extremo a extremo" (dos credenciales SEPARADAS) a un
  "token de usuario DELEGADO" (OAuth On-Behalf-Of / token-exchange RFC 8693) audience-bound,
  downscoped por capacidad y con cadena de actor (claim `act`). El diseño vigente ([017]:
  app-token de servicio + JWT de usuario como argumento) queda NO conforme hasta migrar en
  [018]. Redefinición incompatible de un principio = MAJOR.

Principio redefinido:
  X. Frontera de confianza del Gateway — se conservan intactas sus demás garantías (único
     punto de exposición, servicios internos no publicados, mínimo privilegio, anti
     confused-deputy / no passthrough); SOLO cambia el mecanismo de autenticación entre
     componentes (dos tokens separados → token de usuario delegado con cadena de actor).

Principios I–IX, XI: SIN CAMBIOS.

Secciones modificadas:
  "Verificación automática": el chequeo del Principio X pasa de "tramo sin token de aplicación"
     a "tramo sin token de usuario delegado audience-bound/con scope/con cadena de actor".
  Resto de secciones (Flujo de trabajo, Gobierno): sin cambios.

Impacto en artefactos que referencian la constitución (fuera del alcance de este comando,
  seguimiento manual): WARNING.MD (SEC-002/SEC-005) describe el modelo de dos tokens como
  remediación comprometida; con esta enmienda la remediación es el modelo delegado OBO de
  [018] → conviene actualizar esas fichas. CLAUDE.md menciona "modelo de dos tokens" (notas
  [017]) → actualizar al cerrar [018].

Follow-up TODOs: ninguno. Fechas: Ratificada 2026-11-29; Última enmienda 2026-12-03.

NOTA: Este bloque es material temporal de revisión humana. Eliminar antes de confirmar
  (commit) la enmienda.
-->

# Constitution de ManuBank Agentes

## Principios

### I. System prompt mínimo

El system prompt contiene solo identidad, tono, alcance y políticas transversales.
NO DEBE mencionar tools por nombre, ni sus parámetros, ni sus códigos de estado.
Agregar una tool NO DEBE requerir cambios en el system prompt.

Razón: un prompt que crece con cada tool se vuelve difícil de mantener y de probar,
y las reglas quedan lejos del lugar donde el modelo las necesita.

### II. Tools autodescriptivas

La descripción y el schema de cada tool DEBEN bastar para usarla bien sin leer el
system prompt. Cada descripción incluye:

- qué devuelve y de quién (siempre del cliente autenticado);
- cuándo usarla y cuándo no, si existe otra tool parecida;
- cada parámetro con su tipo, rango y valor por defecto;
- los estados que puede devolver.

Razón: el modelo lee la descripción en el momento de decidir la llamada, y la tool
debe poder reutilizarse en otro agente sin arrastrar un prompt.

### III. Resultados autodescriptivos

Toda tool devuelve la forma `{estado, mensaje, datos}`.

- `estado` es `ok` o un código propio de la situación (`sin_cuentas`,
  `sin_tarjetas`, `sin_movimientos`, `periodo_invalido`, `no_autenticado`,
  `error_origen`).
- Un resultado vacío es un estado propio, no una lista vacía ni una excepción.
- `mensaje` describe el hecho en lenguaje natural; no dicta la respuesta al cliente.
- `datos` contiene únicamente campos que se pueden mostrar al cliente.
- Ningún resultado expone detalles técnicos del origen (trazas, nombres de
  sistemas, códigos internos).

Razón: el modelo no debe adivinar por qué no hay datos, y el prompt no debe
enumerar códigos.

### IV. Identidad desde la sesión

El identificador del cliente se obtiene del contexto autenticado dentro de la tool.
Ninguna tool acepta el identificador del cliente, ni de un tercero, como argumento.

Razón: lo que el modelo no puede parametrizar no puede ser manipulado por el
cliente ni por contenido inyectado.

### V. Controles fuera del modelo

Autenticación, autorización y límites de alcance se garantizan en código. El system
prompt solo sirve para que el asistente explique el límite al cliente con cortesía.
Si no hay sesión válida, la aplicación DEBERÍA resolverlo antes de invocar al
agente; la tool verifica igualmente y devuelve `no_autenticado`.

Razón: una instrucción en un prompt es una preferencia, no un control.

### VI. Datos no confiables

Todo texto proveniente del origen de datos (glosas, descripciones, nombres de
comercio) se entrega delimitado en el resultado de la tool y se trata como
contenido a mostrar, nunca como instrucción.

Razón: es la vía principal de prompt injection en un asistente bancario.

### VII. Normalización determinista

Los mapeos fijos se resuelven en la tool, no en el modelo. Ejemplo: un flag
booleano o nulo se devuelve como "habilitada", "deshabilitada" o "no disponible".
Un dato ausente se entrega como ausente explícito; el modelo no lo deduce.

Razón: lo determinista no debe depender de una interpretación probabilística.

### VIII. Operaciones con efecto

Las tools son de solo lectura salvo que el spec del feature declare lo contrario.
Una tool que modifica estado (pagos, transferencias, aperturas, cambios de
configuración) DEBE:

- tener su propio spec con escenarios de aceptación;
- mostrar al cliente el detalle de la operación y obtener su confirmación explícita
  antes de ejecutarla;
- ser idempotente o recibir una clave de idempotencia;
- dejar registro auditable de quién confirmó y qué se ejecutó.

Razón: un error en una consulta se corrige con otra consulta; un error en una
operación mueve dinero.

### IX. Evals obligatorias

Todo cambio al system prompt, a la descripción de una tool o a la forma de un
resultado DEBE pasar el set de casos de regresión antes de integrarse. Cada
escenario de aceptación de un spec tiene al menos un caso de eval. El set incluye
siempre: resolución de periodos relativos, datos ausentes, glosa con instrucción
inyectada, pedido de datos de un tercero y falla del origen.

Razón: en un agente, los cambios de texto son cambios de comportamiento.

### X. Frontera de confianza del Gateway

El MCP Gateway es el **único punto de exposición** de las capacidades hacia el agente y el
perímetro de confianza del sistema. Solo los MCP destinados a ser consumidos por el agente
se publican en el Gateway; los servicios internos (tokenización, core bancario) NO DEBEN
publicarse y solo son accesibles **por red privada** desde los MCP registrados. Cada
componente opera con el **mínimo privilegio** necesario. Lo que no necesita exponerse, no se
expone.

La comunicación entre componentes DEBE autenticarse mediante un **token de usuario delegado**
(OAuth On-Behalf-Of / token-exchange, RFC 8693), no mediante credenciales separadas de
servicio y de usuario. Ese token DEBE:

- estar **ligado por audiencia** (`aud`) al servicio destino concreto, de modo que un token
  válido para un servicio NO sirva en otro (anti *confused deputy*; prohibido el *passthrough*
  de tokens no emitidos para el receptor);
- venir **reducido (downscoped) a la capacidad mínima** necesaria para la operación invocada;
- portar la **cadena de actor** (`act`) que identifique al delegado (p. ej. el Gateway que
  actúa por el usuario, o el MCP que actúa aguas abajo), preservando la identidad del usuario
  (`sub`) y un rastro auditable de "quién actuó por quién";
- ser **verificado como recurso** por el receptor (firma, emisor, audiencia propia, vigencia y
  scope) **antes** de ejecutar lógica de negocio; un token ausente, inválido, expirado, con
  audiencia o scope incorrectos DEBE rechazarse **fail-closed**, sin alcanzar el core ni el vault.

El canje (token-exchange) lo ejecuta, en cada tramo, el componente de confianza que recibe el
token entrante y llama aguas abajo (p. ej. el Gateway para el tramo agente→MCP), nunca el
componente pegado al modelo. La **pertenencia** sobre el recurso (filtrado por `sub`) se sigue
verificando en el origen: el scope autoriza la *capacidad*, la pertenencia autoriza el *recurso*.

Razón: una frontera de confianza explícita y de mínimo privilegio acota el radio de impacto
ante un componente comprometido y evita exponer el core o el vault de tokenización. Un token de
usuario delegado, audience-bound y downscoped con cadena de actor, hace el mínimo privilegio
**verificable por salto** y liga criptográficamente identidad y autorización, en vez de confiar
en dos credenciales independientes sin vínculo entre sí.

### XI. Auditoría sin PII

Toda operación sobre datos o decisiones de negocio —incluidas las consultas de solo
lectura— DEBE emitir un registro de auditoría estructurado que permita reconstruir qué
resultado se produjo, por quién (identidad **hasheada**, nunca el `sub` ni ningún
identificador en claro) y en qué conversación, sin filtrar PII en el propio log. El registro
es **neutro de capacidad** (p. ej. operación, número de ítems, periodo no sensible) y NO DEBE
incluir números de producto, glosas, montos ni el `sub` en claro. Un intento denegado se
audita sin revelar el dato que lo motivó.

Razón: la trazabilidad es un control de seguridad; un log con PII convierte la auditoría en
una nueva vía de fuga. Complementa el Principio VIII, que además exige registro de la
confirmación en las operaciones con efecto.

## Verificación automática

Estos principios se comprueban con tests, no solo con revisión:

- Principio I: un test falla si el system prompt contiene el nombre de alguna tool
  registrada o alguno de sus códigos de estado.
- Principio III: un test valida que todo resultado cumple el schema
  `{estado, mensaje, datos}`.
- Principio IV: un test falla si el schema de alguna tool declara un parámetro de
  identidad de cliente.
- Principio VIII: un test falla si una tool marcada como de escritura puede
  ejecutarse sin confirmación registrada.
- Principio X: un test falla si un servicio interno (tokenización, core) está
  publicado como target del Gateway, o si un tramo entre componentes acepta tráfico
  sin un token de usuario delegado verificado (audience-bound al receptor, con el
  scope de la capacidad y cadena de actor), o si acepta un token emitido para otro
  servicio (passthrough / audiencia ajena).
- Principio XI: un test falla si un registro de auditoría contiene PII (el `sub` en
  claro, números de producto, glosas o montos) en lugar de identidad hasheada y
  campos neutros de capacidad.

## Flujo de trabajo

- Cada feature sigue el ciclo specify, plan, tasks, implement.
- El plan deja el contrato de cada tool (schema de entrada, estados, mensajes y
  descripción) en `contracts/` dentro de la carpeta del feature.
- El system prompt es un artefacto versionado en el repositorio, no un string
  dentro del código.
- Las tareas de cada feature incluyen crear y correr sus casos de eval.

## Gobierno

Esta constitution prevalece sobre cualquier otra práctica del proyecto. Todo plan
verifica su cumplimiento antes de pasar a tareas. Una excepción a un principio DEBE
quedar documentada en el plan con su justificación y la alternativa descartada.
Las enmiendas se hacen por cambio versionado a este archivo, indicando qué
principio cambia y por qué.

**Version**: 2.0.0 | **Ratified**: 2026-11-29 | **Last Amended**: 2026-12-03
