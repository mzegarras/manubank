# Contrato (actualizado por `[009]`) — Tools del agente · movimientos con selector `id_ref`

Actualiza los contratos de las tools `consultar_movimientos_cuenta` / `consultar_movimientos_tarjeta`
de `004`/`005`/`007`. Solo cambia el **selector** y la **descripción**; la forma `{estado, mensaje,
datos}` y la no-parametrización de la identidad **no cambian**.

## Invariantes del agente (INV-A)

- **INV-A1 (selector opaco)**: la tool acepta un parámetro **opcional `id_ref`** (referencia opaca de
  un producto obtenida en una consulta previa de cuentas/tarjetas) en lugar de `numero`. **No** acepta
  número de producto en claro, ni id de cliente, ni nombre.
- **INV-A2 (sin número en claro, ni entrada ni salida del selector)**: el agente no maneja el número
  real en ningún momento; el `id_ref` es lo único que transporta como selector.
- **INV-A3 (identidad fuera del LLM)**: el JWT se liga desde el contexto de la conversación; el
  `id_ref` es selector, no identidad (Principio IV).
- **INV-A4 (forma de resultado)**: `{estado, mensaje, datos}`; `estado` ∈ los estados existentes (sin
  nuevos); una referencia no resoluble se ve como `no_pertenece` con un mensaje que invita a volver a
  consultar; `error_origen` genérico ante caída.
- **INV-A5 (descripción autodescriptiva)**: la descripción explica que, para acotar a un producto, se
  pasa su `id_ref` (el de una consulta previa); no menciona números en claro ni el servicio de
  tokenización. (Principio II)
- **INV-A6 (system prompt intacto)**: no se toca `system_prompt.md` (Principio I).

## Entrada (schema de la tool)

```
anio: int | None          # periodo (007)
mes: int | None
tipo: str | None          # 'ahorros'|'corriente' (cuenta) / 'credito'|'debito' (tarjeta)
id_ref: str | None        # NUEVO selector opaco (reemplaza 'numero'); opcional
desde: int = 0            # paginación (007)
```

## Salida (sin cambios estructurales)

`datos` mantiene `movimientos[]` (fecha, hora, glosa, moneda, importe, saldo), `total`, `hay_mas`,
`periodo_asumido`. El número real del producto **no** aparece (se usó solo internamente para resolver
y acotar). La referencia/glosa de cada movimiento siguen como en `004` (SEC-004 abierta, fuera de
alcance de `009`).
