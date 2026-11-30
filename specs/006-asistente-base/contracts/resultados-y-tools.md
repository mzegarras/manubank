# Contrato — Resultados y descripciones de tools (Principios II, III, VII)

Aplica a las 4 capacidades (cuentas, tarjetas, movimientos de cuenta y de tarjeta) y a sus handlers
MCP y tools del agente.

## Forma del resultado (Principio III)

- **INV-R1**: Todo resultado de capacidad tiene exactamente las claves `estado`, `mensaje`, `datos`.
  *Verificable*: test estructural Principio III sobre las 4 capacidades y los dobles.
- **INV-R2**: `estado` ∈ {`ok`, `sin_cuentas`, `sin_tarjetas`, `sin_movimientos`, `periodo_invalido`,
  `no_autenticado`, `error_origen`, `no_pertenece`} y coincide con el `resultado` auditado para esa
  llamada (consistencia estado↔auditoría).
- **INV-R3**: `mensaje` es una cadena en español, no vacía, que describe el hecho y **no** dicta la
  respuesta ni contiene trazas, nombres de sistemas ni códigos internos. *Verificable*: test
  estructural (regex de ausencia de internals) + eval de comportamiento.
- **INV-R4**: `error_origen` ⇒ `mensaje` genérico (no revela la causa técnica) y `datos` vacío.
- **INV-R5**: Un resultado vacío se expresa por `estado` (p. ej. `sin_cuentas`), nunca como lista
  vacía sin estado ni como excepción.
- **INV-R6**: `no_pertenece` es **indistinguible** de un número inexistente (mismo `estado` y
  `mensaje`), preservando el anti-enumeración de [005].

## Descripciones autodescriptivas (Principio II)

- **INV-D1**: La descripción de cada tool indica qué devuelve y **de quién** (siempre del cliente
  autenticado), cuándo usarla (y cuándo no, si hay otra parecida), y los estados que puede devolver.
- **INV-D2**: Cada parámetro de entrada documenta tipo, rango y default:
  - movimientos: `anio` (int), `mes` (int 1–12), default = mes actual (omitir ambos); no se consultan
    periodos futuros (devuelven `periodo_invalido`); `numero` = selector opcional, nunca identidad.
  - tarjetas/cuentas: `tipo` filtro opcional.
- **INV-D3**: La descripción de movimientos documenta el significado del signo de `importe`
  (negativo = cargo, positivo = abono). La tool **no** parsea fechas ([004]).
- **INV-D4**: Ninguna tool declara un parámetro de identidad de cliente (Principio IV, heredado).

## Normalización determinista (Principio VII)

- **INV-V1**: Los flags `compras_internet` y `compras_extranjero` se presentan al LLM como
  `"habilitada" | "deshabilitada" | "no disponible"` según `True | False | None`. *Verificable*: test
  estructural Principio VII sobre la tool de tarjetas.
- **INV-V2**: Un flag no informado (`None`) se presenta como `"no disponible"`; nunca se asume un
  default ni se omite silenciosamente.

## No regresión

- **INV-R7**: Para entradas equivalentes, el contenido de `datos` (campos y valores) coincide con el
  de 001–005 (sin regresión). *Verificable*: tests de contrato/integración actualizados al nuevo
  shape, mismos valores de datos.
