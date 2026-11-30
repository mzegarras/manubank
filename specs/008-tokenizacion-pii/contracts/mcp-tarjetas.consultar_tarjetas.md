# Contrato (actualizado por `[008]`) — MCP de Tarjetas · `consultar_tarjetas`

Análogo a cuentas. Integra tokenización del PAN manteniendo los flags (no PII).

## Orden fijo del handler (INV-M)

- **INV-M1**: `validar JWT → consultar core (con JWT) → **tokenizar PAN** → construir ResumenTarjeta[]
  → auditar → devolver`. El paso **tokenizar** es nuevo `[008]`.
- **INV-M2 (pertenencia aguas arriba)**: igual que cuentas; el vault no valida pertenencia.
- **INV-M3 (no exposición de PII)**: `tarjetas[i]` contiene `id_ref` + `mostrar`, y **no** el
  `numero_tarjeta` (PAN) en claro. (cierra SEC-003)
- **INV-M4 (flags intactos)**: `compras_internet` / `compras_extranjero` siguen siendo tri-estado
  `bool|None` en el dict interno y se **normalizan en la tool** (`habilitada|deshabilitada|no
  disponible`, Principio VII). No son PII y no se tokenizan.
- **INV-M5 (lote atómico / sin fallback)**: los PAN se tokenizan en una llamada; fallo del vault ⇒
  `error_origen`, nunca PAN en claro. (FR-026)
- **INV-M6 (auditoría sin PII)**: `operacion="consultar_tarjetas"`, `num_items=len(tarjetas)`, sin PAN
  ni `sub` en claro.
- **INV-M7 (estados)**: `ok | sin_tarjetas | no_autenticado | error_origen`. Sin estados nuevos.

## Forma de la carga (dict interno del MCP)

```jsonc
{
  "resultado": "ok",
  "tarjetas": [
    {
      "id_ref": "card_Qw7eRt2YuI8oPa4SdF6gHj",
      "mostrar": "**** 1234",
      "tipo": "credito",
      "marca": "visa",
      "moneda": "PEN",
      "estado": "activa",
      "compras_internet": true,     // tri-estado; la tool lo normaliza a texto
      "compras_extranjero": null    // → "no disponible"
    }
  ]
}
```
