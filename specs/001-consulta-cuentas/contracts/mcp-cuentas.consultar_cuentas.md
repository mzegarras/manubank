# Contrato — MCP de Cuentas: operación `consultar_cuentas`

**Feature**: 001-consulta-cuentas | **Componente**: `src/mcp_cuentas/`

Operación publicada por el MCP de Cuentas **en el MCP Gateway**. Es el único componente que
habla con el core bancario (por red privada).

> ⚠️ **Iteración actual (gap SEC-001)**: esta operación **no usa el servicio de tokenización** y
> devuelve los datos **en claro**, incluido el número de cuenta completo. Incumple el
> Principio II / FR-005. La integración con tokenización se difiere a un módulo posterior.

## Autenticación y contexto

- Requiere **token de aplicación** (MCP registrado) + **JWT de usuario** con claims
  `sub`, `azp`, `conversacionId`. El contexto de seguridad viaja en tokens firmados, nunca en
  el body (consistente con `tokenizacion.yaml`).
- El MCP valida el JWT antes de operar; si no es válido ⇒ error de autenticación (el agente lo
  traduce a `no_autenticado`).

## Entrada

| Parámetro | Tipo | Obligatorio | Descripción |
|-----------|------|-------------|-------------|
| tipo | enum (`ahorros`\|`corriente`) | no | Filtro opcional |

La identidad NO se recibe por parámetro: se deriva del JWT (`sub`). (T2, Principio III)

## Procesamiento (orden obligatorio)

1. Validar JWT y extraer `sub`, `azp`, `conversacionId`.
2. Consultar el core bancario **con el JWT del usuario**; obtener solo las cuentas de ese `sub`.
3. Construir `ResumenCuenta[]` con los datos **en claro** (SEC-001; sin tokenizar ni enmascarar).
4. Escribir `RegistroAuditoria` (sin PII).
5. Devolver el resultado.

## Salida

> ⚠️ Gap SEC-001: `numeroCuenta` en claro.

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

`resultado`: `ok` | `sin_cuentas` | `error_origen` (el caso de JWT inválido se devuelve como
error de autenticación del MCP).

## Invariantes (verificables)

- **INV-M1 [SUSPENDIDA — SEC-001]**: Objetivo tras remediar: la respuesta no contiene
  `numeroCuenta` completo ni `sub` en claro. Hoy NO se cumple por decisión de alcance.
- **INV-M2**: Las cuentas provienen de la consulta al core con el JWT del usuario; no hay
  filtrado por identidad recibida en parámetros (T2, T3). **VIGENTE**
- **INV-M3 [DIFERIDA]**: Referencia opaca resoluble solo dentro de la terna
  (sub, azp, conversacionId) y que expira con la conversación (T6). Aplica al remediar SEC-001.
- **INV-M4 [DIFERIDA]**: El servicio de tokenización se invoca solo desde el MCP, por red
  privada (T4). Aplica al remediar SEC-001.
- **INV-M5**: Se escribe auditoría en todos los caminos (ok/sin_cuentas/error) sin PII (T7).
  **VIGENTE**
