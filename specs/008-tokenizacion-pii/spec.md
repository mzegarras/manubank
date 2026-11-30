# Feature Specification: Servicio de tokenización genérico de PII

**Feature Branch**: `008-tokenizacion-pii`

**Created**: 2026-11-29

**Status**: Publicado

**Input**: User description: "Vamos a crear un servicio de tokenización genérico, podemos guardar cualquier tipo de recurso del tipo PII. Por ejemplo si pasan el número de la cuenta '112213132-132123' me retorna un id aleatorio que solo dura durante 15 min. En la respuesta debe retornar 'id_ref:acct_anc23,account:*** **** **** 2123'. Cuando ingrese el id_ref, me retornará el valor original. La información será almacenada en redis y cada conversación debe tener un ttl. Las tools trabajan con el id_ref y el agente debe guardar la relación del valor masking con el id_ref. Este valor debe ser enviado al tool."

## Contexto del proyecto *(no normativo, orienta el alcance)*

ManuBank expone hoy identificadores sensibles **en claro** hacia el contexto del LLM
(números de cuenta, PAN de tarjeta, referencias y glosas de movimientos). Esas brechas
están registradas como **SEC-001** (cuentas), **SEC-003** (tarjetas) y **SEC-004**
(movimientos) en `WARNING.MD`, aceptadas solo para entorno de prueba. Este feature
introduce el **servicio de tokenización** que la constitución (Principios III y X) y el
diseño final del proyecto venían anticipando: un vault interno que emite referencias
opacas y temporales para que los MCP **nunca** devuelvan el valor sensible al agente.

Existe un contrato borrador previo (`tokenizacion.yaml`, v0.4.0) con endpoints **por tipo
de recurso** (cliente/cuenta/tarjeta). Este feature lo **refina hacia un modelo genérico**
según la descripción del usuario (un mismo servicio tokeniza cualquier recurso PII) y fija
el modelo de vigencia (15 min) y el almacenamiento (Redis). Las divergencias con el
borrador se resuelven en este spec.

## Clarifications

### Session 2026-11-29

- Q: ¿Qué alcance de integración cubre este feature — en qué tools se devuelve `{id_ref, mostrar}`? → A: **Cuentas y tarjetas** (`consultar_cuentas` y `consultar_tarjetas` devuelven `id_ref` + `mostrar` y dejan de exponer el número en claro; cierran SEC-001 y SEC-003). La integración en las tools de **movimientos** queda para un feature de seguimiento.
- Q: Como movimientos (005) aún espera un `numero` en claro y cuentas/tarjetas dejan de devolverlo, ¿cómo queda la selección de producto en movimientos? → A: **Gap funcional temporal documentado**: seleccionar un producto por número en movimientos queda indisponible hasta el feature de integración de movimientos; consultar movimientos sin selector (periodo por defecto) sigue funcionando. No se toca movimientos ni se filtra el número en claro.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El MCP oculta el valor sensible antes de exponerlo al agente (Priority: P1)

Cuando un MCP (p. ej. el de Cuentas) obtiene del core un dato sensible —un número de
cuenta como `112213132-132123`— **no** lo devuelve al agente. En su lugar pide al servicio
de tokenización una referencia opaca y recibe dos cosas: un **id_ref** aleatorio (p. ej.
`acct_anc23`) y un **valor enmascarado** para mostrar al usuario (p. ej. `*** **** ****
2123`). El MCP entrega al agente únicamente `{id_ref, mostrar}`; el valor real nunca sale
del perímetro interno.

**Why this priority**: Es la razón de ser del servicio y la remediación directa de
SEC-001/003/004. Sin esto, el agente sigue viendo PII en claro. Entrega valor por sí sola:
el agente ya puede operar con referencias opacas y mostrar valores enmascarados.

**Independent Test**: Se puede probar aisladamente emitiendo una referencia para un valor
sensible y verificando que la respuesta contiene un `id_ref` opaco (sin relación derivable
con el valor), un `mostrar` enmascarado que revela a lo sumo los últimos dígitos, y que el
valor original no aparece en ninguna parte de la respuesta destinada al agente.

**Acceptance Scenarios**:

1. **Given** un MCP autenticado con el JWT del usuario y el token de aplicación con el
   scope de emisión, **When** solicita tokenizar el valor `112213132-132123`, **Then**
   recibe un `id_ref` aleatorio y opaco y un `mostrar` enmascarado (p. ej. `*** **** ****
   2123`), y la respuesta no contiene el valor original.
2. **Given** que el mismo valor ya fue tokenizado en la misma conversación, **When** el MCP
   lo tokeniza de nuevo, **Then** recibe el **mismo** `id_ref` (idempotencia por
   conversación), sin crear una referencia nueva.
3. **Given** un lote de varios valores a tokenizar, **When** uno de ellos es inválido,
   **Then** el lote completo se rechaza (atómico) y no se emite ninguna referencia.

---

### User Story 2 - El MCP resuelve la referencia para operar con el valor real (Priority: P1)

Cuando el agente invoca una tool pasando un `id_ref` (como **selector** de un recurso), el
MCP necesita el valor real para consultar el core o ejecutar la operación. El MCP envía el
`id_ref` al servicio de tokenización y recibe el **valor original**. El valor resuelto es
de uso interno del MCP y **nunca** se devuelve al agente.

**Why this priority**: Sin resolución, la referencia opaca es inútil para operar. Junto con
US1 cierra el ciclo emitir→usar que hace funcional el modelo.

**Independent Test**: Emitir una referencia para un valor, resolverla y verificar que se
recupera exactamente el valor original; verificar que una referencia inexistente, de otra
conversación o expirada devuelve una respuesta de error **indistinguible** entre esos casos.

**Acceptance Scenarios**:

1. **Given** un `id_ref` emitido y vigente en la conversación, **When** el MCP lo resuelve,
   **Then** recibe exactamente el valor original tokenizado.
2. **Given** un `id_ref` que no existe, que pertenece a otra conversación/usuario/app, o que
   ya expiró, **When** el MCP intenta resolverlo, **Then** recibe la **misma** respuesta de
   "referencia no válida", sin distinguir la causa (anti-enumeración); la causa real solo
   queda en auditoría.
3. **Given** un `id_ref` emitido para un recurso de otra conversación, **When** se intenta
   resolver desde una conversación distinta, **Then** no se resuelve: el aislamiento por
   conversación es estructural, no una comparación.

---

### User Story 3 - Las referencias expiran y la conversación se revoca (Priority: P2)

Cada referencia vive un tiempo acotado (**15 minutos** por defecto) y, además, toda la
conversación tiene su propia vigencia (TTL): cuando la conversación termina —por cierre
explícito del host agéntico, por inactividad o por tope absoluto— **todas** sus referencias
dejan de ser resolubles de golpe. Seguridad o el host pueden revocar una conversación de
inmediato ante una sospecha.

**Why this priority**: Acota la ventana de exposición de cualquier valor sensible y limita
el radio de impacto si un `id_ref` se filtra. Es un control de seguridad, no un detalle de
confort.

**Independent Test**: Emitir una referencia, simular el avance del reloj más allá del TTL y
verificar que ya no resuelve; cerrar explícitamente una conversación y verificar que todas
sus referencias dejan de resolver y que el cierre es idempotente.

**Acceptance Scenarios**:

1. **Given** una referencia emitida, **When** transcurre su vigencia sin actividad, **Then**
   deja de resolver y responde "referencia no válida".
2. **Given** una conversación con varias referencias, **When** el host la cierra
   explícitamente, **Then** todas sus referencias dejan de resolver simultáneamente.
3. **Given** una conversación ya cerrada o inexistente, **When** se solicita cerrarla de
   nuevo, **Then** la operación responde con éxito igualmente (idempotente) y no revela si
   existía.

---

### User Story 4 - El agente conserva y presenta el valor enmascarado (Priority: P2)

El agente **nunca** ve el valor real: solo maneja el par `{id_ref, mostrar}`. El agente
guarda la relación `id_ref ↔ mostrar` durante la conversación para (a) presentar al usuario
un valor legible y enmascarado y (b) cuando invoca una tool sobre ese recurso, enviar el
`id_ref` como selector **y** el valor enmascarado asociado. El valor enmascarado es solo de
presentación: la tool nunca lo usa para decidir acceso ni lo trata como prueba de
pertenencia.

**Why this priority**: Define cómo el agente usa las referencias de forma segura y cómo el
usuario sigue viendo información útil (los últimos dígitos) sin que el dato sensible entre al
modelo. Depende de US1 (que produce el par) pero es independiente en su prueba.

**Independent Test**: Verificar que, dado un `{id_ref, mostrar}`, el agente puede referirse
al recurso ante el usuario con el valor enmascarado y volver a invocar una tool con el
`id_ref` correcto; y que el valor enmascarado por sí solo no permite resolver ni autoriza
ninguna operación.

**Acceptance Scenarios**:

1. **Given** que el agente recibió `{id_ref: acct_anc23, mostrar: "*** **** **** 2123"}`,
   **When** el usuario pide operar sobre "esa cuenta", **Then** el agente invoca la tool con
   `id_ref = acct_anc23` y acompaña el valor enmascarado para la presentación.
2. **Given** solo el valor enmascarado (sin `id_ref`), **When** se intenta usarlo como
   selector, **Then** no permite resolver ni autoriza operación alguna.

---

### Edge Cases

- **Reemisión del mismo valor**: dentro de una conversación, el mismo valor devuelve el
  mismo `id_ref` (idempotencia); en conversaciones distintas, `id_ref` distintos.
- **id_ref inventado o malformado**: se trata igual que uno inexistente → "referencia no
  válida"; nunca un error que confirme el formato interno.
- **Resolución tras expirar**: una referencia aún dentro de sus 15 min pero cuya conversación
  ya expiró por inactividad/tope absoluto deja de resolver; a la inversa, pasados los 15 min
  tampoco resuelve aunque la conversación siga viva (gana la vigencia que venza primero).
- **Valor vacío o excesivamente largo**: se rechaza como solicitud inválida sin tokenizar.
- **Valor enmascarado de un recurso sin dígitos suficientes**: el enmascarado revela a lo
  sumo los últimos dígitos disponibles; si no los hay, no revela ninguno.
- **Caída del almacén (Redis) indisponible**: el servicio responde un error genérico de
  origen; el MCP no filtra detalles técnicos al agente ni expone el valor en claro como
  alternativa.
- **Colisión de `id_ref`**: el servicio garantiza unicidad de la referencia dentro de su
  partición; una colisión aleatoria no debe sobrescribir una relación existente.
- **Intento de resolver un `id_ref` de un tipo de recurso que el MCP no tiene autorizado**:
  se deniega por scope y se audita, sin revelar si el `id_ref` existía.

## Requirements *(mandatory)*

### Functional Requirements

#### Emisión (tokenización)

- **FR-001**: El sistema MUST aceptar un valor sensible (PII genérico) y devolver una
  referencia opaca (`id_ref`) que lo reemplaza, sin que el valor original aparezca en la
  respuesta destinada al agente.
- **FR-002**: El `id_ref` MUST ser **aleatorio y opaco**: no debe ser derivable del valor
  original ni permitir inferirlo, y debe incluir un **prefijo de tipo de recurso** legible
  (p. ej. `acct_` para cuenta) seguido de una parte aleatoria (p. ej. `acct_anc23`).
- **FR-003**: El sistema MUST devolver, junto al `id_ref`, un **valor enmascarado**
  (`mostrar`) apto para presentar al usuario, que revele a lo sumo los últimos dígitos del
  valor (p. ej. `*** **** **** 2123`) y oculte el resto.
- **FR-004**: El valor enmascarado MUST calcularse en el momento de la emisión y **no**
  almacenarse como parte de la relación persistida (el almacén guarda solo lo mínimo:
  `id_ref → valor`).
- **FR-005**: El sistema MUST ser **genérico**: una única operación de emisión y una única
  de resolución capaces de tokenizar cualquier tipo de recurso PII (no limitado a cuentas).
  El **tipo de recurso viaja como dato** de la solicitud y determina el prefijo del `id_ref`.
  Aun siendo genérico, la autorización MUST seguir siendo **por tipo de recurso vía scope**:
  el token de aplicación del MCP solo puede emitir/resolver los tipos que su scope habilita;
  tokenizar o resolver un tipo no autorizado se deniega por scope y se audita (mínimo
  privilegio, Principio X).
- **FR-006**: La emisión MUST ser **idempotente por conversación**: tokenizar el mismo valor
  dos veces en la misma conversación devuelve el mismo `id_ref`.
- **FR-007**: Las operaciones en lote MUST ser **atómicas**: o se emiten todas las
  referencias del lote o ninguna.

#### Resolución

- **FR-008**: El sistema MUST resolver un `id_ref` vigente devolviendo el valor original,
  para uso **interno** del MCP únicamente.
- **FR-009**: El sistema MUST responder de forma **indistinguible** ante `id_ref`
  inexistente, expirado, revocado, de otra conversación, de otro usuario o de otra app
  agéntica: una única respuesta de "referencia no válida" (anti-enumeración). La causa real
  solo se registra en auditoría.
- **FR-010**: El valor resuelto MUST NOT devolverse nunca al agente; es de uso interno del
  componente que resuelve.

#### Vigencia y revocación

- **FR-011**: Cada referencia MUST tener una vigencia **fija de 15 minutos desde su
  emisión** (no deslizante: el uso no la renueva). Independientemente, la conversación impone
  su propio TTL (FR-012). El `id_ref` deja de resolver en cuanto vence **lo que ocurra
  primero**: sus 15 minutos o el TTL de su conversación.
- **FR-012**: Cada conversación MUST tener su propio TTL; al terminar la conversación (cierre
  explícito, inactividad o tope absoluto) todas sus referencias MUST dejar de ser resolubles
  simultáneamente.
- **FR-013**: El sistema MUST ofrecer una operación para **cerrar una conversación** y
  revocar todas sus referencias, **idempotente** (responde con éxito aunque la conversación
  no exista o ya esté cerrada) y sin revelar si existía.
- **FR-014**: Vencida la vigencia (de la referencia o de la conversación, lo que ocurra
  primero), el `id_ref` MUST dejar de resolver.

#### Aislamiento, identidad y autorización

- **FR-015**: El aislamiento por conversación MUST ser **estructural**: toda relación se
  particiona por la terna usuario (`sub`) + app agéntica (`azp`) + conversación
  (`conversacionId`), tomada de un **JWT de usuario firmado**, no de parámetros del body.
- **FR-016**: El contexto de seguridad (identidad del usuario y del componente llamador)
  MUST viajar en tokens firmados (JWT de usuario + token de aplicación), **nunca** aceptarse
  en el body de la solicitud.
- **FR-017**: El servicio MUST autorizar por **scope** del token de aplicación (qué puede
  emitir y resolver un MCP) y **NO** por pertenencia: no comprueba que el recurso sea del
  usuario (la pertenencia se garantiza aguas arriba por el MCP con el JWT, y aguas abajo por
  el sistema que ejecuta la operación).

#### Almacenamiento

- **FR-018**: El sistema MUST persistir la relación `id_ref → valor` (más el índice de
  idempotencia `valor → id_ref`) en un almacén con expiración por TTL. [Supuesto: Redis; ver
  Assumptions.]
- **FR-019**: El sistema MUST guardar **lo mínimo**: no almacena el valor enmascarado, ni
  titular, ni atributos adicionales del recurso.

#### Frontera de confianza y auditoría (constitución)

- **FR-020**: El servicio MUST ser **interno**: accesible solo por red privada desde los MCP
  registrados y **nunca** publicado en el MCP Gateway (Principio X).
- **FR-021**: Toda emisión, resolución, intento denegado y cierre de conversación MUST
  registrarse en auditoría **sin PII**: identidad hasheada (nunca el `sub` en claro), nunca
  el valor original, el `id_ref` ni el valor enmascarado como dato sensible; campos neutros
  de capacidad (Principio XI).
- **FR-022**: Ningún mensaje de error devuelto MUST exponer detalles técnicos del origen
  (trazas internas, nombres de sistemas, el valor, la causa concreta de "referencia no
  válida").

#### Uso por el agente

- **FR-023**: El agente MUST manejar únicamente el par `{id_ref, mostrar}`; el valor
  enmascarado es solo de presentación y el `id_ref` es el único selector resoluble.
- **FR-024**: Cuando el agente invoca una tool sobre un recurso tokenizado, MUST pasar el
  `id_ref` como selector y acompañar el valor enmascarado asociado; la tool MUST NOT usar el
  valor enmascarado para decidir acceso ni tratarlo como prueba de pertenencia (Principios
  IV y V).

#### Integración en tools de cuentas y tarjetas (alcance de este feature)

- **FR-025**: Las tools `consultar_cuentas` y `consultar_tarjetas` MUST devolver en `datos`,
  por cada producto, el par `{id_ref, mostrar}` en lugar del número de cuenta / PAN en claro;
  el número en claro MUST NOT aparecer en la respuesta entregada al agente (cierra SEC-001 y
  SEC-003).
- **FR-026**: Para producir ese par, cada MCP (Cuentas, Tarjetas) MUST tokenizar el valor
  sensible contra el servicio aguas arriba —tras resolver la pertenencia con el JWT— siguiendo
  el orden fijo del handler (validar JWT → consultar core → **tokenizar** → construir
  resumen → auditar → devolver); el resto de campos no sensibles (flags, saldos, moneda) se
  mantienen.
- **FR-027**: La integración MUST ser transparente para el system prompt (Principio I) y para
  la forma de resultado `{estado, mensaje, datos}` (Principio III): no añade estados nuevos ni
  nombra el servicio de tokenización al agente.

### Key Entities *(include if feature involves data)*

- **Referencia opaca (`id_ref`)**: cadena aleatoria con prefijo de tipo de recurso que
  reemplaza a un valor sensible ante el agente. Resoluble solo dentro de su conversación y
  durante su vigencia. Atributos: prefijo de tipo, parte aleatoria, conversación de
  pertenencia, instante de expiración.
- **Valor sensible (PII)**: el dato real que el servicio protege (número de cuenta, PAN,
  referencia, etc.). Solo vive en el almacén interno; nunca se entrega al agente.
- **Valor enmascarado (`mostrar`)**: representación de presentación derivada del valor,
  revela a lo sumo los últimos dígitos. Se calcula al emitir y no se persiste.
- **Conversación**: partición de aislamiento, identificada por la terna
  `sub`+`azp`+`conversacionId`. Tiene TTL propio; agrupa todas las referencias emitidas en
  ella y define su revocación conjunta.
- **Relación persistida**: entrada en el almacén que liga `id_ref → valor` (y el índice
  inverso para idempotencia), con expiración por TTL. Es lo único que se guarda.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: En el flujo con tokenización activa, **el 100 %** de las respuestas que un MCP
  entrega al agente para un recurso sensible contienen un `id_ref` opaco y un valor
  enmascarado, y **0** contienen el valor sensible en claro.
- **SC-002**: Un valor emitido y resuelto dentro de su vigencia se recupera **idéntico** al
  original en el **100 %** de los casos.
- **SC-003**: Un `id_ref` deja de resolver **en cuanto** vence su vigencia (por defecto 15
  minutos) o se cierra su conversación, verificable con un reloj controlado.
- **SC-004**: Las respuestas a `id_ref` inexistente, expirado, de otra conversación, de otro
  usuario o de otra app son **indistinguibles** entre sí (misma respuesta de error),
  comprobado por pruebas que comparan las respuestas.
- **SC-005**: El **100 %** de los registros de auditoría de este servicio están libres de
  PII (no contienen el `sub` en claro, ni el valor original, ni el valor enmascarado como
  dato), verificado por una prueba que inspecciona los campos del log.
- **SC-006**: El servicio **no** aparece como target publicado en el MCP Gateway, verificado
  por una prueba sobre la configuración del gateway.
- **SC-007**: Al integrar este servicio en las tools `consultar_cuentas` y
  `consultar_tarjetas`, las pruebas "objetivo" de **SEC-001** y **SEC-003** (hoy en `xfail`)
  pasan a **XPASS**, forzando el cierre de esas dos brechas. SEC-004 (movimientos) queda fuera
  de alcance y permanece abierta.

## Assumptions

- **Almacén = Redis**, según la descripción del usuario, con expiración nativa por TTL por
  clave y por partición de conversación.
- **Modelo de identidad = el del borrador `tokenizacion.yaml` v0.4.0**: terna
  `sub`+`azp`+`conversacionId` tomada del JWT de usuario firmado (un JWT por conversación);
  token de aplicación por client-credentials para el componente llamador.
- **Enmascarado = revelar los últimos 4 dígitos** cuando existan, ocultando el resto; el
  ejemplo del usuario (`*** **** **** 2123`) se toma como patrón de referencia, no como
  formato rígido universal.
- **El valor enmascarado no es sensible** y puede exponerse al agente y al usuario; aun así
  **no se persiste** en el almacén (se recalcula al emitir).
- **Este feature entrega el servicio y su contrato Y lo integra en las tools de cuentas y
  tarjetas** (ver Clarifications): `consultar_cuentas` y `consultar_tarjetas` pasan a devolver
  `{id_ref, mostrar}` en `datos` y dejan de exponer el número en claro, cerrando **SEC-001** y
  **SEC-003**. La integración en las tools de **movimientos** (y el saneo de glosa de SEC-004)
  queda **fuera de alcance**, para un feature de seguimiento.
- **Gap funcional temporal (conocido y aceptado)**: al dejar `consultar_cuentas`/
  `consultar_tarjetas` de exponer el número en claro, el agente deja de disponer de ese número
  para usarlo como selector `numero` en las tools de movimientos (feature 005). Hasta el
  feature que integre tokenización en movimientos, **seleccionar un producto específico por
  número en movimientos queda indisponible**; consultar movimientos sin selector (periodo por
  defecto) sigue funcionando. Se registrará como nota aditiva en `WARNING.MD` (SEC-004) y no
  justifica reexponer el número en claro ni modificar las tools de movimientos.
- **Alcance excluido**: cifrado en reposo del vault, rotación de claves criptográficas,
  detección de abuso externo (es un servicio interno; el rate limit protege de bucles de un
  MCP, no de un atacante externo) y tokenización de texto libre/glosas (la glosa se sanea,
  no se tokeniza; SEC-004 mantiene su remediación de saneo aparte).
- El borrador `tokenizacion.yaml` v0.4.0 se **refina** en este feature hacia un modelo
  **genérico** (una emisión / una resolución, con el tipo como dato) manteniendo la
  **autorización por tipo vía scope**, y hacia una **vigencia fija de 15 min por referencia**
  combinada con el **TTL de conversación** (gana el menor). Esto supersede los endpoints
  por-tipo del borrador y su modelo de "sin reloj individual, solo vigencia de conversación".

## Dependencies

- JWT de usuario firmado por conversación con los claims `sub`, `azp`, `conversacionId`
  (ya presente en el diseño del proyecto / `shared/seguridad`).
- Authorization server interno que emita tokens de aplicación con scopes para los MCP
  llamadores.
- Almacén Redis accesible por red privada desde los MCP.
- Auditoría transversal sin PII (`shared/auditoria.py`), a ampliar de forma aditiva.
