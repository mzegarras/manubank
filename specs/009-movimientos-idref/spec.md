# Feature Specification: Selector de movimientos por referencia opaca (`id_ref`)

**Feature Branch**: `009-movimientos-idref`

**Created**: 2026-11-29

**Status**: Publicado

**Input**: User description: "en la tools de movimientos debe recibir el id_ref, invocar al api de tokenizacion para resolver y luego retornar el valor en claro finalmente llamar al api."

## Contexto del proyecto *(no normativo, orienta el alcance)*

La feature `008-tokenizacion-pii` cerró SEC-001/SEC-003: `consultar_cuentas` y `consultar_tarjetas`
ya devuelven al agente una **referencia opaca** (`id_ref`) + un número **enmascarado** (`mostrar`),
no el número en claro. Como efecto colateral quedó un **gap funcional temporal**: las tools de
movimientos (features `005`/`007`) esperaban un `numero` de producto **en claro** como selector, que
el agente ya **no** posee. Resultado: seleccionar un producto concreto para ver sus movimientos
quedó indisponible tras 008.

Este feature cierra ese gap: las tools de movimientos aceptan el **`id_ref`** como selector; el MCP
lo **resuelve** contra el servicio de tokenización (interno) para obtener el valor real, valida la
pertenencia y consulta el core con ese valor. El valor real es de uso **interno** del MCP; nunca se
devuelve al agente.

Nota de frontera (Principio X): el servicio de tokenización es **interno** y solo alcanzable por los
MCP, **no** por el agente. Por eso la resolución del `id_ref` ocurre **en el MCP** (en su handler),
no en la tool del lado del agente; la tool solo transporta el `id_ref` al MCP.

## Clarifications

### Session 2026-11-29

- Q: ¿A qué estado mapea un `id_ref` que no resuelve (inexistente/ajeno/otro tipo/expirado)? → A:
  **Reutilizar `no_pertenece`** (indistinguible, sin estado nuevo); se ajusta su mensaje para invitar
  a volver a consultar los productos, cubriendo también el caso de referencia expirada.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ver movimientos de "esa cuenta/tarjeta" usando su referencia (Priority: P1)

Tras pedir sus cuentas o tarjetas, el cliente ve un listado donde cada producto aparece con su número
**enmascarado** (p. ej. "*** 1234"). Cuando pide "los movimientos de esa cuenta", el agente invoca la
tool de movimientos pasando el **`id_ref`** de ese producto (la referencia opaca que recibió antes).
El MCP **resuelve** el `id_ref` a su número real (uso interno), comprueba que pertenece al cliente y
devuelve los movimientos de ese producto. El cliente obtiene justo lo que pidió, sin que el número
real pase nunca por el agente.

**Why this priority**: Restaura la capacidad de acotar movimientos a un producto concreto —que 008
dejó indisponible— manteniendo la PII fuera del agente. Es el núcleo del feature.

**Independent Test**: Emitir un `id_ref` para una cuenta del cliente (vía la consulta de cuentas) y
luego pedir movimientos con ese `id_ref`; verificar que se devuelven solo los movimientos de esa
cuenta y que el número real no aparece como entrada ni se registra.

**Acceptance Scenarios**:

1. **Given** que el agente tiene un `id_ref` de una cuenta del cliente (de una consulta previa en la
   misma conversación), **When** pide movimientos indicando ese `id_ref`, **Then** el MCP resuelve el
   `id_ref` al número real, valida la pertenencia y devuelve los movimientos de esa cuenta.
2. **Given** el mismo flujo para tarjetas, **When** se indica el `id_ref` de una tarjeta, **Then** se
   devuelven los movimientos de esa tarjeta.
3. **Given** que no se indica ningún `id_ref`, **When** se piden movimientos, **Then** se devuelven
   los de todos los productos del cliente en el periodo (comportamiento sin selector, sin cambios).

---

### User Story 2 - Referencia que no resuelve: respuesta indistinguible (Priority: P1)

Si el `id_ref` indicado no se puede resolver —porque es inexistente, de otra conversación/cliente, o
**ya expiró** (las referencias viven 15 min)— el MCP responde de forma **indistinguible** entre esos
casos, sin revelar la causa, y sin consultar el core. El agente puede ofrecer volver a consultar los
productos para obtener referencias frescas.

**Why this priority**: Evita abrir una vía de enumeración (sondear referencias para distinguir
válidas de ajenas) y mantiene la coherencia con el diseño anti-enumeración del servicio de
tokenización y de la pertenencia de 005.

**Independent Test**: Pedir movimientos con un `id_ref` inventado, con uno de otra conversación y con
uno expirado; verificar que las tres respuestas son **iguales** (mismo estado y mensaje) y que no se
consulta el core.

**Acceptance Scenarios**:

1. **Given** un `id_ref` inexistente o malformado, **When** se piden movimientos, **Then** la
   respuesta es la misma que para un producto ajeno (indistinguible), sin detalles de la causa.
2. **Given** un `id_ref` emitido en **otra** conversación, **When** se intenta usar aquí, **Then** no
   resuelve y la respuesta es indistinguible.
3. **Given** un `id_ref` cuya referencia **expiró** (pasados los 15 min), **When** se usa, **Then** no
   resuelve y la respuesta es indistinguible; el mensaje no afirma que el producto no exista.

---

### User Story 3 - La identidad sigue sin ser parametrizable (Priority: P2)

El `id_ref` es un **selector**, nunca identidad ni prueba de propiedad. Aunque se resuelva a un
número real, la pertenencia se comprueba **aguas arriba** (el número resuelto debe estar entre los
productos del `sub` del JWT). Un `id_ref` que resolviera a un número que no es del cliente (caso que
el aislamiento por conversación ya evita) se trata igual que "no pertenece".

**Why this priority**: Defensa en profundidad: ni el `id_ref` ni el número resuelto se aceptan como
prueba de propiedad; la identidad viene del JWT (Principios IV y V).

**Independent Test**: Verificar que, incluso con un `id_ref` resoluble, si el número resuelto no está
entre los productos del `sub`, la respuesta es "no pertenece" (indistinguible) y el core no se
consulta para ese producto.

**Acceptance Scenarios**:

1. **Given** un `id_ref` que resuelve a un número que no figura entre los productos del cliente,
   **When** se piden sus movimientos, **Then** la respuesta es indistinguible de "no pertenece" y no
   se consultan movimientos de ese producto.

---

### Edge Cases

- **`id_ref` ausente**: sin selector, se devuelven los movimientos de todos los productos del cliente
  en el periodo (comportamiento previo intacto).
- **`id_ref` de otro tipo de producto**: un `id_ref` de tarjeta usado en la tool de movimientos de
  cuenta (o viceversa) no resuelve para ese tipo ⇒ respuesta indistinguible (no se revela el motivo).
- **Servicio de tokenización no disponible**: el MCP responde una falla de origen genérica, sin
  exponer detalles técnicos ni el `id_ref`.
- **Referencia expirada entre dos turnos**: una referencia válida en el turno anterior puede haber
  expirado; el resultado es indistinguible y el agente puede re-consultar para refrescar.
- **Periodo inválido/futuro**: se resuelve igual que hoy (periodo inválido) con independencia del
  `id_ref`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Las tools de movimientos (de cuenta y de tarjeta) MUST aceptar un selector **opcional**
  `id_ref`: la referencia opaca de un producto obtenida en una consulta previa de cuentas/tarjetas.
  Este selector **reemplaza** al `numero` en claro de `005` (ver Assumptions / supersesión).
- **FR-002**: Cuando se indica `id_ref`, el **MCP** (no la tool del agente) MUST **resolver** el
  `id_ref` a su valor real contra el servicio de tokenización interno, antes de consultar el core.
- **FR-003**: El valor resuelto MUST usarse solo de forma **interna** en el MCP (validar pertenencia y
  acotar la consulta al core); el paso de resolución **no** debe añadir el número a la salida (p. ej.
  no se devuelve el valor resuelto como campo propio). Nota: la **salida de movimientos** sigue
  exponiendo la referencia del producto en claro por **SEC-004** (fuera de alcance de este feature);
  la resolución no añade exposición nueva respecto a ese estado previo.
- **FR-004**: La resolución MUST estar acotada a la **conversación**: solo resuelve un `id_ref`
  emitido en la misma conversación (misma terna `sub`+`azp`+`conversacionId`). Un `id_ref` de otra
  conversación no resuelve.
- **FR-005**: Un `id_ref` que **no resuelve** (inexistente, de otra conversación/cliente, de otro
  tipo de producto, o **expirado**) MUST producir una respuesta **indistinguible** entre todos esos
  casos, sin consultar el core y sin revelar la causa, mapeándose al estado **`no_pertenece`** ya
  existente (sin estados nuevos, Principio III). El mensaje de `no_pertenece` se ajusta para invitar a
  **volver a consultar** los productos (así cubre también el caso de referencia expirada sin afirmar
  que el producto no exista), sin distinguir la causa.
- **FR-006**: Tras resolver, el MCP MUST validar la **pertenencia aguas arriba** (el número resuelto
  debe estar entre los productos del `sub` del JWT) antes de consultar movimientos; si no pertenece,
  respuesta indistinguible de la de FR-005 (defensa en profundidad, Principios IV/V).
- **FR-007**: La auditoría MUST seguir **sin PII**: nunca registra el `id_ref`, el número resuelto ni
  la glosa; mantiene `operacion`, `num_items` y `periodo` (YYYY-MM). El intento con `id_ref` que no
  resuelve se audita sin el `id_ref`.
- **FR-008**: La integración MUST ser transparente para el system prompt (Principio I) y mantener la
  forma `{estado, mensaje, datos}` (Principio III); **no introduce estados nuevos** (reutiliza
  `no_pertenece`, FR-005).
- **FR-009**: Sin `id_ref`, el comportamiento MUST ser el actual (movimientos de todos los productos
  del cliente en el periodo, con paginación y confirmación de periodo de `007`).
- **FR-010**: La falla del servicio de tokenización (no disponible) MUST mapearse a una falla de
  origen genérica, sin exponer detalles técnicos ni el `id_ref`.

### Key Entities *(include if feature involves data)*

- **Selector `id_ref`**: referencia opaca de un producto que el agente obtuvo en una consulta previa.
  Es un selector de conveniencia, nunca identidad ni prueba de propiedad.
- **Valor resuelto**: el número real del producto obtenido al resolver el `id_ref`; vive solo dentro
  del MCP, se usa para pertenencia y consulta, y nunca se expone al agente.
- **Conversación**: acota qué `id_ref` son resolubles (misma terna `sub`+`azp`+`conversacionId`).
- **Pertenencia**: membresía del número resuelto entre los productos del `sub` (del JWT), verificada
  aguas arriba.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El agente puede obtener los movimientos de un producto concreto usando **solo** el
  `id_ref` de una consulta previa, sin manejar en ningún momento el número en claro (el gap temporal
  de 008 queda cerrado).
- **SC-002**: El **100 %** de las respuestas ante un `id_ref` inexistente, de otra conversación o
  expirado son **indistinguibles** entre sí (mismo estado y mensaje), verificado por pruebas que
  comparan las respuestas.
- **SC-003**: El **100 %** de los registros de auditoría de estas operaciones están libres del
  `id_ref` y del número resuelto, verificado por inspección de los campos del log.
- **SC-004**: El paso de resolución **no añade** exposición nueva del número: el resultado no incorpora
  un campo con el valor resuelto por encima de lo que la salida de movimientos ya expone bajo SEC-004.
- **SC-005**: Sin selector, los resultados son idénticos a los de `007` (ninguna regresión en el flujo
  sin `id_ref`).

## Assumptions

- **Supersede el selector `numero` de `005`**: las tools de movimientos dejan de aceptar un número en
  claro y pasan a aceptar un `id_ref`. El número en claro ya no está disponible para el agente tras
  008, por lo que mantener `numero` no tendría sentido.
- **La resolución ocurre en el MCP, no en el agente** (Principio X): el servicio de tokenización es
  interno y solo alcanzable por los MCP. La frase "en las tools" de la petición se materializa como
  "en el MCP que sirve esas tools".
- **Alcance = solo el selector (entrada)**: este feature resuelve el `id_ref` del **selector** para
  consultar. **No** tokeniza la **salida** de movimientos (la referencia del producto y la **glosa**
  siguen en claro) ni sanea la glosa; por tanto **SEC-004 permanece abierta** y su cierre completo es
  un feature de seguimiento.
- **Pertenencia defensiva**: aunque resolver un `id_ref` dentro de la conversación ya implica que el
  valor es del cliente (se tokenizó de su propia lista de productos), se mantiene la validación de
  pertenencia aguas arriba de `005` como defensa en profundidad.
- **Scope de resolución**: el MCP requiere el permiso de **resolver** del tipo correspondiente en el
  servicio de tokenización; en entorno de prueba no se verifica (hereda **SEC-005**).
- **Reloj de 15 min**: las referencias expiran a los 15 min (feature 008); un `id_ref` viejo puede no
  resolver aunque la conversación siga viva.

## Dependencies

- `008-tokenizacion-pii`: servicio de tokenización (con operación de **resolución**), cliente
  transversal y emisión de `id_ref` en las consultas de cuentas/tarjetas.
- `005-movimientos-pertenencia`: validación de pertenencia aguas arriba (se mantiene, con el número
  ya resuelto).
- `007-movimientos-paginacion`: paginación y confirmación de periodo (intactas).
