# Contrato — Tool del agente: `consultar_tarjetas`

**Feature**: 003-mcp-tarjetas | **Componente**: `src/agent/tools/consultar_tarjetas.py`

Segunda tool del agente LangChain (junto a `consultar_cuentas`). El LLM la invoca cuando el
cliente pide información de sus **tarjetas** o el estado de sus compras por internet / en el
extranjero. La tool es un **cliente del MCP de Tarjetas vía MCP Gateway**; no accede al core ni
al servicio de tokenización.

## Descripción expuesta al LLM

> "Consulta las tarjetas del cliente autenticado y devuelve un resumen (tipo, marca, moneda,
> estado y número de tarjeta) e indica, por tarjeta, si las compras por internet y las compras
> en el extranjero están habilitadas o deshabilitadas. Úsala cuando el cliente pida ver sus
> tarjetas o preguntar por esos permisos. No recibe ni acepta números de tarjeta ni
> identificadores escritos por el usuario."

## Entrada

La identidad viaja en el contexto de seguridad (JWT), **no** como argumento. Argumentos
opcionales de filtrado, todos no sensibles:

| Parámetro | Tipo | Obligatorio | Descripción |
|-----------|------|-------------|-------------|
| tipo | enum (`credito`\|`debito`) | no | Filtra por tipo de tarjeta si el cliente lo pide |

**Prohibido**: la tool NO define parámetros para número de tarjeta, id de cliente ni nombre de
titular. Un identificador en el mensaje del usuario no altera el conjunto consultado (TT2).

## Salida

`ResumenTarjeta[]` (ver [data-model.md](../data-model.md)) más el estado del resultado.

> ⚠️ **Iteración actual (gap SEC-003)**: `numero_tarjeta` (PAN) viaja **en claro**. No hay
> `referencia` opaca ni `numero_enmascarado`. Incumple FR-007; uso solo en entorno de prueba.

```json
{
  "resultado": "ok",
  "tarjetas": [
    {
      "numero_tarjeta": "4111-1111-1111-1234",
      "tipo": "credito",
      "marca": "visa",
      "moneda": "PEN",
      "estado": "activa",
      "compras_internet": true,
      "compras_extranjero": false
    }
  ]
}
```

Valores de `resultado`: `ok` | `sin_tarjetas` | `no_autenticado` | `error_origen`.
Valores de los flags: `true` (habilitado) | `false` (deshabilitado) | `null` (no disponible).

## Invariantes (verificables)

- **INV-T1 [SUSPENDIDA — SEC-003]**: El objetivo tras remediar es que la salida nunca contenga el
  número de tarjeta completo ni `sub` en claro (FR-007). Hoy NO se cumple por decisión de alcance.
- **INV-T2**: Toda tarjeta devuelta pertenece al `sub` del contexto (TT2, FR-005). **VIGENTE**
- **INV-T3**: Sin contexto válido, `resultado = no_autenticado` y no se llama al MCP (FR-006).
  **VIGENTE**
- **INV-T4**: Fallo del MCP/gateway/origen ⇒ `resultado = error_origen`, sin filtrar detalles
  técnicos (FR-012). **VIGENTE**
- **INV-T5**: Cada `ResumenTarjeta` reporta ambos flags (`compras_internet`,
  `compras_extranjero`) con valor `true`/`false`/`null`; la tool nunca omite un flag ni inventa
  un valor cuando el origen devuelve `null` (FR-003, FR-004). **VIGENTE**
- **INV-T6**: La tool es solo lectura: no expone parámetros ni acciones para activar/desactivar
  flags (FR-010). **VIGENTE**

## Nota de redacción (no forma parte del contrato de datos)

El tono amable y servicial y la conversión del resultado a lenguaje natural (incluido traducir
los flags a "habilitadas/deshabilitadas/no disponible") son responsabilidad del system prompt /
LLM (FR-008), no de la tool. La tool devuelve datos estructurados; el agente los redacta.
