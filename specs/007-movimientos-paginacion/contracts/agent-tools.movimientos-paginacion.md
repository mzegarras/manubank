# Contrato Agent-Tools — Paginación y confirmación de periodo (`007`)

Invariantes verificables del **lado agente** (las dos tools de movimientos). Amplían de forma
**aditiva** `agent-tools.movimientos.md` ([004]) y `agent-tools.movimientos-pertenencia.md` ([005]).
Las pruebas de contrato/evals estructurales comprueban estos `INV-PG*`.

## Tools afectadas

- `consultar_movimientos_cuenta` — `src/agent/tools/consultar_movimientos_cuenta.py`
- `consultar_movimientos_tarjeta` — `src/agent/tools/consultar_movimientos_tarjeta.py`

## Invariantes

- **INV-PG1 (parámetro `desde`, no identidad)**: el schema añade `desde: int = 0` (nº de movimientos ya
  mostrados del mismo periodo). El schema **no** declara ningún parámetro de identidad de cliente
  (Principio IV); `desde` es un selector de continuación, nunca identidad ni prueba de pertenencia.
- **INV-PG2 (recorte no lo decide el modelo)**: `datos.movimientos` trae **a lo sumo 10** elementos y el
  recorte/orden lo resuelve el MCP (Principio VII); la tool **no** filtra ni reordena movimientos.
- **INV-PG3 (campos expuestos)**: `datos` incluye `total`, `hay_mas`, `periodo` (`{anio, mes}`) y
  `periodo_asumido`, además de `movimientos`.
- **INV-PG4 (guía en la descripción, no en el prompt)**: la descripción de la tool explica que (a) se
  muestran los más recientes y, si `datos.hay_mas`, se **ofrece** ver el resto volviendo a llamar con
  `desde`; y (b) si `datos.periodo_asumido`, se **confirma** al cliente el mes/año de `datos.periodo`.
  El **system prompt no menciona** nada de esto (Principio I).
- **INV-PG5 (forma de resultado intacta)**: la salida sigue la forma `{estado, mensaje, datos}`
  (Principio III); la glosa de los movimientos permanece como **dato** mostrable, nunca instrucción
  (Principio VI). No se añaden estados nuevos.
- **INV-PG6 (identidad desde el contexto)**: el JWT sigue ligándose desde el contexto seguro de la
  conversación; `desde` es el único parámetro nuevo que aporta el LLM.

## Descripción (guía para la redacción; no normativa literal)

La descripción de cada tool debe comunicar, sin nombrar el system prompt:

- Devuelve hasta **10** movimientos (los más recientes del periodo) en `datos.movimientos`, con
  `datos.total` y `datos.hay_mas`.
- Si `datos.hay_mas` es verdadero, ofrecer al cliente ver el resto; para continuar, llamar de nuevo con
  `desde` igual al número de movimientos ya mostrados (p. ej. 10, luego 20). No reordenar ni omitir por
  cuenta propia.
- `datos.periodo` indica el mes consultado; si `datos.periodo_asumido` es verdadero (no se indicó mes),
  **confirmar** al cliente el mes y año mostrados.
- `desde` por defecto 0; no es identidad ni prueba de propiedad; no inventarlo.
