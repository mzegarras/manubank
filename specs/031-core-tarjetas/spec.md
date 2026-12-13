# Feature Specification: Core de Tarjetas (microservicio real) + el MCP de tarjetas lo consume por HTTP

**Feature Branch**: `031-core-tarjetas`

**Created**: 2026-12-12

**Status**: Implementando

**Input**: User description: "Crear el core de tarjetas y el mcp de tarjetas lo invoque por http y eliminar las llamadas fake del mcp"

## Resumen

Hoy el "core de tarjetas" no existe como servicio: vive solo como un cliente dentro del MCP de
tarjetas (`CoreTarjetasFake` en memoria con datos de demo, y `CoreTarjetasHttp` apuntando a una
dirección que nadie sirve). En ejecución, el MCP de tarjetas sigue sirviendo **datos de demostración
en memoria** (`MANUBANK_CORE_FAKE: "true"` en el `docker-compose`), a diferencia del MCP de cuentas que
ya consume su core real (`021`/`023`).

Esta feature cierra ese hueco —anotado explícitamente como trabajo futuro en `023`— replicando para
tarjetas lo que `021` hizo para cuentas: crea el **core de tarjetas real** como **microservicio
independiente**, con su propio almacenamiento durable, dueño de **toda la lógica de negocio de tarjetas**
(pertenencia por titular, filtros por tipo, acotación por tarjeta propia, periodo de movimientos). El
MCP de tarjetas pasa a ser un **orquestador puro**: tokeniza, sanea, audita y adapta al contrato del
agente, pero **no decide nada de negocio** y **no guarda datos**.

Además, siguiendo `023`, el producto en ejecución DEBE usar **siempre** el core real como fuente de
verdad de tarjetas y movimientos; el core en memoria queda **confinado a la suite de pruebas** (doble
offline) y **ninguna ruta de ejecución del producto** debe instanciarlo ("eliminar las llamadas fake
del MCP").

El core debe ser un **reemplazo directo** del simulado actual a nivel de **operaciones**: mismos
recursos, parámetros y formas de respuesta que el cliente HTTP del MCP ya consume hoy
(`GET /tarjetas`, `GET /tarjetas/movimientos`). Activar el core real **no** debe tocar los handlers del
MCP, los schemas de las tools ni el agente. La única excepción admisible es el **transporte de
credencial** del cliente del core (ver Assumptions).

A diferencia del core de cuentas, el de tarjetas es **de solo lectura**: tarjetas no tiene operaciones
con efecto (no hay pagos/reservas en este módulo), por lo que el core no expone ciclo de vida de pago,
captura ni idempotencia de escritura.

## Clarifications

### Session 2026-12-12

- Q: ¿Cómo debe autenticar el core de tarjetas la petición que le llega del MCP de tarjetas? → A:
  **Token delegado OBO audience-bound (Principio X puro), ahora**. El MCP canjea un token delegado
  `aud=manubank-core-tarjetas` con scope por capacidad y cadena de actor (`act`); el core lo verifica
  como resource server (firma, emisor, audiencia propia, vigencia y scope) **antes** de la lógica,
  fail-closed. Implica un cliente Keycloak `manubank-core-tarjetas` nuevo y un canje encadenado
  MCP→core (reutilizando `shared/seguridad/token_exchange.py` de `018`). NO se queda en el modo
  relajado SEC-017 del core de cuentas.
- Q: ¿En qué red privada debe vivir el core de tarjetas (y por tanto qué alcanza el MCP de tarjetas)? →
  A: **Reusar la red existente `manubank-core`**. El core de tarjetas se une a `manubank-core` (donde ya
  viven `core-cuentas` y `mcp-cuentas`); el MCP de tarjetas se multi-homa a esa red para alcanzarlo. Se
  acepta como tradeoff que el MCP de tarjetas gane alcance de red a `core-cuentas` (menos redes, acople
  entre módulos); el aislamiento efectivo lo sostiene la verificación OBO por-audiencia del core (un
  token para `manubank-core-tarjetas` no sirve en `manubank-core-cuentas`).
- Q: ¿Cómo se garantiza que ninguna ruta de producto instancie el core fake de tarjetas (FR-018)? → A:
  **Quitar el fake del arranque del MCP**: el server del MCP de tarjetas construye **solo** el cliente
  HTTP del core real; el doble en memoria (`CoreTarjetasFake`) se mueve/confina a la suite de pruebas y
  se **inyecta explícitamente**. No hay rama `Fake() if core_fake else Http()` en el camino del
  producto; la bandera global `MANUBANK_CORE_FAKE` deja de seleccionar el fake para tarjetas en ejecución.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consultar mis tarjetas desde el core real (Priority: P1)

Como cliente autenticado, quiero ver mis tarjetas con sus datos de control (tipo, marca, moneda,
estado y los flags de compras por internet / en el extranjero), para conocer su situación. La
información proviene del **core de tarjetas real** (microservicio con almacenamiento durable), no de un
conjunto de datos de demostración en memoria. El core resuelve mi identidad a partir de la credencial
que presenta el MCP y devuelve **solo** mis tarjetas, nunca las de otro titular.

**Why this priority**: Es el caso de uso más simple y la base del módulo: establece el servicio, el
almacenamiento, la resolución de identidad, el filtrado por titular y la frontera de red. Entregado
solo, ya reemplaza la lectura de tarjetas del core simulado y es un MVP demostrable de punta a punta
que, por sí mismo, hace que el agente deje de mostrar datos de demo como si fueran reales.

**Independent Test**: Sembrar el almacenamiento con un titular que tiene dos tarjetas (una con flags
internet=ON/extranjero=OFF, otra con un flag no informado) y otro titular sin tarjetas; consultar con
la credencial de cada uno y verificar que cada cliente ve exactamente sus tarjetas (y el que no tiene,
un resultado vacío explícito), que los flags conservan su **tri-estado** (habilitado / deshabilitado /
no disponible) y que ningún dato de demo que solo existía en memoria aparece. Apagar el core y repetir:
el cliente recibe un error de origen genérico, nunca datos fabricados.

**Acceptance Scenarios**:

1. **Given** un titular con dos tarjetas (crédito y débito), **When** consulta sus tarjetas, **Then**
   recibe ambas con tipo, marca, moneda, estado y los flags de control, y ninguna tarjeta ajena.
2. **Given** una tarjeta cuyo origen **no informa** un flag de control, **When** se consulta, **Then**
   ese flag se preserva como "no disponible" (no se asume un valor por defecto).
3. **Given** un titular sin tarjetas, **When** consulta, **Then** recibe un resultado vacío explícito
   (no un error).
4. **Given** un titular que filtra por tipo de tarjeta, **When** consulta, **Then** recibe solo las
   tarjetas de ese tipo.
5. **Given** una petición sin credencial válida (ausente, expirada o con firma inválida), **When** llega
   al core, **Then** se rechaza sin acceder a los datos.
6. **Given** el core real **caído o inaccesible**, **When** el cliente consulta sus tarjetas, **Then** el
   MCP responde con un error de origen genérico y **no** cae a datos de demostración.

---

### User Story 2 - Consultar los movimientos de una tarjeta desde el core real (Priority: P2)

Como cliente autenticado, quiero ver los consumos/abonos de mis tarjetas en un mes determinado, para
revisar mi actividad. El core devuelve, por movimiento, fecha/hora, glosa, moneda, importe con signo
(negativo = consumo, positivo = abono/pago), saldo resultante e identificador de transacción cuando
exista; acotable por tipo de tarjeta y por una tarjeta **propia** concreta.

**Why this priority**: Es la segunda capacidad de lectura y completa el panorama de consulta de
tarjetas. Reutiliza la misma base (identidad, pertenencia, almacenamiento) que US1 pero aporta valor
independiente.

**Independent Test**: Sembrar movimientos de un titular en un mes (incluyendo dos consumos duplicados en
todo salvo su identificador de transacción) y dejar otro mes vacío; consultar cada mes y verificar que
se devuelven los del periodo pedido con su signo y saldo, que los duplicados son distinguibles por su
identificador, y que un mes sin movimientos devuelve vacío explícito. Acotar con el número de una
tarjeta ajena y verificar que no se exponen sus movimientos.

**Acceptance Scenarios**:

1. **Given** una tarjeta con movimientos en el mes consultado, **When** se piden los movimientos de ese
   mes, **Then** se devuelven todos los del periodo con fecha/hora, glosa, moneda, importe con signo,
   saldo resultante e identificador de transacción cuando exista.
2. **Given** un mes sin movimientos, **When** se consulta, **Then** se devuelve un resultado vacío
   explícito (no un error).
3. **Given** dos consumos duplicados (misma glosa, importe y tarjeta, minutos de diferencia) con distinto
   identificador de transacción, **When** se consultan, **Then** se devuelven como dos movimientos
   distinguibles.
4. **Given** un número de tarjeta que **no pertenece** al titular (ajeno o inexistente), **When** se usa
   para acotar la consulta, **Then** no se exponen movimientos de esa tarjeta y la respuesta es
   indistinguible entre "ajena" e "inexistente".

---

### User Story 3 - Las pruebas siguen corriendo offline con el doble (Priority: P3)

Como equipo, ejecutamos la suite de pruebas (unidad, contrato, evals estructurales) sin red ni servicios
externos. Las pruebas usan el **doble en memoria** del core de tarjetas como antes; ese doble queda
disponible **solo** para este fin y **ninguna ruta de ejecución del producto** lo instancia.

**Why this priority**: Pasar al core real por defecto no debe romper la disciplina del proyecto de
pruebas deterministas y offline. Es condición para que la feature sea mantenible, pero es secundaria al
valor para el cliente de US1/US2.

**Independent Test**: Ejecutar la suite completa en una máquina sin red y sin servicios levantados;
verificar que pasa en verde, que las pruebas inyectan el doble explícitamente y que ninguna intenta
alcanzar el core real por red. Inspeccionar el arranque del MCP y confirmar que no hay rama que
construya el doble en el camino del producto.

**Acceptance Scenarios**:

1. **Given** una máquina sin red ni servicios, **When** se ejecuta la suite de pruebas, **Then** pasa en
   verde usando el doble en memoria inyectado explícitamente.
2. **Given** el código de arranque del MCP de tarjetas, **When** se inspecciona, **Then** no existe
   ninguna ruta de ejecución del producto que instancie el doble en memoria.

---

### User Story 4 - Verificación viva de punta a punta (Priority: P4)

Como operador, quiero levantar el stack y confirmar, con una prueba repetible, que la ruta completa
agente → gateway → MCP de tarjetas → core de tarjetas real sirve datos del almacenamiento durable, y que
el efecto de una modificación en el core se refleja tras un reinicio.

**Why this priority**: Cierra el gap de verificación "viva" (igual que `023` hizo para cuentas). Da
confianza de despliegue, pero depende de US1/US2 ya implementadas.

**Independent Test**: Seguir un quickstart que levante el stack, ejecute una consulta de tarjetas y de
movimientos contra el core real, y verifique que los datos provienen del almacenamiento durable;
modificar un dato directamente en el almacenamiento, reiniciar y reconsultar para confirmar que el
cambio persiste y se refleja.

**Acceptance Scenarios**:

1. **Given** el stack levantado con el core real poblado, **When** se ejecuta el quickstart de
   verificación, **Then** tarjetas y movimientos se resuelven contra el core real y el resultado es
   observable en su almacenamiento durable.
2. **Given** un dato modificado en el almacenamiento durable del core, **When** se reinicia el stack y se
   vuelve a consultar, **Then** el cambio persiste y se refleja (confirma que la fuente es el core, no
   memoria).

---

### Edge Cases

- **Credencial inválida**: ausente, ilegible, con firma inválida, expirada o con audiencia/alcance
  incorrectos ⇒ rechazo fail-closed **antes** de tocar el almacenamiento o ejecutar lógica.
- **Pertenencia cruzada**: una tarjeta ajena y una inexistente producen la **misma** respuesta
  (indistinguibles) al acotar movimientos, para no permitir enumeración de tarjetas.
- **Flag de control no informado**: un flag de compras por internet / extranjero que el origen no
  reporta se preserva como "no disponible"; nunca se asume `habilitado` ni `deshabilitado` por defecto.
- **Periodo sin datos**: un mes sin movimientos devuelve vacío explícito, no un error.
- **Consumos duplicados**: dos cargos iguales en comercio/importe/tarjeta con distinto identificador de
  transacción se devuelven como movimientos distinguibles.
- **Core / almacenamiento no disponible o mal configurado** (modo real pedido sin dirección del core): el
  MCP devuelve un error de origen genérico, o el servicio falla al arrancar de forma clara (fail-closed);
  en **ningún** caso cae a datos de demostración.
- **Reinicio del servicio**: tras un reinicio, las tarjetas y movimientos persistidos siguen disponibles
  (almacenamiento durable); la siembra no se repite si el almacenamiento ya tiene datos.

## Requirements *(mandatory)*

### Functional Requirements

**Identidad y autorización**

- **FR-001**: El core de tarjetas DEBE verificar, como **resource server**, un **token de usuario
  delegado** (OBO / token-exchange, RFC 8693) **audience-bound** a sí mismo (`aud=manubank-core-tarjetas`),
  con el **scope** de la capacidad invocada y la **cadena de actor** (`act`) que preserva al usuario
  (`sub`). La identidad del cliente se resuelve de ese token (no de un parámetro de negocio) y el core
  sirve **únicamente** las tarjetas y movimientos cuyo titular coincide con ese `sub`. La pertenencia
  NUNCA se determina por un número de tarjeta recibido en el mensaje (Principio IV).
- **FR-002**: El core DEBE rechazar **fail-closed** —sin acceder al almacenamiento ni ejecutar lógica—
  todo token ausente, ilegible, con firma inválida, expirado, con **audiencia ajena** (emitido para otro
  servicio, prohibido el *passthrough*) o con **scope insuficiente** para la capacidad invocada.
- **FR-003**: La **pertenencia** se valida en el core por el titular. Una tarjeta ajena y una inexistente
  DEBEN producir la **misma** respuesta (indistinguibles) al acotar una consulta, sin revelar cuál es el
  caso.

**Consulta de tarjetas (US1)**

- **FR-004**: El core DEBE devolver, por cada tarjeta del cliente, su número de tarjeta, tipo, marca,
  moneda, estado y los **flags de control de uso** (compras por internet, compras en el extranjero); y
  DEBE permitir filtrar por tipo de tarjeta.
- **FR-005**: Los flags de control DEBEN preservar su **tri-estado**: habilitado, deshabilitado o **no
  disponible** cuando el origen no informa el valor; el core **no** asume un valor por defecto.
- **FR-006**: Un cliente sin tarjetas DEBE obtener un **resultado vacío explícito**, no un error.

**Consulta de movimientos de tarjeta (US2)**

- **FR-007**: El core DEBE devolver los movimientos de las tarjetas del cliente para un **mes calendario**
  (año + mes); cada movimiento incluye fecha/hora, glosa, moneda, **importe con signo** (negativo =
  consumo, positivo = abono/pago), saldo resultante e identificador de transacción cuando exista.
- **FR-008**: La consulta de movimientos DEBE poder acotarse por tipo de tarjeta y por el número de una
  tarjeta **ya validada como propia**; un número ajeno o inexistente no expone movimientos (misma
  respuesta, FR-003).
- **FR-009**: Un periodo sin movimientos DEBE devolver un **resultado vacío explícito**.

**Persistencia y datos**

- **FR-010**: Las tarjetas de los clientes y sus movimientos DEBEN **persistir** en el almacenamiento
  propio del core de forma **durable entre reinicios** (los datos sobreviven al reinicio del servicio).
- **FR-011**: El core DEBE **sembrar** datos de clientes de prueba equivalentes a los que usa hoy el core
  simulado del MCP de tarjetas (p. ej. un titular con una tarjeta de crédito y una de débito con flags
  variados, un titular sin tarjetas y un tercer titular para probar pertenencia cruzada, con sus
  movimientos incluidos los consumos duplicados), **solo si el almacenamiento está vacío**, de modo que
  los escenarios de demo y quickstart existan al primer arranque sin sobrescribir datos ya persistidos.

**Frontera de confianza y arquitectura**

- **FR-012**: **Toda** la lógica de negocio de tarjetas (resolución de pertenencia, filtros por tipo,
  acotación por tarjeta propia, selección de periodo de movimientos) DEBE residir en el **core**. El MCP
  de tarjetas **NO DEBE** contener reglas de negocio ni almacenar datos; solo orquesta (tokeniza, sanea
  la glosa, audita, adapta al contrato del agente).
- **FR-013**: El core de tarjetas es un **servicio interno**: **NO DEBE** publicarse al agente a través
  del Gateway (no es target del Gateway) y solo DEBE ser accesible por **red privada** desde el MCP de
  tarjetas, sin puerto de host (Principio X). Vive en la red existente **`manubank-core`** (junto a
  `core-cuentas` y `mcp-cuentas`), a la que el MCP de tarjetas se multi-homa; el aislamiento entre
  módulos lo sostiene la verificación OBO por-audiencia del core (FR-001), no una red separada.
- **FR-014**: El core DEBE ser **compatible con el contrato de operaciones de lectura que el cliente HTTP
  del MCP de tarjetas ya consume** (recursos, parámetros y formas de respuesta: consultar tarjetas y
  consultar movimientos). Activar el core real **NO DEBE** requerir cambios en los handlers del MCP, los
  schemas de las tools, el system prompt ni la configuración del Gateway. **Única excepción admisible**:
  el **transporte de credencial** del cliente del core (`CoreTarjetasHttp`), que se eleva de reenviar el
  JWT de usuario crudo a adjuntar el **token delegado OBO** (FR-001) obtenido por canje encadenado
  MCP→core; ese cambio queda confinado al cliente/cableado del core, no a la lógica de negocio del MCP.
- **FR-015**: El core de tarjetas es de **solo lectura**: **NO** expone operaciones con efecto (pagos,
  reservas, captura) ni ciclo de vida/idempotencia de escritura; esas capacidades no existen en el módulo
  de tarjetas.

**Modo de datos del MCP (eliminar fake del producto, US1/US3)**

- **FR-016**: En ejecución (fuera de la suite de pruebas), el MCP de tarjetas DEBE resolver tarjetas y
  movimientos **exclusivamente** contra el core de tarjetas real; NUNCA DEBE servir datos en memoria / de
  demostración.
- **FR-017**: El **valor por defecto** del producto DEBE ser "core real", de modo que cualquier ejecución
  real (local o en contenedores) use el core sin configuración adicional; el uso del doble en memoria
  DEBE requerir una opción explícita confinada a pruebas.
- **FR-018**: El doble en memoria del core de tarjetas DEBE quedar confinado a la suite de pruebas
  automatizadas; **NO DEBE** existir ninguna ruta de ejecución del producto que lo instancie. El arranque
  del MCP de tarjetas DEBE construir **solo** el cliente HTTP del core real; el doble (`CoreTarjetasFake`)
  se mueve/confina a pruebas y se **inyecta explícitamente**, de modo que **no** queda una rama
  `Fake() if core_fake else Http()` en el camino del producto (esto realiza el "eliminar las llamadas
  fake del MCP" de la petición, de forma verificable por inspección del arranque).
- **FR-019**: Si el core real no responde o está mal configurado, el MCP DEBE devolver un error de origen
  genérico (o fallar al arrancar de forma fail-closed según el caso), y en ningún caso DEBE caer a datos
  fake.

**No regresión de controles previos y auditoría (Principios VI, VII, XI)**

- **FR-020**: La feature **NO DEBE** exponer datos sensibles nuevos hacia el LLM ni hacia la auditoría: el
  resumen de tarjetas sigue **tokenizado/enmascarado** (sin número en claro, `id_ref` + valor
  enmascarado, `008`/`010`) y la glosa de movimientos sigue **saneada** en el borde del MCP (`016`); la
  auditoría sigue **sin PII** (identidad hasheada, sin número de tarjeta ni glosa ni montos en claro).
- **FR-021**: El core DEBE emitir un registro de auditoría estructurado de cada operación de lectura **sin
  PII** (identidad hasheada, sin número de tarjeta, glosa ni montos en claro); un intento denegado se
  audita sin revelar el dato que lo motivó.

### Key Entities *(include if feature involves data)*

- **Cliente/Titular**: dueño de tarjetas, identificado por el `sub` de su credencial. No se almacena PII
  más allá de lo necesario para asociar tarjetas al titular.
- **Tarjeta**: pertenece a un cliente; atributos: número de tarjeta, tipo (crédito/débito), marca, moneda,
  estado y flags de control de uso (compras por internet, compras en el extranjero) con **tri-estado**
  (habilitado / deshabilitado / no disponible).
- **Movimiento de tarjeta**: asociado a una tarjeta; atributos: fecha/hora, glosa, moneda, importe con
  signo, saldo resultante e identificador de transacción (cuando exista).
- **Core de tarjetas (servicio real)**: microservicio interno con almacenamiento durable, única fuente de
  verdad de datos y lógica de negocio de tarjetas.
- **Doble en memoria del core**: implementación de prueba del mismo contrato, usada **solo** por la suite
  de pruebas.
- **Modo de datos del MCP**: selector de configuración (real por defecto / doble solo en pruebas) que
  determina de dónde obtiene el MCP de tarjetas sus datos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: En las pruebas de pertenencia, un cliente recibe **exactamente** sus tarjetas y movimientos
  y **0** recursos ajenos (sin fugas de datos de terceros).
- **SC-002**: Con el sistema levantado, el **100%** de las consultas de tarjetas/movimientos de un cliente
  provienen del almacenamiento durable del core (verificable: un dato sembrado/modificado en el core se
  refleja; un dato que solo existía en el conjunto demo en memoria ya **no** aparece).
- **SC-003**: Hay **0** rutas de ejecución del producto que instancien el doble en memoria del core
  (verificable por inspección del código de arranque del MCP de tarjetas).
- **SC-004**: Con el core caído, el **100%** de las consultas devuelven error de origen y **0** devuelven
  datos de demostración.
- **SC-005**: Activar/consolidar el core real requiere **0** cambios en los schemas de las tools, el
  system prompt o la configuración del Gateway.
- **SC-006**: El **95%** de las consultas de tarjetas y movimientos devuelve resultado en **menos de 1
  segundo** con el almacenamiento sembrado de demo.
- **SC-007**: Un reinicio del stack conserva el **100%** de las tarjetas/movimientos persistidos
  (durabilidad reverificada) y la siembra no se repite si ya hay datos.
- **SC-008**: La suite de pruebas completa pasa con **0** dependencias de red y **0** servicios externos
  levantados, inyectando el doble en memoria de forma explícita.

## Assumptions

- **Stack solicitado / espejo de `021`**: el core de tarjetas se implementa como microservicio **FastAPI**
  con almacenamiento **SQLite durable** (volumen persistente), **espejo estructural de `src/core_cuentas/`**
  (server perezoso + verificador de identidad + fail-closed de arranque + siembra solo-si-vacío). El
  detalle de implementación (esquema, estructura de carpetas, puerto concreto) se define en el
  `/speckit-plan`. El entorno ya reserva `MANUBANK_CORE_TARJETAS_URL` (hoy por defecto `:9001`) para este
  servicio.
- **Contrato preexistente (drop-in)**: el core adopta el contrato de **lectura** que el cliente
  `CoreTarjetasHttp` del MCP ya consume hoy: `GET /tarjetas` (parámetro opcional `tipo`) y
  `GET /tarjetas/movimientos` (parámetros `anio`, `mes`, `tipo` opcional, `numero` opcional), para ser un
  **reemplazo directo** de `CoreTarjetasFake` a nivel de operaciones.
- **Solo lectura**: tarjetas no tiene capacidades con efecto (no hay pagos/reservas en este módulo), por
  lo que el core **no** implementa registrar/capturar/cancelar ni idempotencia de escritura (a diferencia
  de `020`/`021` para cuentas).
- **Credencial MCP→core (OBO completo, resuelto)**: el tramo MCP→core de tarjetas usa **token delegado
  OBO** `aud=manubank-core-tarjetas` con scope por capacidad y cadena de actor (`act`) (FR-001), que el
  core verifica como resource server. Implica un **cliente Keycloak `manubank-core-tarjetas` nuevo** (con
  su audiencia + scopes por capacidad, p. ej. `core:tarjetas:leer` / `core:tarjetas:movimientos:leer`) y
  un **canje encadenado MCP→core** reutilizando `shared/seguridad/token_exchange.py` de `018`. El
  **transporte de credencial** del cliente `CoreTarjetasHttp` es la única pieza del MCP que cambia
  (FR-014). A diferencia del core de cuentas en el demo (`023`/SEC-017, modo relajado), este tramo **no**
  se deja relajado. Si montar en vivo la cascada de audiencias por-cliente resulta costoso, el plan puede
  dejar el canje **fake en el demo** (como el canje MCP→vault de `018`) registrando la salvedad en
  `WARNING.MD`; el diseño verificable sigue siendo OBO.
- **Datos semilla**: el almacenamiento se siembra con titulares equivalentes a los del core fake actual de
  tarjetas (un titular con tarjeta de crédito y débito con flags variados —incluido un flag "no
  disponible"—, un titular sin tarjetas, y un tercer titular para pertenencia cruzada), con sus
  movimientos (incluidos los consumos duplicados con identificador de transacción propio), de modo que el
  quickstart, los evals de comportamiento y las demos sigan funcionando.
- **Validación de periodo**: la traducción de lenguaje natural a año/mes y el rechazo de periodos
  futuros/inválidos siguen siendo responsabilidad del MCP/agente (`004`); el core opera sobre un año+mes
  ya resueltos y devuelve vacío si no hay datos.
- **Paginación y saneo en el MCP**: el recorte a los 10 más recientes (`007`) y el saneo determinista de
  la glosa (`016`) siguen ocurriendo **en el borde del MCP** (Principio VII), no en el core; el core
  devuelve los movimientos del periodo en claro para uso interno del MCP.
- **Aislamiento de pruebas**: aunque el almacenamiento es durable en ejecución (FR-010), las pruebas usan
  un almacenamiento temporal/efímero por caso e inyectan el doble en memoria directamente, para no
  depender de estado previo ni de red (independiente del valor por defecto del producto).
- **Alcance limitado a tarjetas**: la feature no toca el MCP de cuentas ni el de reclamos; el MCP de
  reclamos sigue con su core en memoria (su core real es trabajo futuro, como señala `023`).
- **`MANUBANK_CORE_FAKE` deja de seleccionar el fake de tarjetas en producto**: el arranque del MCP de
  tarjetas construye **solo** el cliente HTTP real (FR-018); el doble se inyecta explícitamente en
  pruebas. La bandera global se conserva por compatibilidad, pero el camino del producto de tarjetas no
  ramifica a fake. El `docker-compose` de `mcp-tarjetas` se cablea al servicio `core-tarjetas` (red
  `manubank-core`).

## Dependencies

- **MCP de tarjetas** (`src/mcp_tarjetas/`): consumidor del core vía `CoreTarjetasHttp`; su contrato de
  lectura es la referencia de compatibilidad (FR-014). No debe modificarse para activar el core real
  (salvo el transporte de credencial del cliente).
- **Core de cuentas** (`src/core_cuentas/`, `021`): referencia estructural a replicar (FastAPI + SQLite
  durable + verificador + fail-closed + siembra solo-si-vacío).
- **`023`** (el MCP de cuentas usa el core real, sin datos fake en ejecución): patrón a replicar para
  "core real por defecto" + "fake confinado a pruebas".
- **Tokenización/enmascarado** (`008`/`010`) y **saneo de glosa** (`016`): se conservan en el borde del
  MCP de tarjetas; la feature no los relaja (FR-020).
- **Keycloak / verificación de identidad + OBO** (`017`/`018`): emisor y firmante del token delegado que
  el core verifica contra el JWKS. Requiere un **cliente `manubank-core-tarjetas` nuevo** (audiencia +
  scopes por capacidad) y el **canje encadenado MCP→core** (patrón `shared/seguridad/token_exchange.py`
  de `018`). Keycloak ya está multi-homeado en `manubank-core`.
- **Red privada `manubank-core`** (existente, `021`): el core de tarjetas se une a esta red (junto a
  `core-cuentas`, `mcp-cuentas` y el JWKS de Keycloak) y **no** se expone por el Gateway (FR-013); el MCP
  de tarjetas se multi-homa a ella para alcanzarlo.
- **Constitución** (`.specify/memory/constitution.md`): Principios III, IV, VI, VII, X y XI aplican al
  core y al MCP de tarjetas.
