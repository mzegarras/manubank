# Research — Paginación y confirmación de periodo en movimientos (`007`)

Decisiones de diseño del delta sobre `004`/`005`. Formato: Decisión · Razón · Alternativas.

## D1 — El recorte "10 más recientes" se resuelve en el MCP, no en el modelo

**Decisión**: el handler del MCP ordena los movimientos del periodo por **fecha/hora descendente**
con **orden estable** y recorta la página `[desde, desde+TAMANO_PAGINA)`; devuelve además el `total`
del periodo y `hay_mas`. El modelo recibe ya solo la página.

**Razón**: Principio VII (normalización determinista en la tool, no en el modelo) y FR-003: lo
determinista no puede depender de una interpretación probabilística. Recortar en el MCP además
**reduce** qué cruza el Gateway hacia el agente (defensa en profundidad frente a SEC-004).

**Alternativas**: (a) devolver todos y que el modelo muestre 10 — rechazada: el modelo decidiría el
recorte (viola VII/FR-003) y toda la lista entraría al contexto del LLM; (b) recortar en la tool del
agente (`a_resultado`) — viable pero deja cruzar todos los movimientos por el Gateway; se prefiere el
MCP por exposición mínima.

## D2 — Continuación por desplazamiento `desde` (stateless)

**Decisión**: la continuación ("ver el resto") se implementa con un parámetro **`desde`** (entero,
por defecto 0) que la tool acepta y reenvía al MCP; la página devuelta es `[desde, desde+10)`. No se
guarda estado de paginación fuera de la conversación.

**Razón**: stateless, determinista y testeable; encaja con la cadena existente sin introducir
sesiones de paginación ni cursores persistentes. El agente, al pedir el cliente "el resto", vuelve a
llamar con `desde` = nº ya mostrado.

**Alternativas**: cursor/token opaco persistente — rechazada por complejidad y estado innecesario
para el alcance; `pagina` 1-based — equivalente, se elige offset por ser más directo de componer.

## D3 — Orden por recencia estable (determinismo del empate)

**Decisión**: `sorted(movimientos, key=lambda m: m.fecha_hora, reverse=True)`; el sort de Python es
**estable**, de modo que ante igual `fecha_hora` se conserva el orden del origen. Para el mismo
periodo/producto la página es idéntica entre llamadas (INV-MPG1).

**Razón**: "más recientes" debe ser inequívoco y repetible (SC-003). La estabilidad evita que la
página 2 solape o salte movimientos respecto a la 1.

**Alternativas**: ordenar por un id — el modelo de datos no expone id estable del movimiento; se usa
fecha/hora + estabilidad del origen.

## D4 — `desde` es selector de continuación, nunca identidad ni pertenencia

**Decisión**: `desde` no altera la identidad ni la pertenencia. Cada llamada (también `desde>0`)
revalida la pertenencia de `005` aguas arriba con el JWT; número ajeno/inexistente ⇒ `no_pertenece`
sin paginar nada.

**Razón**: Principio IV (identidad desde la sesión) y el objetivo rector. La continuación no puede ser
una vía para ampliar alcance ni saltarse la validación de pertenencia.

**Alternativas**: ninguna razonable; permitir que `desde` cambie el producto sería un fallo de diseño.

## D5 — Robustez de `desde` fuera de rango

**Decisión**: `desde < 0` se trata como 0; `desde ≥ total` ⇒ página **vacía** con `hay_mas=False` y
estado **`ok`** (no error), salvo `total == 0` ⇒ `sin_movimientos`. El agente comunica "no quedan más"
(FR-006) a partir de `hay_mas=False` y página vacía.

**Razón**: entrada del LLM debe degradar con gracia; pedir "más" cuando no hay más no es un error.

**Alternativas**: devolver `periodo_invalido` — rechazada: el periodo es válido; solo no hay más
página.

## D6 — Confirmación de periodo vía `periodo_asumido` (dato), no vía prompt

**Decisión**: el handler marca `periodo_asumido = (anio is None and mes is None)`. Se expone en
`datos`; la **descripción de la tool** (Principio II) instruye al agente a confirmar el mes/año
(`datos.periodo`) cuando `periodo_asumido` es verdadero. El **system prompt no cambia** (Principio I).

**Razón**: mantener el prompt mínimo y transversal; el detalle por-capacidad vive en la descripción.
El agente ya recibía `datos.periodo` desde `004`; solo faltaba la señal de "fue asumido".

**Alternativas**: forzar la frase en `mensaje` — rechazada: `mensaje` describe el hecho, no dicta la
respuesta (Principio III); el agente redacta con su tono.

## D7 — `TAMANO_PAGINA = 10` fijo en un helper compartido

**Decisión**: constante `TAMANO_PAGINA = 10` y función pura `paginar(items, desde, tamano)` en
`src/shared/paginacion.py`, reutilizada por ambos handlers (cuentas y tarjetas).

**Razón**: un único punto de verdad, testeable en aislamiento; coherente con `shared/identificadores.py`
([005]). El valor es de usabilidad, no de seguridad.

**Alternativas**: duplicar la lógica en cada handler — rechazada (divergencia); hacerlo configurable
por entorno — innecesario para el alcance (anotado como posible `/speckit-clarify`).

## D8 — Auditoría: `num_items = total` del periodo; la continuación se audita

**Decisión**: el registro de auditoría usa `num_items = total` (movimientos del periodo consultados),
no el tamaño de la página; cada continuación (`desde>0`) emite su propio registro. Sin campos nuevos
ni PII.

**Razón**: el log refleja el **acceso** al periodo; `num_items`/`periodo` ya son neutros (XI). No se
requiere ampliar el `Literal Resultado` (no hay estado nuevo).

**Alternativas**: registrar el tamaño de página — menos informativo del acceso real; se descarta.

## Threat Model (delta)

Amenazas **nuevas o afectadas** por esta feature (las de `004`/`005` siguen vigentes):

- **TM-P1 — `desde` malicioso/fuera de rango (entrada del LLM)**: enteros negativos o enormes. Mitigado
  por D5 (clamp a 0; `≥ total` ⇒ página vacía, sin error). No permite leer otro periodo ni producto.
- **TM-P2 — Elusión de pertenencia vía continuación**: intentar que "ver el resto" devuelva datos de un
  producto ajeno. Mitigado por D4: la pertenencia (`005`) se revalida en cada llamada; `desde` no
  cambia el selector de producto.
- **TM-P3 — Inyección por glosa en los movimientos de "más" (TM9/SEC-004)**: la continuación muestra más
  glosas en claro. Misma clase que `004`; se tratan como dato delimitado (Principio VI). **No** abre
  brecha nueva.
- **TM-P4 — Exposición de volumen**: mostrar 10 de entrada reduce marginalmente el volumen en claro por
  respuesta; **no** cierra SEC-004 (la clase de dato sigue en claro). Sin SEC nueva.
- **TM-P5 — DoS por continuaciones repetidas**: acotado por `total`; cada llamada consulta el core. En
  entorno de prueba no es significativo; se anota como consideración para producción.

**Conclusión**: no se registra brecha `SEC` nueva. **SEC-004** permanece abierta y heredada; se añade
nota en `WARNING.MD` (la paginación reduce volumen, no cierra la brecha).
