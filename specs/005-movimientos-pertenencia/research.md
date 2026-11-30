# Research: Selección de producto y validación de pertenencia en movimientos

**Feature**: 005-movimientos-pertenencia | **Date**: 2026-11-29

Fase 0. Resuelve las decisiones técnicas y documenta el análisis de amenazas que exige el
Principio I. No quedan marcadores NEEDS CLARIFICATION: las dos decisiones de alcance de la spec se
resolvieron con defectos razonables y documentados (selector `numero` **opcional** con
compatibilidad con `004`; respuesta **indistinguible** entre "ajeno" e "inexistente").

## Decisiones

### D1 — Pertenencia validada AGUAS ARRIBA con el JWT (no confiar en el número recibido)

- **Decision**: Cuando llega `numero`, el handler del MCP resuelve los productos del usuario con el
  JWT (`core.cuentas_del_usuario(...)` / `core.tarjetas_del_usuario(...)`, que ya filtran por `sub`)
  y comprueba que el `numero` pertenece a ese conjunto **antes** de devolver movimientos. La
  pertenencia nunca se deriva del número del mensaje.
- **Rationale**: Es la materialización literal del Principio III ("la pertenencia MUST garantizarse
  en los MCP: aguas arriba, obteniendo los datos del core con el JWT del usuario"). El número es un
  **selector**; la autoridad sobre "de quién es el recurso" es siempre el `sub` del JWT. Además,
  separa limpiamente el caso `no_pertenece` (no está entre los productos del usuario) del caso
  `sin_movimientos` (sí es suyo, pero sin actividad en el periodo), lo que la spec exige distinguir
  (FR-004 vs FR-006).
- **Alternatives considered**: (a) **Filtrar los movimientos del `sub` por el número** y, si queda
  vacío, responder `sin_movimientos` — rechazado: no distingue "no es tuyo" de "es tuyo pero sin
  actividad" (colapsaría ambos y abriría una fuga sutil: un número ajeno se vería igual que uno
  propio sin movimientos, pero el requisito pide un estado explícito de pertenencia y auditarlo). (b)
  Consultar el core directamente por el número recibido — rechazado: viola el Principio III (filtrar
  por un identificador del mensaje en vez de por el `sub`).

### D2 — Nuevo resultado `no_pertenece`, indistinguible de "inexistente" (anti-enumeración)

- **Decision**: Añadir el resultado `no_pertenece`. Un número que **no está entre los productos del
  usuario** —da igual si pertenece a otra persona o si no existe en el banco— produce **el mismo**
  resultado observable `no_pertenece`, sin ningún atributo del recurso. El agente lo redacta como
  "no encuentro esa cuenta/tarjeta asociada a ti".
- **Rationale**: Prevenir **enumeración** de cuentas/tarjetas (amenaza TP2). Si "ajeno" e
  "inexistente" dieran respuestas distintas, un atacante con un JWT válido podría sondear números y
  deducir cuáles existen o de quién son. Colapsar ambos en un único estado contiene la exposición
  (Principio I: ante la duda, prevalece la contención).
- **Alternatives considered**: Distinguir "no existe" de "no es tuyo" con mensajes diferentes —
  rechazado: habilita enumeración y filtra existencia/titularidad. Devolver siempre
  `sin_movimientos` para ocultar todo — rechazado: pierde la señal de auditoría del intento y
  confunde a un cliente legítimo que se equivocó de número.

### D3 — Selector `numero` OPCIONAL; supersede INV-AMV5 de `004`

- **Decision**: Las tools aceptan `numero: str | None` (opcional). Con `numero` ⇒ consulta acotada a
  ese producto + validación de pertenencia. Sin `numero` ⇒ comportamiento de `004` (todos los
  productos propios). Esto **supersede** la invariante INV-AMV5 de `004` ("la tool no expone
  parámetros de número de cuenta/tarjeta") y actualiza el contrato de la tool de `004`.
- **Rationale**: El requisito del usuario es, literalmente, que "ambas reciben el número de cuenta o
  número de tarjeta". Opcional (en vez de obligatorio) evita regresión del flujo "¿mis movimientos
  este mes?" de `004` y es la interpretación más aditiva. INV-AMV5 era un control contra TM2
  (que un identificador del mensaje alterara el conjunto consultado); se reemplaza por un control
  **más fuerte y explícito** (D1): ahora sí entra un selector, pero la pertenencia se valida y el
  número no es autorización.
- **Alternatives considered**: `numero` obligatorio — rechazado por regresión y porque la spec lo
  dejó como asunción opcional revisable. Mantener INV-AMV5 — incompatible con el requisito.

### D4 — Normalización del número (espacios/guiones), sin coincidencias parciales

- **Decision**: La comparación de pertenencia normaliza ambos lados quitando espacios y guiones
  (`"4111 1111 1111 1234"` ≡ `"4111-1111-1111-1234"`), mediante un helper reutilizable
  `src/shared/identificadores.py::normalizar_numero`. **No** hay coincidencias parciales (no
  "últimos 4 dígitos"): se exige el número completo normalizado.
- **Rationale**: Tolerar el formato que el cliente teclea mejora la UX sin ampliar la superficie de
  ataque. Prohibir coincidencias parciales evita una vía de **enumeración por fuzzing** (sondear por
  prefijos/sufijos) y mantiene el emparejamiento determinista. El helper vive en `shared/` porque lo
  usan cuentas y tarjetas y lo reutilizarán futuros módulos.
- **Alternatives considered**: Coincidencia por últimos 4 dígitos — fuera de alcance (spec) y abre
  enumeración. Comparación estricta carácter a carácter — rechazada: frágil ante el formateo humano.

### D5 — Pasar `numero` al core para acotar movimientos (defensa en profundidad)

- **Decision**: Tras validar la pertenencia, el handler pasa `numero` a
  `core.movimientos_de_cuenta/tarjeta(..., numero=...)` para que el origen devuelva **solo** los
  movimientos de ese producto. El core sigue filtrando por `sub` del JWT (no se relaja ese filtro).
- **Rationale**: Dos capas independientes (Principio III, defensa en profundidad): la pertenencia se
  valida en el handler y, además, el origen solo entrega movimientos del `sub` acotados al número.
  Mantiene el filtrado donde están los datos (coherente con el filtro `tipo` ya existente).
- **Alternatives considered**: Filtrar por número en el handler tras traer todos los movimientos del
  `sub` — válido, pero duplica lógica de filtrado y entrega al handler datos que no necesita; se
  prefiere acotar en el origen (igual que `tipo`).

### D6 — Gobernanza: no se abre SEC nuevo; nota aditiva a SEC-004

- **Decision**: Esta feature **no abre** una brecha numerada nueva. (a) La relajación de INV-AMV5
  (aceptar un selector) queda **mitigada** por el control de pertenencia (D1), de modo que no resta
  exposición de datos de terceros. (b) El único dato sensible en juego (el número en claro, ahora
  también como **entrada** del LLM) ya está cubierto por **SEC-004**; se le añade una **nota
  aditiva**. El Constitution Gate II sigue en FAIL **heredado** por SEC-004, misma situación aceptada
  que **SEC-GATE-001**.
- **Rationale**: WARNING.MD registra brechas aceptadas y suspensiones de principios; aquí no queda
  exposición nueva aceptada (la de terceros se cierra con el control). Registrar lo que sí cambia
  (número como input) como nota en SEC-004 es fiel y evita inflar el registro.
- **Alternatives considered**: Abrir `SEC-005` por "número como entrada del LLM" — rechazado: es el
  mismo dato de SEC-004, no una brecha distinta; se documenta como nota.

### D7 — Auditoría: ampliar `Resultado` con `no_pertenece` (aditivo)

- **Decision**: Añadir `"no_pertenece"` al `Literal Resultado` de `shared/auditoria.py`. El intento
  denegado se audita sin PII (sin el número), igual que el resto de caminos. Los sitios de llamada de
  001/003/004 no cambian.
- **Rationale**: FR-009 exige auditar el intento denegado por pertenencia de forma distinguible en el
  log, sin filtrar el número. Ampliar el Literal es retro-compatible (igual que la ampliación de
  `004`).

## Threat Model (Principio I)

Amenazas específicas de esta feature (TP*), además de las heredadas de `004` (TM*):

- **TP1 — IDOR / BOLA (acceso a recurso de terceros)**: un usuario con JWT válido indica el número de
  una cuenta/tarjeta de **otra persona** para ver sus movimientos. **Control**: validación de
  pertenencia aguas arriba con el JWT (D1); el número ajeno ⇒ `no_pertenece`, sin datos. Es la
  amenaza central que la feature cierra.
- **TP2 — Enumeración de cuentas/tarjetas**: sondeo de números para inferir existencia o
  titularidad. **Control**: respuesta `no_pertenece` **indistinguible** entre ajeno e inexistente
  (D2); sin coincidencias parciales (D4); se audita el intento (D7). *Fuera de alcance*: límites de
  tasa / bloqueo por intentos repetidos (anotado como mejora futura).
- **TP3 — Prompt injection que manipula el selector**: contenido no confiable (glosa de `004`, TM9, o
  el propio mensaje) induce al LLM a pasar un `numero` distinto. **Control**: aunque el LLM pase un
  número ajeno, la pertenencia lo bloquea (el número no es autorización, D1/D3); el daño se limita a
  `no_pertenece`.
- **TP4 — Confusión selector ↔ identidad/propiedad**: tratar el número recibido como prueba de que el
  recurso es del usuario. **Control**: la identidad proviene solo del JWT (`sub`); el número es
  selector (Principio III, D1).
- **TP5 — Número como entrada del LLM (exposición)**: el número de producto entra al contexto del LLM
  también como **argumento** (no solo en la salida). **Control/Estado**: mismo dato ya cubierto por
  **SEC-004** (en claro, solo entorno de prueba); nota aditiva en WARNING.MD (D6). Se cerrará con la
  tokenización.

**Heredadas vigentes**: TM9 (glosa como vector de inyección almacenado — tratar siempre como dato),
SEC-004 (datos de movimientos en claro) y SEC-002 (tramo gateway→MCP por aislamiento de red).

## Resumen de impacto en invariantes de `004`

- **INV-AMV5** (tool sin parámetros de número) → **SUPERSEDIDA** por `005` (se acepta `numero` como
  selector), reemplazada por el control de pertenencia (contratos de `005`).
- **INV-AMV2 / INV-MMV2** (todo movimiento devuelto pertenece al `sub`) → **VIGENTES y reforzadas**
  por la validación de pertenencia explícita.
- Resto de invariantes de `004` (periodo, solo lectura, auditoría sin PII, SEC-004) → **sin cambios**.
