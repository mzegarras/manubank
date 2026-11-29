# Contrato — Tool del agente: `consultar_cuentas`

**Feature**: 001-consulta-cuentas | **Componente**: `src/agent/tools/consultar_cuentas.py`

Única tool expuesta por el agente LangChain a Claude en este módulo. El LLM decide invocarla
cuando el cliente pide información de sus cuentas. La tool es un **cliente del MCP de Cuentas
vía MCP Gateway**; no accede al core ni al servicio de tokenización.

## Descripción expuesta al LLM

> "Consulta las cuentas del cliente autenticado y devuelve un resumen (tipo, moneda, saldo
> disponible, estado y un número enmascarado). Úsala cuando el cliente pida ver sus cuentas o
> su saldo. No recibe ni acepta números de cuenta ni identificadores escritos por el usuario."

## Entrada

La identidad viaja en el contexto de seguridad (JWT), **no** como argumento. Argumentos
opcionales de filtrado, todos no sensibles:

| Parámetro | Tipo | Obligatorio | Descripción |
|-----------|------|-------------|-------------|
| tipo | enum (`ahorros`\|`corriente`) | no | Filtra por tipo de cuenta si el cliente lo pide |

**Prohibido**: la tool NO define parámetros para número de cuenta, id de cliente ni nombre de
titular. Un identificador en el mensaje del usuario no altera el conjunto consultado (T2).

## Salida

`ResumenCuenta[]` (ver [data-model.md](../data-model.md)) más el estado del resultado.

> ⚠️ **Iteración actual (gap SEC-001)**: `numeroCuenta` viaja **en claro**. No hay `referencia`
> opaca ni `numeroEnmascarado`. Incumple FR-005; uso solo en entorno de prueba.

```json
{
  "resultado": "ok",
  "cuentas": [
    {
      "numeroCuenta": "0011-2233-4455-1234",
      "tipo": "ahorros",
      "moneda": "PEN",
      "saldoDisponible": 1530.75,
      "estado": "activa"
    }
  ]
}
```

Valores de `resultado`: `ok` | `sin_cuentas` | `no_autenticado` | `error_origen`.

## Invariantes (verificables)

- **INV-1 [SUSPENDIDA — SEC-001]**: El objetivo tras remediar es que la salida nunca contenga
  número de cuenta completo ni `sub` en claro (FR-005). Hoy NO se cumple por decisión de alcance.
- **INV-2**: Toda cuenta devuelta pertenece al `sub` del contexto (T2, FR-003). **VIGENTE**
- **INV-3**: Sin contexto válido, `resultado = no_autenticado` y no se llama al MCP (FR-004).
  **VIGENTE**
- **INV-4**: Fallo del MCP/origen ⇒ `resultado = error_origen`, sin filtrar detalles técnicos
  (FR-009). **VIGENTE**

## Nota de redacción (no forma parte del contrato de datos)

El tono amable y servicial y la conversión del resultado a lenguaje natural son
responsabilidad del system prompt / LLM (FR-006), no de la tool. La tool devuelve datos
estructurados; el agente los redacta.
