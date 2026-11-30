# Contrato (actualizado por `[008]`) — Tools del agente · `consultar_cuentas` / `consultar_tarjetas`

Actualiza los contratos de las tools de `001`/`003`/`006`. Solo cambian el contenido de `datos` y la
**descripción** de la tool (Principio II). La forma `{estado, mensaje, datos}` (Principio III) y el
hecho de que la identidad no es parámetro (Principio IV) **no cambian**.

## Invariantes del agente (INV-A)

- **INV-A1 (sin PII en la salida)**: `datos.cuentas[i]` / `datos.tarjetas[i]` exponen `id_ref` +
  `mostrar` y **ningún** número de cuenta/PAN en claro. Verificable: el número completo del fixture no
  aparece en `json.dumps(salida)`. (cierra SEC-001/SEC-003)
- **INV-A2 (identidad fuera del LLM)**: ninguna tool declara parámetro de identidad del cliente ni de
  `id_ref`/número; el JWT se liga desde el contexto de la conversación. (Principio IV)
- **INV-A3 (forma de resultado)**: salida `{estado, mensaje, datos}`; `estado` ∈ los estados del MCP
  (sin nuevos); `mensaje` natural sin detalle técnico; `error_origen` con mensaje genérico (cubre
  también el fallo del vault). (Principio III)
- **INV-A4 (descripción autodescriptiva)**: la descripción de cada tool dice que `datos` lista, por
  producto, una **referencia** (`id_ref`) y un **número enmascarado** (`mostrar`) —ya no "el número de
  cuenta"—, para qué sirve y sus estados. No nombra el servicio de tokenización. (Principio II)
- **INV-A5 (system prompt intacto)**: la integración no toca `system_prompt.md`; agregar/cambiar esta
  capacidad no requiere tocar el prompt. (Principio I)
- **INV-A6 (normalización de flags)**: en tarjetas, los flags se presentan normalizados
  (`habilitada|deshabilitada|no disponible`) en la tool. (Principio VII)

## Forma de salida (lo que ve el LLM)

```jsonc
// consultar_cuentas
{
  "estado": "ok",
  "mensaje": "Se encontraron las cuentas del cliente.",
  "datos": {
    "cuentas": [
      { "id_ref": "acct_8f3a…", "mostrar": "*** 1234", "tipo": "ahorros",
        "moneda": "PEN", "saldo_disponible": "1530.75", "estado": "activa" }
    ]
  }
}
```

```jsonc
// consultar_tarjetas
{
  "estado": "ok",
  "mensaje": "Se encontraron las tarjetas del cliente.",
  "datos": {
    "tarjetas": [
      { "id_ref": "card_Qw7e…", "mostrar": "**** 1234", "tipo": "credito",
        "marca": "visa", "moneda": "PEN", "estado": "activa",
        "compras_internet": "habilitada", "compras_extranjero": "no disponible" }
    ]
  }
}
```

## Uso del `id_ref` y `mostrar` por el agente (FR-023/024)

- El agente conserva, durante la conversación, la relación `id_ref ↔ mostrar` y presenta al usuario el
  `mostrar` (nunca ve el valor real).
- Cuando una futura tool opere sobre un producto, el agente pasará el `id_ref` como selector y
  acompañará el `mostrar`; esa tool **no** usará el `mostrar` para decidir acceso. (En este feature
  ninguna tool consume `id_ref`; movimientos queda fuera de alcance — ver Clarifications del spec.)
