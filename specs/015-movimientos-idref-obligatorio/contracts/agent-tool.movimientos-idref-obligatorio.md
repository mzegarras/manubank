# Contrato (actualizado por `[015]`) — Tools del agente · movimientos con `id_ref` obligatorio

Actualiza `contracts/agent-tool.movimientos-idref.md` de `009`. Solo cambia que el **`id_ref` pasa a
requerido** en el schema visible y la **descripción** guía el flujo transversal por producto. La forma
`{estado, mensaje, datos}`, la no-parametrización de la identidad y la ausencia de número en claro **no
cambian**. Las tools del agente (`src/agent/tools/*`) **no cambian de lógica**: su schema/descripción
provienen del MCP (`[012]`).

## Invariantes del agente (INV-A)

- **INV-A1 (selector obligatorio)**: en el schema que ve el LLM, `id_ref` figura en `required`. La tool
  no puede invocarse sin un `id_ref`. **Supersede** INV-A1 de `009` (selector opcional).
- **INV-A2 (sin número en claro)**: el agente no maneja el número real en ningún momento; el `id_ref`
  (referencia opaca de una consulta previa) es lo único que transporta como selector. *(= INV-A2 de
  `009`.)*
- **INV-A3 (identidad fuera del LLM)**: el JWT se liga desde el contexto de la conversación; el `id_ref`
  es selector, no identidad (Principio IV). *(= INV-A3 de `009`.)*
- **INV-A4 (forma de resultado)**: `{estado, mensaje, datos}`; `estado` ∈ los estados existentes (sin
  nuevos); `id_ref` ausente/no resoluble ⇒ `no_pertenece` con mensaje que invita a volver a consultar;
  `error_origen` genérico ante caída.
- **INV-A5 (descripción autodescriptiva)**: la descripción indica que `id_ref` es **obligatorio** y
  proviene de una consulta previa de cuentas/tarjetas, y que para preguntas transversales (p. ej.
  duplicados) se consulta **cada producto** por su `id_ref`. No menciona números en claro ni el servicio
  de tokenización. (Principio II)
- **INV-A6 (system prompt intacto)**: no se toca `system_prompt.md` (Principio I).

## Entrada (schema de la tool, visible al LLM)

```
id_ref: str               # REQUERIDO: referencia opaca de una consulta previa (reemplaza y endurece 009)
anio: int | None          # periodo (007), opcional
mes: int | None           # opcional
tipo: str | None          # 'ahorros'|'corriente' (cuenta) / 'credito'|'debito' (tarjeta), opcional
desde: int = 0            # paginación (007), opcional
```

(`jwt_usuario` existe en el MCP pero se excluye del schema visible — Principio IV.)

## Salida (sin cambios estructurales respecto a `009`)

`datos` mantiene `movimientos[]` (fecha, hora, glosa, moneda, importe, saldo, `id_movimiento`),
`total`, `hay_mas`, `periodo_asumido`. El número real del producto **no** aparece. La referencia/glosa
de cada movimiento siguen en claro (**SEC-004** abierta, mitigada parcialmente por `[015]` al limitar la
respuesta a un producto, fuera del cierre de este feature).
