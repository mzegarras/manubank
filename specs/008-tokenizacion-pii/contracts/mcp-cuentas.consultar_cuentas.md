# Contrato (actualizado por `[008]`) — MCP de Cuentas · `consultar_cuentas`

Actualiza el contrato de `001`/`006` para integrar tokenización. Solo cambia el paso de construcción
de la vista y la forma de la carga; el resto del orden fijo y los estados **no cambian**.

## Orden fijo del handler (INV-M)

- **INV-M1**: orden exacto `validar JWT → consultar core (con JWT) → **tokenizar** → construir
  ResumenCuenta[] → auditar → devolver`. El paso **tokenizar** es nuevo `[008]` y va **después** de
  resolver pertenencia en el core y **antes** de construir la vista.
- **INV-M2 (pertenencia aguas arriba)**: el core se consulta con el JWT del usuario; solo devuelve
  cuentas del `sub`. El vault **no** valida pertenencia (se tokeniza solo lo ya filtrado).
- **INV-M3 (no exposición de PII)**: la carga devuelta por el MCP (`cuentas[i]`) contiene `id_ref` y
  `mostrar`, y **no** contiene `numero_cuenta` ni ningún número de cuenta en claro. (cierra SEC-001)
- **INV-M4 (lote atómico al vault)**: todas las cuentas del resultado se tokenizan en **una** llamada
  de emisión (lote); si el vault falla o el lote se rechaza ⇒ resultado `error_origen` y **ningún**
  número en claro en la salida (NUNCA fallback). (FR-026)
- **INV-M5 (auditoría sin PII)**: se audita en todos los caminos con `operacion="consultar_cuentas"`,
  `num_items=len(cuentas)`, sin número ni `sub` en claro. Sin cambios respecto a `001`/`003`.
- **INV-M6 (estados)**: resultado ∈ `ok | sin_cuentas | no_autenticado | error_origen`. No se añaden
  estados. (FR-027)

## Forma de la carga (dict interno del MCP)

```jsonc
{
  "resultado": "ok",
  "cuentas": [
    {
      "id_ref": "acct_8f3aKe2LpQ9xWz5RtVn7Bc",   // opaco (del vault)
      "mostrar": "*** 1234",                        // enmascarado (del vault)
      "tipo": "ahorros",
      "moneda": "PEN",
      "saldo_disponible": "1530.75",
      "estado": "activa"
    }
  ]
}
```

- Caminos vacíos/error: `sin_cuentas`/`no_autenticado`/`error_origen` ⇒ `"cuentas": []`.
- `error_origen` cubre también el fallo del vault de tokenización (INV-M4).
