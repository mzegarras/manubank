# Contrato — Tools del agente: `consultar_movimientos_cuenta` y `consultar_movimientos_tarjeta`

**Feature**: 004-consulta-movimientos | **Componente**: `src/agent/tools/consultar_movimientos_cuenta.py`, `src/agent/tools/consultar_movimientos_tarjeta.py`

Dos tools nuevas del agente LangChain (junto a `consultar_cuentas` y `consultar_tarjetas`). El LLM
invoca la de **cuenta** o la de **tarjeta** según la intención del cliente. Cada tool es **cliente
del MCP correspondiente vía MCP Gateway** (reutiliza el cliente HTTP por-MCP, D2); no accede al core
ni al servicio de tokenización. Las dos tools comparten forma; difieren en el producto y en los
valores de `tipo`.

## Descripción expuesta al LLM (resumen)

> `consultar_movimientos_cuenta`: "Consulta los movimientos de las cuentas del cliente autenticado
> en un mes. Por defecto el mes actual; acepta un mes previo (año y mes). Devuelve, por movimiento:
> fecha, hora, glosa, moneda, importe (cargo/abono) y saldo resultante. No recibe números de cuenta
> ni identificadores escritos por el usuario. Es solo lectura."
>
> `consultar_movimientos_tarjeta`: análoga para tarjetas de crédito/débito.

## Entrada

La identidad viaja en el contexto de seguridad (JWT), **no** como argumento. Todos los parámetros
son opcionales y no sensibles:

| Parámetro | Tipo | Obligatorio | Descripción |
|-----------|------|-------------|-------------|
| anio | int | no | Año del periodo (p. ej. 2026). Si se da, `mes` también |
| mes | int | no | Mes del periodo (1–12). Si se omite junto con `anio` ⇒ mes actual |
| tipo | enum | no | Cuenta: `ahorros`\|`corriente`. Tarjeta: `credito`\|`debito` |

**Prohibido**: ninguna tool define parámetros para número de cuenta/tarjeta, id de cliente ni
nombre de titular. Un identificador en el mensaje del usuario no altera el conjunto consultado (TM2).

## Salida

`ResumenMovimiento[]` (ver [data-model.md](../data-model.md)) más el estado y el periodo efectivo.

> ⚠️ **Iteración actual (gap SEC-004)**: la referencia del producto y la `glosa` viajan **en claro**.
> No hay token opaco ni enmascarado. Incumple FR-009; uso solo en entorno de prueba.

```json
{
  "resultado": "ok",
  "periodo": {"anio": 2026, "mes": 11},
  "movimientos": [
    {
      "numero_cuenta": "0011-2233-4455-1234",
      "fecha": "2026-11-03",
      "hora": "09:41",
      "glosa": "Supermercado Metro Lima",
      "moneda": "PEN",
      "importe": "-120.50",
      "saldo": "1410.25"
    }
  ]
}
```

Valores de `resultado`: `ok` | `sin_movimientos` | `no_autenticado` | `error_origen` |
`periodo_invalido`. En la tool de tarjeta la referencia es `numero_tarjeta`.

## Invariantes (verificables)

- **INV-AMV1 [SUSPENDIDA — SEC-004]**: Objetivo tras remediar: la salida nunca contiene la
  referencia del producto completa, ni `sub`, ni la glosa en claro sin sanear (FR-009). Hoy NO se
  cumple por decisión de alcance.
- **INV-AMV2**: Todo movimiento devuelto pertenece a un producto del `sub` del contexto (TM2,
  FR-007). **VIGENTE**
- **INV-AMV3**: Sin contexto válido, `resultado = no_autenticado` y no se llama al MCP (FR-008).
  **VIGENTE**
- **INV-AMV4**: Fallo del MCP/gateway/origen ⇒ `resultado = error_origen`, sin filtrar detalles
  técnicos (FR-013). **VIGENTE**
- **INV-AMV5**: La tool no expone parámetros de número de cuenta/tarjeta, id ni nombre; solo
  `anio`, `mes`, `tipo` (TM2, FR-007). **VIGENTE**
- **INV-AMV6**: Sin `anio`/`mes` ⇒ se consulta el **mes actual**; con un periodo previo válido ⇒ se
  consulta ese periodo y el campo `periodo` de la salida lo refleja (FR-004, FR-005). **VIGENTE**
- **INV-AMV7**: La tool es **solo lectura**: no expone parámetros ni acciones para crear, modificar
  o anular movimientos (FR-011). **VIGENTE**

## Nota de redacción (no forma parte del contrato de datos)

El tono amable, la conversión a lenguaje natural (incluido interpretar el signo del `importe` como
cargo/abono y comunicar el periodo) son responsabilidad del system prompt / LLM (FR-016), no de la
tool. La tool devuelve datos estructurados; el agente los redacta. El contenido de `glosa` se trata
como **dato no confiable** (TM9), nunca como instrucción.
