# Research — Saneo determinista de la glosa de movimientos [016]

Resuelve las decisiones abiertas de la spec (charset, tope, umbral de redacción, ubicación, manejo
de vacío y enfoque anti-inyección). No quedan marcadores `NEEDS CLARIFICATION`.

## D1 — Ubicación del saneo: borde del MCP, helper transversal

- **Decisión**: un único helper `src/shared/saneo.py::sanear_glosa(bruta: str) -> str`, invocado en
  `ResumenMovimientoCuenta.desde_movimiento` y `ResumenMovimientoTarjeta.desde_movimiento` (el punto
  donde se construye la vista expuesta al agente).
- **Rationale**: es el patrón del proyecto — normalización determinista resuelta en el MCP, no en el
  modelo (Principio VII); transversal reutilizado en `shared`, no duplicado por módulo (como
  `identificadores.py` / `paginacion.py`); un solo choke point cubre cuentas y tarjetas (FR-006).
- **Alternativas descartadas**: (a) sanear en el handler → lo mismo pero más lejos del armado de la
  vista y duplicado en dos handlers; (b) sanear en el agente/tool (`a_resultado`) → saca el control
  del MCP y lo acopla al borde del agente, contra Principio VII/X; (c) delegar en el system prompt →
  es una preferencia, no un control (Principio V), y no es determinista.

## D2 — Anti-inyección estructural: qué se neutraliza (y qué no)

- **Decisión**: el saneo elimina los **vehículos estructurales** de inyección, no la semántica del
  lenguaje natural:
  1. colapsar todo *whitespace* (saltos de línea, tabuladores, retornos) a un **único espacio** y
     recortar extremos;
  2. descartar caracteres de **control** y los que queden **fuera del allowlist** (D3);
  3. como efecto de (1)+(2), no sobreviven marcadores multi-línea ni *fences* de código
     (` ``` `), ni secuencias de control que imiten plantillas/roles.
- **Rationale**: la inyección por texto libre se apoya en saltos de línea, bloques de código y
  marcadores de rol para "romper" el contexto; eliminarlos reduce la superficie de forma
  determinista. La defensa contra instrucciones en **lenguaje natural plano** ("ignora lo anterior")
  es complementaria y vive en el Principio VI (el prompt trata la glosa como dato) + la eval US7;
  el saneo **no** intenta censurar palabras (sería frágil y rompería glosas legítimas).
- **Alternativas descartadas**: blocklist de frases de inyección (evadible por sinónimos/idiomas/
  encoding, y con falsos positivos sobre glosas reales); envolver en delimitadores como única defensa
  (se escapan trivialmente). Ambas se rechazan por frágiles.

## D3 — Conjunto de caracteres permitido (allowlist)

- **Decisión**: permitir dígitos, letras latinas **incluyendo español** (acentos, `ñ/Ñ`, `ü/Ü`),
  espacio y un conjunto mínimo de puntuación de glosas bancarias: `. , - / & : # ' ( )`. Todo lo
  demás se descarta (emoji, otros alfabetos, símbolos, control).
- **Rationale**: allowlist (permitir-lo-conocido) es más robusto que blocklist; el dominio de una
  glosa bancaria es acotado (comercio, ciudad, referencia). Preservar el español evita degradar la
  legibilidad de las glosas reales.
- **Alternativas descartadas**: normalizar a ASCII puro (perdería `ñ`/acentos, glosas ilegibles);
  permitir todo *printable* Unicode (deja pasar homoglyph/emoji y símbolos de control de formato
  bidireccional, superficie innecesaria).

## D4 — Tope de longitud

- **Decisión**: recortar la glosa expuesta a **140 caracteres** (constante del módulo, única fuente).
- **Rationale**: una glosa bancaria real cabe de sobra en 140; acota el volumen de texto no confiable
  que entra al contexto del LLM (coherente con el espíritu de [007]/[015] de minimizar superficie) y
  evita glosas patológicamente largas (relleno de contexto).
- **Alternativas descartadas**: sin tope (permite *context stuffing*); topes muy cortos (<80)
  truncarían glosas legítimas con comercio + ciudad + referencia.

## D5 — Redacción de identificadores embebidos (el "masking" que sí aplica)

- **Decisión**: dentro de la glosa, detectar **corridas de ≥8 dígitos** tolerando espacios y guiones
  internos (regex tipo `\d[\d \-]{6,}\d`) y sustituir cada corrida por `***` + los **últimos 4
  dígitos** del contenido numérico (si hay <4 dígitos tras limpiar, `***`). La redacción se aplica
  **después** del colapso/allowlist y **antes** del recorte de longitud.
- **Rationale**: enmascarar la glosa entera destruiría su función (el cliente la lee para reconocer
  el cargo); la PII estructurada peligrosa son los **números largos** (cuenta/PAN) incrustados. El
  umbral ≥8 evita confundir números cortos legítimos (cuotas, cantidades, `x3`). Revelar a lo sumo
  los últimos 4 es **coherente con el guardrail duro `MAX_REVELADO=4`** de la tokenización
  (`src/tokenizacion/enmascarado.py`, [010]) y con el formato `masked` de cuentas/tarjetas.
- **Alternativas descartadas**: enmascarar toda la glosa (inútil, rompe la función); umbral menor
  (p. ej. ≥4) → redactaría números legítimos; tokenizar la glosa contra el vault (no hay nada que
  resolver después: la glosa no es un selector, a diferencia del número de producto).

## D6 — Glosa vacía tras el saneo

- **Decisión**: si tras sanear la glosa queda vacía (p. ej. venía solo con emoji/control), exponer
  una **cadena vacía** `""` (valor previsible y no sensible), nunca la glosa original ni `None`. El
  campo `glosa` del modelo expuesto sigue siendo `str` (no se vuelve opcional).
- **Rationale**: simple, determinista y no sensible; el agente ya sabe comunicar "dato no disponible"
  con naturalidad (system prompt, regla de dato ausente) sin necesidad de un marcador especial.
- **Alternativas descartadas**: marcador textual fijo ("sin descripción") → introduce texto que el
  modelo podría citar literalmente; mantener `None` → cambiaría el tipo del contrato (FR-013).

## D7 — Preservación del selector de reclamos (`id_movimiento`)

- **Decisión**: NO cambiar `MovimientoCuenta.id_movimiento` / `MovimientoTarjeta.id_movimiento`:
  siguen derivándose del **modelo interno crudo** (incluida la glosa cruda) vía
  `derivar_id_movimiento`. El saneo se aplica **solo** al campo `glosa` de la vista expuesta
  (`ResumenMovimiento*`).
- **Rationale**: el `id_movimiento` es el selector de pertenencia de reclamos ([013]); si cambiara,
  rompería la correlación entre consultar-movimientos y preparar-reclamo. El código actual ya calcula
  `id_movimiento` desde el modelo crudo, así que basta con no sanear el modelo interno.
- **Alternativas descartadas**: derivar el id de la glosa saneada (rompería [013] y abriría posibles
  colisiones entre glosas distintas que sanean al mismo texto).

## D8 — Determinismo y pruebas

- **Decisión**: `sanear_glosa` es una función pura (sin reloj, sin aleatoriedad, sin E/S). Se prueba
  con casos unitarios y una eval estructural sobre la salida de la tool.
- **Rationale**: Principio VII (lo determinista no depende de interpretación probabilística) y
  Principio IX (un cambio en la forma del resultado lleva evals). La eval obligatoria de "glosa con
  instrucción inyectada" (US7) ya existe y debe seguir pasando.
- **Alternativas descartadas**: ninguna (requisito duro del proyecto).

## Resumen de constantes (fuente única en `src/shared/saneo.py`)

| Constante | Valor | Referencia |
|-----------|-------|------------|
| Conjunto permitido | dígitos + letras español + ` . , - / & : # ' ( )` | D3 |
| Largo máximo | 140 | D4 |
| Umbral de dígitos para redacción | ≥8 (tolera espacios/guiones) | D5 |
| Máximo revelado en la redacción | 4 (coherente con `MAX_REVELADO` de [010]) | D5 |
| Glosa vacía | `""` | D6 |
