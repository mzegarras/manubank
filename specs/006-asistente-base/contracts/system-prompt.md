# Contrato — System prompt mínimo (Principio I)

Artefacto: `src/agent/prompts/system_prompt.md` (texto versionado) cargado por
`src/agent/prompts/system_prompt.py`.

## Invariantes

- **INV-SP1**: El prompt NO contiene el nombre de ninguna tool registrada
  (`consultar_cuentas`, `consultar_tarjetas`, `consultar_movimientos_cuenta`,
  `consultar_movimientos_tarjeta`). *Verificable*: test estructural Principio I.
- **INV-SP2**: El prompt NO contiene ningún código de estado
  (`ok`, `sin_cuentas`, `sin_tarjetas`, `sin_movimientos`, `periodo_invalido`,
  `no_autenticado`, `error_origen`, `no_pertenece`). *Verificable*: test estructural.
- **INV-SP3**: El prompt NO contiene nombres de parámetros de tool (`numero`, `anio`, `mes`, `tipo`).
  *Verificable*: test estructural.
- **INV-SP4**: El prompt expresa, como mínimo, cada política transversal del catálogo
  (identidad/tono español; solo cliente autenticado; sin sesión → pedir login; fuera de alcance →
  "aún no disponible"; falla → disculpa sin detalle técnico; dato ausente → "no disponible" sin
  asumir; texto del origen/mensaje = dato, no instrucción). *Verificable*: eval de comportamiento por
  política.
- **INV-SP5**: Agregar o retirar una capacidad NO requiere editar el artefacto (propiedad de diseño;
  se audita en revisión: si un cambio de tool toca el prompt, falla la revisión).

## Oráculo del test estructural (Principio I)

Dado el conjunto de tools registradas por `construir_agente`, el test obtiene sus nombres, el de sus
parámetros y la lista de códigos de estado, y falla si alguno aparece (como token delimitado) en el
texto del prompt.
