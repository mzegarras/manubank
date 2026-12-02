# Data Model — Saneo determinista de la glosa de movimientos [016]

No se crean entidades persistentes ni se cambian los contratos de resultado. Se modela la
transformación de un **campo** (la glosa) en el borde del MCP.

## Entidades / campos

### Glosa (cruda) — interna del MCP

- **Qué es**: `MovimientoCuenta.glosa` / `MovimientoTarjeta.glosa` (str), descripción del movimiento
  tal como llega del core. **Dato no confiable** (Principio VI), vector de inyección almacenado
  (TM9) y posible portador de PII estructurada embebida.
- **Uso**: solo interno del MCP. Alimenta (a) la derivación de `id_movimiento` (sin cambios, [013]) y
  (b) la construcción de la glosa saneada. **Nunca** se expone tal cual al agente/LLM tras esta
  feature.

### Glosa (saneada) — expuesta al agente

- **Qué es**: el valor del campo `glosa` en `ResumenMovimientoCuenta` / `ResumenMovimientoTarjeta`
  (str) tras aplicar `sanear_glosa`.
- **Reglas de validación / construcción** (ver contrato en `contracts/saneo-glosa.md`):
  1. *whitespace* colapsado a un espacio único + recorte de extremos;
  2. solo caracteres del **allowlist** (dígitos, letras del español, puntuación mínima);
  3. corridas de **≥8 dígitos** redactadas a `***` + últimos 4;
  4. recorte a **140** caracteres;
  5. si queda vacía ⇒ `""`.
- **Tipo**: `str` (no opcional; FR-013 — el contrato no cambia).

### Movimiento (de cuenta / de tarjeta) — sin cambios estructurales

- `ResumenMovimientoCuenta` / `ResumenMovimientoTarjeta` conservan **todos** sus campos y tipos
  (`id_movimiento`, `numero_cuenta`/`numero_tarjeta`, `fecha`, `hora`, `glosa`, `moneda`, `importe`,
  `saldo`). Solo cambia el **valor** de `glosa` (ahora saneado). FR-008/FR-013.
- `id_movimiento` se sigue derivando del **modelo interno crudo** (FR-007 / D7); no cambia.

## Función de transformación

`src/shared/saneo.py::sanear_glosa(bruta: str) -> str` — pura, determinista, sin dependencias nuevas
(stdlib `re`). Constantes (fuente única) según `research.md` §Resumen de constantes.

## Invariantes (verificables en pruebas) — INV-SG*

- **INV-SG1 (determinismo)**: para la misma entrada, `sanear_glosa` devuelve siempre la misma salida
  (sin reloj ni aleatoriedad). *(Principio VII)*
- **INV-SG2 (allowlist)**: la salida no contiene saltos de línea, tabuladores, caracteres de control
  ni caracteres fuera del conjunto permitido.
- **INV-SG3 (tope)**: `len(salida) <= 140`.
- **INV-SG4 (redacción)**: la salida no contiene ninguna corrida de ≥8 dígitos (tolerando espacios/
  guiones) sin redactar; cada identificador embebido revela a lo sumo sus últimos 4 dígitos
  (coherente con `MAX_REVELADO=4` de [010]).
- **INV-SG5 (español)**: letras con acento, `ñ/Ñ` y `ü/Ü` se preservan.
- **INV-SG6 (vacío)**: una glosa que queda vacía tras el saneo se expone como `""` (nunca la original
  ni `None`).
- **INV-SG7 (transversal)**: la misma función `sanear_glosa` se usa en la vista expuesta de
  movimientos de **cuenta** y de **tarjeta** (FR-006).
- **INV-SG8 (id estable)**: el `id_movimiento` de un movimiento es idéntico antes y después de
  introducir el saneo (se deriva del contenido crudo — FR-007 / [013]).
- **INV-SG9 (contrato intacto)**: no se añaden estados; `{estado, mensaje, datos}` y los demás campos
  del movimiento no cambian (FR-013).
- **INV-SG10 (auditoría sin PII)**: ningún registro de auditoría contiene la glosa, ni cruda ni
  saneada (FR-011 / Principio XI).

## Relación con brechas de seguridad

- **SEC-004 (sigue Abierta)**: esta feature **mitiga** TM9 (inyección estructural) y la **PII
  embebida** en la glosa, pero el `numero_cuenta`/`numero_tarjeta` del movimiento sigue en claro y el
  nombre de comercio/lugar es inherente al campo. El test objetivo xfail de SEC-004 **no** cambia de
  estado. Se añade Nota aditiva [016] a la ficha.
