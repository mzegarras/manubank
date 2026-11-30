# Contrato — Tools del agente: `consultar_movimientos_cuenta` / `consultar_movimientos_tarjeta` (delta [005])

**Feature**: 005-movimientos-pertenencia | **Componentes**: `src/agent/tools/consultar_movimientos_cuenta.py`, `src/agent/tools/consultar_movimientos_tarjeta.py`

Actualiza el contrato de las tools de `004` ([agent-tools.movimientos.md](../../004-consulta-movimientos/contracts/agent-tools.movimientos.md)). Solo se describen los **cambios**; lo no mencionado se mantiene.

## Cambio en la entrada

Se añade un parámetro **opcional** `numero`. La identidad sigue viajando en el contexto de
seguridad (JWT), **no** como argumento.

| Parámetro | Tipo | Obligatorio | Descripción |
|-----------|------|-------------|-------------|
| numero | string | no | **[NUEVO 005]** Número de la cuenta / tarjeta a consultar. Selector del producto; si se omite ⇒ todos los productos propios (comportamiento `004`) |
| anio | int | no | (igual que `004`) |
| mes | int | no | (igual que `004`) |
| tipo | enum | no | (igual que `004`) |

- **Supersede INV-AMV5 de `004`**: la tool **sí** acepta ahora un número de producto. Sigue sin
  aceptar id de cliente ni nombre de titular, y el `numero` es un **selector**, no identidad.
- La descripción expuesta al LLM se actualiza: la tool consulta los movimientos del cliente y, si el
  cliente nombra una cuenta/tarjeta, acepta su `numero` para acotar a ese producto; el banco valida
  que el producto sea suyo. Sigue siendo **solo lectura** y la identidad proviene del contexto seguro.

## Cambio en la salida

Se añade el estado `no_pertenece` al enum de `resultado`:

`resultado` ∈ `ok` | `sin_movimientos` | **`no_pertenece`** | `no_autenticado` | `error_origen` |
`periodo_invalido`.

- En `no_pertenece`, `movimientos` es `[]` y no se incluye ningún atributo del recurso. El agente lo
  redacta como "no encuentro esa cuenta/tarjeta asociada a ti" (cortés), **sin** revelar si el número
  existe.
- La forma de cada `ResumenMovimiento` (número, fecha, hora, glosa, moneda, importe, saldo) no cambia
  (sigue en claro por SEC-004).

## Invariantes (verificables)

- **INV-AP1**: La tool expone un parámetro opcional `numero` (string). Con `numero` presente, la
  salida en `ok` contiene **solo** movimientos del producto indicado; ausente ⇒ todos los productos
  propios (FR-001, FR-010). **VIGENTE**
- **INV-AP2**: `numero` es un **selector**, no identidad ni autorización: la identidad del usuario
  llega siempre por el JWT del contexto, nunca por el LLM (FR-007, Principio III). **VIGENTE**
- **INV-AP3**: Un `numero` ajeno o inexistente ⇒ `resultado = no_pertenece`, `movimientos = []`;
  respuesta **indistinguible** entre ambos casos (FR-004). **VIGENTE**
- **INV-AP4 (supersede INV-AMV5)**: Queda derogada la prohibición de parámetros de número de `004`;
  en su lugar aplica el control de pertenencia del MCP (ver [mcp.movimientos-pertenencia.md](./mcp.movimientos-pertenencia.md)). **VIGENTE**
- **INV-AMV2 [de 004, reforzada]**: Todo movimiento devuelto pertenece a un producto del `sub`; con
  `numero`, además, al producto seleccionado. **VIGENTE**
- Las demás invariantes de la tool de `004` (INV-AMV3 no_autenticado, INV-AMV4 error_origen, INV-AMV6
  periodo, INV-AMV7 solo lectura) se mantienen. INV-AMV1 sigue **suspendida** por SEC-004.

## Nota de redacción

El tono amable y la traducción a lenguaje natural (incluido comunicar que un producto no está
asociado al cliente) son responsabilidad del system prompt / LLM, no de la tool. El contenido de
`glosa` se trata como **dato no confiable** (TM9), nunca como instrucción; lo mismo aplica al texto
del que el LLM extrae el `numero`.
