# Feature Specification: Masked configurable por regex y contrato en inglés

**Feature Branch**: `010-masked-regex-config`

**Created**: 2026-11-30

**Status**: Publicado

**Input**: User description: "en lugar de \"tipo\" sera \"type\" y \"valor\", \"mostrar\" por \"masked\" ademas en un yaml del servicio de tokenizacion vamos agregar una configuracion para decir como se debe generar el masked \"**** ***** ***** 1232\", usa regex y configuralo en un property por cada tipo."

## Clarifications

### Session 2026-11-30

- Q: ¿El renombrado a `masked` aplica también al campo que ve el agente/LLM (hoy `mostrar`), o solo al contrato del vault? → A: De punta a punta — `masked` también en la capa del agente (`ResumenCuenta`/`ResumenTarjeta`, descripciones de tools y evals), nombre en inglés en toda la cadena.
- Q: ¿El documento OpenAPI `tokenizacion.yaml` entra en alcance para el renombrado? → A: No. SC-004 aplica al contrato **efectivo** (modelos/JSON reales) y al campo del agente; el borrador OpenAPI queda fuera de alcance (ya divergente) y se anota como deuda conocida.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Definir el formato del enmascarado por tipo de producto (Priority: P1)

Quien opera ManuBank necesita controlar **cómo se ve** el valor enmascarado (`masked`) que
termina mostrándose en la conversación, y que ese formato dependa del tipo de producto: una
tarjeta debe verse como `**** ***** ***** 1232`, una cuenta como `*** 8012`, etc. Hoy ese
formato está fijado en el código; esta historia lo mueve a una configuración declarativa donde
cada tipo de recurso tiene su propia regla de enmascarado expresada con una expresión regular.

**Why this priority**: Es el núcleo de la petición y el que entrega valor nuevo. Permite ajustar
la presentación por producto (y añadir productos futuros) sin tocar código, y hace explícita y
auditable la política de enmascarado, coherente con el objetivo de seguridad del proyecto.

**Independent Test**: Editar la regla de un tipo en la configuración, reiniciar el servicio y
verificar que el `masked` emitido para ese tipo adopta el nuevo formato, sin cambios de código y
sin afectar a los demás tipos.

**Acceptance Scenarios**:

1. **Given** una regla para `tarjeta` que produce el formato agrupado, **When** se tokeniza un
   valor de tarjeta terminado en `1232`, **Then** el `masked` resultante es
   `**** ***** ***** 1232`.
2. **Given** una regla para `cuenta` distinta de la de tarjeta, **When** se tokeniza una cuenta
   terminada en `8012`, **Then** el `masked` es `*** 8012` (cada tipo con su propio formato, sin
   mezclarse).
3. **Given** un tipo de recurso sin regla propia en la configuración, **When** se tokeniza un
   valor de ese tipo, **Then** se aplica la regla por defecto y se obtiene un `masked` válido.
4. **Given** una regla modificada en la configuración, **When** se reinicia el servicio, **Then**
   el nuevo formato surte efecto sin que se haya tocado el código.

---

### User Story 2 - Nomenclatura en inglés de punta a punta (Priority: P2)

Quien integra o mantiene el sistema necesita una nomenclatura coherente: los campos pasan a
llamarse `type` (antes `tipo`), `value` (antes `valor`) y `masked` (antes `mostrar`), **tanto en
el contrato del servicio de tokenización como en el campo que ve el agente** (los resúmenes de
cuenta y tarjeta, las descripciones de las tools y los evals). El valor enmascarado se llama
`masked` en toda la cadena, de punta a punta.

**Why this priority**: Aporta consistencia y claridad; cambia la etiqueta visible en la capa del
agente (de `mostrar` a `masked`) pero no el comportamiento observable para el usuario final.
Depende de que el enmascarado (P1) siga funcionando.

**Independent Test**: Emitir y resolver referencias usando el contrato con los nombres nuevos y
consultar cuentas/tarjetas desde el agente; comprobar que el flujo completo funciona y que no
quedan referencias a los nombres antiguos (`tipo`/`valor`/`mostrar`) en ninguna de las dos capas.

**Acceptance Scenarios**:

1. **Given** una solicitud de emisión con ítems `{type, value}`, **When** se procesa, **Then** la
   respuesta devuelve por ítem `{id_ref, masked}`.
2. **Given** una solicitud de resolución con `type`, **When** se resuelve una referencia válida,
   **Then** la respuesta trae el `value` real (solo para uso interno, nunca al agente).
3. **Given** una consulta de cuentas o tarjetas desde el agente, **When** se devuelve el resumen,
   **Then** cada producto expone el valor enmascarado bajo el campo `masked` (no `mostrar`).

---

### Edge Cases

- **Regla que revelaría de más**: una regla mal escrita que dejara ver más de los últimos 4
  caracteres del valor original NO debe aplicarse; el sistema degrada a una representación segura
  que no revela nada (fail-closed) y lo deja registrado.
- **Regla que no aplica al valor**: si el patrón no casa con el valor (p. ej. valor más corto de
  lo esperado), el resultado no debe filtrar el valor completo; se recurre a la representación
  segura.
- **Tipo sin regla**: se usa la regla por defecto.
- **Configuración ausente o malformada al arrancar**: el servicio NO debe quedarse sin
  enmascarado ni exponer valores; arranca con reglas seguras por defecto y registra la anomalía.
- **Valor más corto que el cap de revelado**: un valor de 1–4 caracteres no puede enmascararse
  más de lo que mide; no se considera violación.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El contrato del servicio de tokenización MUST usar `type` (antes `tipo`), `value`
  (antes `valor`) y `masked` (antes `mostrar`) en las solicitudes y respuestas de emisión y
  resolución.
- **FR-001b**: El campo que la capa del agente expone al LLM MUST llamarse `masked` (antes
  `mostrar`) en los resúmenes de cuenta y tarjeta, sus descripciones de tool y los evals; el
  renombrado es de punta a punta (sin quedar `mostrar` en ninguna capa).
- **FR-002**: El `masked` MUST derivarse del valor aplicando una regla de enmascarado tomada de
  una **configuración declarativa** (archivo del servicio), no de reglas fijas en el código.
- **FR-003**: La configuración MUST permitir **una regla por tipo de recurso** (una propiedad por
  tipo: `cuenta`, `tarjeta`, `cliente`, …), y una regla **por defecto** para tipos sin regla
  propia.
- **FR-004**: Cada regla MUST expresarse mediante **expresión regular**, de forma que la salida
  pueda reproducir formatos como `**** ***** ***** 1232` revelando solo la parte final del valor.
- **FR-005**: El `masked` MUST revelar **a lo sumo los últimos 4 caracteres** del valor original,
  **independientemente** de lo que diga la configuración (invariante de seguridad, tope duro).
- **FR-006**: Si una regla configurada revelara de más, o no aplicara al valor, el sistema MUST
  degradar a una representación segura que no revela nada (fail-closed) y registrar el hecho.
- **FR-007**: El `value` real NUNCA se devuelve al agente/LLM; se mantiene como dato de uso
  interno del MCP (invariante previa, sin cambios).
- **FR-008**: Cambiar el formato de enmascarado de un tipo, o añadir un tipo nuevo con su formato,
  MUST ser posible **editando solo la configuración**, sin cambios de código.
- **FR-009**: Al arrancar, el servicio MUST cargar la configuración; si el archivo falta o es
  inválido (total o parcialmente), MUST caer a reglas seguras por defecto en vez de quedarse sin
  enmascarado.
- **FR-010**: La configuración y el enmascarado MUST ser **deterministas**: el mismo valor y la
  misma regla producen siempre el mismo `masked`.
- **FR-011**: Ni la configuración ni el `masked` resultante deben registrarse de forma que
  expongan PII; la auditoría sigue sin valores en claro.

### Key Entities *(include if feature involves data)*

- **Regla de enmascarado (por tipo)**: define cómo se transforma un valor en su representación
  enmascarada. Atributos: el tipo al que aplica, la expresión regular que identifica la parte
  revelada y la forma de componer la salida (relleno de máscara + parte revelada). Existe una
  entrada especial **por defecto** para tipos sin regla propia.
- **Ítem del contrato de tokenización**: en emisión lleva `type` y `value` (entrada) y devuelve
  `id_ref` (referencia opaca) + `masked` (representación segura); en resolución devuelve `value`
  (uso interno). Los nombres de estos campos son los definidos por FR-001.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un operador puede cambiar el formato del `masked` de un tipo editando **solo** el
  archivo de configuración; el cambio surte efecto tras reiniciar, con **cero** cambios de código.
- **SC-002**: El **100%** de los valores enmascarados revela como máximo 4 caracteres del valor
  original, incluso con configuraciones arbitrarias o mal escritas.
- **SC-003**: Añadir un tipo de recurso nuevo con su propio formato de máscara se hace sin tocar
  código (solo configuración).
- **SC-004**: La nomenclatura `type`/`value`/`masked` es consistente de punta a punta: **cero**
  ocurrencias de los nombres antiguos (`tipo`/`valor`/`mostrar`) en el **contrato efectivo** (los
  modelos y el JSON real de emisión/resolución) **ni** en el campo que la capa del agente expone al
  LLM. El documento OpenAPI `tokenizacion.yaml` queda fuera de este criterio (ver Asunciones).
- **SC-005**: Tras un arranque con configuración ausente o malformada, el servicio sigue emitiendo
  valores enmascarados seguros (ninguna emisión expone el valor completo).

## Assumptions

- El renombrado `type`/`value`/`masked` aplica **de punta a punta**: al contrato del servicio de
  tokenización (emisión/resolución) y al campo `masked` que la capa del agente expone al LLM
  (resúmenes de cuenta/tarjeta, descripciones de tools y evals). Es una excepción deliberada a la
  disciplina de "código en español" para estos nombres de campo; la nomenclatura interna restante
  del código puede conservarse en español (el mapeo fino se concreta en `/speckit-plan`).
- La "configuración en un YAML del servicio de tokenización" se materializa en un **archivo de
  configuración propio del servicio** (nuevo), independiente del documento de contrato OpenAPI
  existente, que ya está desalineado con la implementación.
- El tope de revelado es **los últimos 4 caracteres**, consistente con la invariante de
  enmascarado ya vigente del servicio ([008]).
- La regla se expresa como **sustitución por expresión regular** (un patrón que captura la parte
  revelada y una plantilla que compone la salida), suficiente para reproducir el ejemplo
  `**** ***** ***** 1232` y otros formatos por tipo.
- Esta feature **no** reabre el enmascarado de movimientos (SEC-004 sigue su propio curso); se
  limita al contrato y al `masked` del vault y sus consumidores actuales (cuentas y tarjetas).
- El documento OpenAPI `tokenizacion.yaml` queda **fuera de alcance**: ya está desalineado con la
  implementación real (usa `token` y rutas por-recurso en vez de `id_ref` y `/v1/tokens`), así que
  realinearlo es deuda ajena a esta feature. Se deja anotado como gap conocido para una futura.
- Los valores se normalizan (sin espacios ni guiones) antes de aplicar la regla, igual que hoy.
