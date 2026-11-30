# Feature Specification: Consulta de Movimientos (cuentas y tarjetas)

**Feature Branch**: `004-consulta-movimientos`

**Created**: 2026-11-29

**Status**: Publicado

**Input**: User description: "El agente permite consultar los movimientos de tarjeta de creditos y cuentas. Debemos mostrar fecha, hora, glosa, moneda y saldo. por defecto consultar el mes actual, pero puedes consultar meses previos."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar los movimientos de mi cuenta (mes actual) (Priority: P1)

Un cliente autenticado le pide al agente conversacional los movimientos de una de sus cuentas
(por ejemplo "¿qué movimientos tengo este mes?", "muéstrame los últimos movimientos de mi
cuenta"). El agente, usando una única herramienta (tool) de consulta de movimientos de cuenta,
recupera los movimientos del **mes actual** de las cuentas que pertenecen al cliente y responde
con un listado claro: por cada movimiento, fecha, hora, glosa (descripción), moneda, importe
(cargo/abono) y saldo resultante, con un tono amable y servicial.

**Why this priority**: Es la capacidad núcleo de este módulo y la primera que entrega valor por
sí sola: el cliente puede revisar su actividad reciente conversando con el agente. Es el MVP
mínimo viable de la feature.

**Independent Test**: Se puede probar de forma independiente autenticando a un cliente de prueba
con una cuenta de movimientos conocidos en el mes actual y verificando que, ante la petición, el
agente devuelve exactamente esos movimientos con sus campos correctos y un tono amable, sin
mostrar movimientos de cuentas de terceros.

**Acceptance Scenarios**:

1. **Given** un cliente autenticado con una cuenta con movimientos en el mes actual, **When**
   pide ver sus movimientos, **Then** el agente lista cada movimiento con fecha, hora, glosa,
   moneda, importe (cargo/abono con su signo) y saldo resultante, con un tono amable y servicial.
2. **Given** un cliente autenticado con una cuenta **sin** movimientos en el mes actual, **When**
   pide ver sus movimientos, **Then** el agente le informa de forma cortés que no hay movimientos
   en el periodo consultado, en lugar de devolver un error o una lista vacía confusa.
3. **Given** un cliente autenticado con varias cuentas, **When** pide los movimientos de una
   cuenta concreta, **Then** el agente responde con los movimientos de esa cuenta sin mezclarlos
   con los de otras cuentas.
4. **Given** un cliente no autenticado o con sesión expirada, **When** pide ver sus movimientos,
   **Then** el agente no realiza la consulta y pide autenticación con cortesía.

---

### User Story 2 - Consultar los movimientos de mi tarjeta de crédito (mes actual) (Priority: P2)

Un cliente autenticado le pide al agente los movimientos de una de sus tarjetas de crédito
(por ejemplo "¿qué consumos tengo en mi tarjeta este mes?"). El agente, usando una tool dedicada
de consulta de movimientos de tarjeta, recupera los movimientos del **mes actual** de las
tarjetas que pertenecen al cliente y responde con el mismo tipo de listado: por cada movimiento,
fecha, hora, glosa, moneda, importe (cargo/abono) y saldo resultante.

**Why this priority**: Extiende la misma capacidad al segundo producto bancario (tarjetas) y
reutiliza el patrón de la US1. Depende conceptualmente de la consulta de movimientos ya resuelta
para cuentas, por eso es P2; entrega valor propio (ver consumos de tarjeta).

**Independent Test**: Se puede probar autenticando a un cliente de prueba con una tarjeta de
crédito con movimientos conocidos en el mes actual y verificando que el agente devuelve esos
movimientos con sus campos correctos, sin mostrar movimientos de tarjetas de terceros ni
mezclarlos con los de sus cuentas.

**Acceptance Scenarios**:

1. **Given** un cliente autenticado con una tarjeta de crédito con consumos en el mes actual,
   **When** pide ver sus movimientos de tarjeta, **Then** el agente lista cada movimiento con
   fecha, hora, glosa, moneda, importe (cargo/abono) y saldo resultante, con tono amable.
2. **Given** un cliente autenticado con una tarjeta sin movimientos en el mes actual, **When**
   pide ver sus movimientos de tarjeta, **Then** el agente informa de forma cortés que no hay
   movimientos en el periodo.
3. **Given** un cliente con cuentas y tarjetas, **When** pide "mis movimientos de tarjeta",
   **Then** el agente devuelve solo movimientos de tarjeta y no de cuenta, sin confundir ambos
   productos.

---

### User Story 3 - Consultar movimientos de meses previos (Priority: P3)

Un cliente autenticado quiere revisar su actividad de un mes anterior (por ejemplo "muéstrame los
movimientos de octubre", "¿qué gasté el mes pasado en mi tarjeta?"). El agente interpreta el
periodo solicitado y devuelve los movimientos de ese **mes calendario previo**, tanto para
cuentas como para tarjetas, con los mismos campos y tono que en el mes actual.

**Why this priority**: Es un refinamiento muy solicitado sobre la consulta base (US1/US2): poder
mirar hacia atrás. Aporta valor claro pero no es imprescindible para el MVP, por eso es P3.

**Independent Test**: Se puede probar pidiendo explícitamente un mes anterior con movimientos
conocidos y verificando que el agente devuelve los de ese periodo (no los del mes actual) y que,
ante un periodo sin datos o fuera del histórico disponible, lo comunica con cortesía.

**Acceptance Scenarios**:

1. **Given** un cliente autenticado, **When** no indica periodo, **Then** el agente consulta por
   defecto el **mes actual**.
2. **Given** un cliente autenticado, **When** pide un mes calendario previo concreto, **Then** el
   agente devuelve los movimientos de ese periodo y no los del mes actual.
3. **Given** un cliente autenticado, **When** pide un periodo sin movimientos o fuera del
   histórico disponible, **Then** el agente lo comunica de forma cortés sin inventar datos.
4. **Given** un cliente autenticado, **When** pide un periodo ambiguo o inválido (p. ej. "hace un
   tiempo", un mes futuro), **Then** el agente pide una aclaración breve o acota al rango válido,
   con cortesía.

---

### Edge Cases

- **Cliente no autenticado o sesión expirada**: el agente no realiza la consulta y pide (de forma
  amable) autenticación antes de continuar.
- **Periodo sin movimientos**: el agente informa con cortesía que no hay movimientos en el periodo
  consultado, en lugar de un error o una lista vacía confusa.
- **Periodo fuera del histórico disponible** (más antiguo de lo que conserva el origen): el agente
  lo comunica y, si procede, indica el rango disponible, sin inventar datos.
- **Periodo futuro o fecha inválida**: el agente aclara que no puede consultar periodos futuros o
  no válidos y propone un periodo válido.
- **Petición fuera de alcance** (transferencias, pagos, préstamos, o **modificar/anular** un
  movimiento): el agente aclara con cortesía que por ahora solo puede **consultar** información y
  no realiza cambios ni inventa datos.
- **El origen de datos de movimientos no responde o falla**: el agente informa que no pudo obtener
  la información e invita a reintentar, sin exponer detalles técnicos ni datos parciales
  inconsistentes.
- **Petición ambigua sobre el producto** ("mis movimientos", sin decir cuenta o tarjeta): el
  agente interpreta la intención o pide una aclaración breve y cortés (cuenta vs tarjeta).
- **Intento de consultar movimientos de otra persona** (indica otro número, nombre o
  identificador): el agente solo devuelve movimientos de cuentas/tarjetas que pertenecen al
  cliente autenticado y nunca los de terceros.
- **Volumen alto de movimientos en el periodo**: el agente presenta la información de forma legible
  (p. ej. resumen u orden cronológico claro) sin truncar silenciosamente de forma que induzca a
  error.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El agente MUST ofrecer una herramienta (tool) para consultar los **movimientos de
  cuenta** del cliente autenticado de la conversación.
- **FR-002**: El agente MUST ofrecer una herramienta (tool) para consultar los **movimientos de
  tarjeta** del cliente autenticado de la conversación.
- **FR-003**: El agente MUST devolver, por cada movimiento, al menos: **fecha**, **hora**,
  **glosa** (descripción), **moneda**, **importe** del movimiento (cargo/abono, con su signo o
  naturaleza) y **saldo resultante** tras el movimiento.
- **FR-004**: Por defecto (cuando el cliente no indica periodo), el agente MUST consultar los
  movimientos del **mes actual**.
- **FR-005**: El agente MUST permitir consultar los movimientos de un **mes calendario previo**
  indicado por el cliente, devolviendo los de ese periodo y no los del mes actual.
- **FR-006**: El agente MUST interpretar la expresión de periodo del cliente (p. ej. "este mes",
  "el mes pasado", un mes y año concretos) y, si es ambigua o inválida, MUST pedir una aclaración
  breve o acotar al rango válido, sin inventar un periodo.
- **FR-007**: El agente MUST operar únicamente sobre las cuentas y tarjetas que pertenecen al
  cliente autenticado de la conversación, y MUST NOT devolver movimientos de otros clientes; la
  pertenencia se determina por el contexto de seguridad de la conversación, nunca por un
  identificador recibido en el mensaje.
- **FR-008**: El agente MUST exigir que el cliente esté autenticado antes de realizar la consulta;
  si no lo está, MUST solicitar autenticación con cortesía y no consultar.
- **FR-009**: El agente MUST NOT exponer identificadores sensibles en claro (número completo de
  cuenta o de tarjeta, identificador de cliente) ni datos sensibles de la glosa en sus respuestas;
  MUST presentarlos de forma enmascarada o mediante una referencia no sensible. *(Suspendido
  temporalmente en esta iteración; ver brecha de seguridad `SEC-004` registrada en `WARNING.MD`,
  referida en Assumptions.)*
- **FR-010**: Cuando no existan movimientos en el periodo consultado, el agente MUST comunicarlo
  de forma cortés en lugar de devolver una respuesta vacía o un error.
- **FR-011**: Esta feature MUST limitarse a **consulta** (solo lectura); el agente MUST NOT crear,
  modificar, anular ni revertir movimientos, y ante una petición de ese tipo MUST aclarar su
  límite actual.
- **FR-012**: Ante peticiones fuera del alcance actual (transferencias, pagos, préstamos, u
  operaciones sobre movimientos), el agente MUST aclarar su límite actual y MUST NOT inventar
  información.
- **FR-013**: Ante un fallo del origen de datos de movimientos, el agente MUST informar del
  problema de forma comprensible e invitar a reintentar, sin exponer detalles técnicos ni datos
  parciales.
- **FR-014**: El sistema MUST registrar cada consulta de movimientos de forma auditable (quién
  consultó, qué producto y periodo, y en qué conversación) sin incluir datos sensibles en claro
  en el registro.
- **FR-015**: El agente MUST acceder a los datos de movimientos únicamente a través del MCP
  Gateway (frontera de confianza), nunca de forma directa al origen de datos.
- **FR-016**: El agente MUST mantener un tono amable y servicial en todas sus respuestas,
  incluidas las de error, las de periodo sin datos y las fuera de alcance.

### Key Entities *(include if feature involves data)*

- **Cliente**: persona autenticada que conversa con el agente; dueña de una o más cuentas y
  tarjetas. Se identifica por el contexto de seguridad de la conversación, no por datos escritos
  en el mensaje.
- **Movimiento**: hecho económico registrado en una cuenta o tarjeta del cliente. Atributos
  relevantes para esta feature: **fecha**, **hora**, **glosa** (descripción), **moneda**,
  **importe** (cargo/abono, con signo o naturaleza) y **saldo resultante** tras el movimiento.
  Pertenece a un producto (cuenta o tarjeta) y ocurre dentro de un periodo (mes calendario).
- **Periodo de consulta**: mes calendario sobre el que se piden movimientos; por defecto el mes
  actual, con opción a meses previos dentro del histórico disponible.
- **Cuenta / Tarjeta**: productos bancarios del cliente a los que están asociados los
  movimientos; se identifican de forma no sensible ante el cliente.
- **Conversación**: sesión entre el cliente y el agente que acota la vigencia del contexto de
  seguridad y de las referencias a datos sensibles.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un cliente autenticado puede obtener los movimientos del mes actual de una cuenta o
  tarjeta en una sola petición, sin pasos manuales adicionales.
- **SC-002**: En el 100% de las consultas, los movimientos devueltos pertenecen a cuentas o
  tarjetas del cliente autenticado y no aparece ningún movimiento de terceros.
- **SC-003**: En el 100% de los movimientos devueltos, el agente informa correctamente fecha,
  hora, glosa, moneda, importe y saldo resultante respecto al origen de datos.
- **SC-004**: En el 100% de las consultas sin periodo indicado, el agente consulta el mes actual;
  y cuando se indica un mes previo válido, devuelve ese periodo y no el mes actual.
- **SC-005**: El 100% de las peticiones que piden **modificar** o crear movimientos reciben una
  respuesta que aclara que la operación está fuera de alcance y no realiza ningún cambio.
- **SC-006**: El 100% de las peticiones de periodo sin datos o fuera del histórico disponible
  reciben una respuesta cortés que lo comunica sin inventar datos.
- **SC-007**: El 100% de las consultas de movimientos quedan registradas de forma auditable sin
  datos sensibles en claro en el registro.
- **SC-008**: Al menos el 90% de los clientes de prueba califican el tono de las respuestas como
  amable y servicial en una evaluación cualitativa.

## Assumptions

- **Brecha de seguridad aceptada (datos en claro) — `SEC-004`**: Por decisión explícita del
  usuario, esta iteración **no integra tokenización/enmascaramiento**; el origen devuelve los
  movimientos **en claro**, incluidos la **glosa** y la referencia a la cuenta/tarjeta, que llegan
  así al contexto del LLM. Esto suspende temporalmente FR-009 y el Principio II de la constitución.
  Es la misma clase de brecha que **SEC-001** (cuentas) y **SEC-003** (tarjetas), ahora para
  movimientos, con el agravante de que la glosa puede revelar comercio, lugar y hábitos de gasto.
  Esta brecha se registrará en `WARNING.MD` con el ID estable **`SEC-004`** durante la fase de
  planificación, y su uso queda restringido a **datos y entorno de prueba**
  (`MANUBANK_CORE_FAKE=true`). Su remediación se aborda junto con el cierre de SEC-001/SEC-003 al
  integrar el servicio de tokenización.
- **Una capacidad = una tool + un cliente MCP dedicado**: los movimientos de cuenta se consultan
  vía el MCP de Cuentas y los de tarjeta vía el MCP de Tarjetas (cada uno ya publicado como target
  del MCP Gateway). Esta feature añade la capacidad de movimientos sobre esos MCP existentes; no
  crea un MCP nuevo.
- **Campos del movimiento**: además de los cinco campos listados por el usuario (fecha, hora,
  glosa, moneda, saldo), cada movimiento incluye el **importe** del propio movimiento
  (cargo/abono); el "saldo" se interpreta como el **saldo resultante** tras el movimiento. Decisión
  tomada en la fase de especificación para que el listado sea un extracto comprensible.
- **Periodo**: la unidad de consulta es el **mes calendario**; una consulta devuelve un mes. Por
  defecto el mes actual; se puede pedir cualquier mes previo que conserve el origen de datos. El
  alcance del histórico disponible lo define el origen (en pruebas, un doble en memoria con un
  rango acotado de meses). No se consultan periodos futuros.
- **Pertenencia y contexto de seguridad** ya resueltos fuera de esta feature: se reutiliza el
  contexto de seguridad firmado existente (terna `sub`/`azp`/`conversacionId`) de cuentas y
  tarjetas; esta feature lo consume, no lo implementa. El MCP correspondiente habla con el core con
  el JWT del usuario (pertenencia aguas arriba).
- **Auditoría neutra de capacidad**: se reutiliza la auditoría estructurada sin PII existente
  (`num_items`, `Resultado`), extendiéndola si hace falta para reflejar el producto y el periodo
  consultados, sin duplicarla por módulo.
- El origen de datos de movimientos (core bancario o API equivalente) existe y es accesible para
  obtener los movimientos del cliente por producto y periodo; su construcción no forma parte de
  esta feature (en pruebas se usa un doble en memoria).
- El alcance de esta entrega es solo **consulta** de movimientos de cuentas y tarjetas; crear,
  modificar o anular movimientos, así como transferencias y pagos, quedan fuera de alcance.
- El idioma de interacción por defecto es español.
