# Data Model: Consulta de Cuentas (Agente Bancario)

**Feature**: 001-consulta-cuentas | **Date**: 2026-11-28

Modela solo lo que esta feature necesita. Marca explícitamente qué campos son **sensibles**
(viven únicamente dentro del MCP) y cuáles son **expuestos** (pueden llegar al contexto del
LLM). Regla transversal: ningún campo sensible en claro cruza del MCP hacia el agente.

## Entidad: ContextoDeSeguridad

Identidad firmada de la conversación. Fuente: JWT de usuario. No se construye desde el mensaje.

| Campo | Tipo | Sensible | Notas |
|-------|------|----------|-------|
| sub | string | sí (no exponer en claro) | Identificador del cliente autenticado |
| azp | string | no | App agéntica autorizada |
| conversacionId | string | no | Acota vigencia de tokens y auditoría |

**Reglas**: debe validarse (firma + vigencia) antes de cualquier consulta (FR-004). La terna
(sub, azp, conversacionId) es la clave de aislamiento de los tokens (T6).

## Entidad: Cliente

Dueño de las cuentas. No se materializa en esta feature; se referencia por `ContextoDeSeguridad`.

| Campo | Tipo | Sensible | Notas |
|-------|------|----------|-------|
| sub | string | sí | Igual al `sub` del contexto |

## Entidad: Cuenta (vista interna del MCP)

Representación completa que el MCP recibe del core. **No sale del MCP tal cual.**

| Campo | Tipo | Sensible | Notas |
|-------|------|----------|-------|
| numeroCuenta | string | sí | Número completo. Nunca se expone al agente/LLM |
| tipo | enum | no | `ahorros` \| `corriente` \| (otros del core) |
| moneda | string | no | ISO 4217, p. ej. `PEN`, `USD` |
| saldoDisponible | decimal | no* | Monto disponible (*ver nota) |
| estado | enum | no | `activa` \| `bloqueada` \| `inactiva` \| `cerrada` |

(*) El saldo es dato de negocio no identificador; se expone al agente para responder al cliente,
pero NO se registra en claro en auditoría (D7).

## Entidad: ResumenCuenta (vista expuesta → agente/LLM)

Lo único que la tool devuelve al agente. Derivada de `Cuenta` por el MCP.

> ⚠️ **Iteración actual (gap SEC-001)**: por decisión del usuario, esta vista viaja **en claro**,
> incluido `numeroCuenta` completo. No hay token opaco ni enmascarado. Esto incumple el
> Principio II / FR-005 y es la brecha registrada SEC-001.

| Campo | Tipo | Sensible | Origen |
|-------|------|----------|--------|
| numeroCuenta | string | **sí (expuesto — SEC-001)** | Copia directa del core, EN CLARO |
| tipo | enum | no | Copia directa |
| moneda | string | no | Copia directa |
| saldoDisponible | decimal | no | Copia directa |
| estado | enum | no | Copia directa |

**Invariante de seguridad (OBJETIVO tras remediar, NO vigente ahora)**: `ResumenCuenta` deberá NO
contener `numeroCuenta` completo ni `sub`, sustituyéndolos por `referencia` (token opaco) y
`numeroEnmascarado`. Hoy esta invariante está **suspendida** por SEC-001; se restaura al integrar
la tokenización.

## Entidad: RegistroAuditoria

Traza de cada consulta. Sin PII en claro (FR-010, D7).

| Campo | Tipo | Notas |
|-------|------|-------|
| subRef | string | Referencia no reversible del `sub` (hash/token), no el `sub` en claro |
| conversacionId | string | No sensible |
| timestamp | datetime | Momento de la consulta |
| operacion | string | `consultar_cuentas` |
| resultado | enum | `ok` \| `sin_cuentas` \| `no_autenticado` \| `error_origen` |
| numCuentas | int | Conteo, no los datos |

## Transiciones de estado de la consulta

```text
Petición del cliente
  → [contexto válido?] --no--> resultado = no_autenticado (pide login, cortés)
        │ sí
  → MCP consulta core con JWT
        → [cuentas del cliente] --vacío--> resultado = sin_cuentas (mensaje cortés)
        → [fallo origen] --------------> resultado = error_origen (reintentar, cortés)
        → [cuentas encontradas] -------> ResumenCuenta[] EN CLARO (SEC-001) → resultado = ok
  → siempre: escribir RegistroAuditoria (sin PII)
```
