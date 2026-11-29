# Data Model: Consulta de Tarjetas (MCP de Tarjetas)

**Feature**: 003-mcp-tarjetas | **Date**: 2026-11-29

Modela solo lo que esta feature necesita. Marca explícitamente qué campos son **sensibles**
(viven únicamente dentro del MCP) y cuáles son **expuestos** (pueden llegar al contexto del
LLM). Regla transversal: ningún campo sensible en claro debe cruzar del MCP hacia el agente
(hoy suspendida para el PAN por SEC-003).

## Entidad: ContextoDeSeguridad (reutilizada de `shared/seguridad`)

Identidad firmada de la conversación. Fuente: JWT de usuario. No se construye desde el mensaje.
Idéntica a la de 001 (terna `sub` / `azp` / `conversacionId`); se valida (firma + vigencia)
antes de cualquier consulta (FR-006). Ver `specs/001-consulta-cuentas/data-model.md`.

## Entidad: Tarjeta (vista interna del MCP)

Representación completa que el MCP recibe del core. **No sale del MCP tal cual.**

| Campo | Tipo | Sensible | Notas |
|-------|------|----------|-------|
| numero_tarjeta | string | sí | PAN completo. Nunca debería exponerse al agente/LLM |
| tipo | enum | no | `credito` \| `debito` |
| marca | string | no | Red/marca: p. ej. `visa`, `mastercard`, `amex` |
| moneda | string | no | ISO 4217, p. ej. `PEN`, `USD` |
| estado | enum | no | `activa` \| `bloqueada` \| `vencida` \| `cancelada` |
| compras_internet | bool \| None | no | Flag de compras por internet (None = no informado) |
| compras_extranjero | bool \| None | no | Flag de compras en el extranjero (None = no informado) |

## Entidad: ResumenTarjeta (vista expuesta → agente/LLM)

Lo único que la tool devuelve al agente. Derivada de `Tarjeta` por el MCP.

> ⚠️ **Iteración actual (gap SEC-003)**: por decisión del usuario, esta vista viaja **en claro**,
> incluido `numero_tarjeta` (PAN) completo. No hay token opaco ni enmascarado. Esto incumple el
> Principio II / FR-007 y es la brecha registrada SEC-003. Los flags NO son sensibles.

| Campo | Tipo | Sensible | Origen |
|-------|------|----------|--------|
| numero_tarjeta | string | **sí (expuesto — SEC-003)** | Copia directa del core, EN CLARO |
| tipo | enum | no | Copia directa |
| marca | string | no | Copia directa |
| moneda | string | no | Copia directa |
| estado | enum | no | Copia directa |
| compras_internet | bool \| None | no | Copia directa (True=habilitado, False=deshabilitado, None=no disponible) |
| compras_extranjero | bool \| None | no | Copia directa (True=habilitado, False=deshabilitado, None=no disponible) |

**Invariante de seguridad (OBJETIVO tras remediar, NO vigente ahora)**: `ResumenTarjeta` deberá
NO contener `numero_tarjeta` completo ni `sub`, sustituyéndolos por `referencia` (token opaco) y
`numero_enmascarado` (`****1234`). Hoy esta invariante está **suspendida** por SEC-003; se
restaura al integrar la tokenización. Los flags permanecen expuestos (no son sensibles).

## Entidad: RegistroAuditoria (auditoría neutra de capacidad — `shared/auditoria.py`)

Traza de cada consulta. Sin PII en claro (FR-013). Generalizada para servir a cualquier
capacidad (ver research D3).

| Campo | Tipo | Notas |
|-------|------|-------|
| sub_ref | string | Referencia NO reversible del `sub` (hash), nunca el `sub` en claro |
| conversacion_id | string | No sensible |
| timestamp | datetime | Momento de la consulta (inyectado, ISO-8601) |
| operacion | string | `consultar_tarjetas` (o `consultar_cuentas`, etc.) |
| resultado | enum | `ok` \| `sin_cuentas` \| `sin_tarjetas` \| `no_autenticado` \| `error_origen` |
| num_items | int | Conteo de ítems devueltos (tarjetas/cuentas), no los datos |

> El campo antes llamado `num_cuentas` se renombra a `num_items` (neutro). Se actualiza el sitio
> de llamada del MCP de Cuentas y sus pruebas.

## Transiciones de estado de la consulta

```text
Petición del cliente
  → [contexto válido?] --no--> resultado = no_autenticado (pide login, cortés)
        │ sí
  → MCP consulta core con JWT
        → [tarjetas del cliente] --vacío--> resultado = sin_tarjetas (mensaje cortés)
        → [fallo origen] ----------------> resultado = error_origen (reintentar, cortés)
        → [tarjetas encontradas] --------> ResumenTarjeta[] EN CLARO (SEC-003) + flags → ok
  → siempre: escribir RegistroAuditoria (sin PII)
```

## Reglas de validación

- `tipo` ∈ {`credito`, `debito`}; `estado` ∈ {`activa`, `bloqueada`, `vencida`, `cancelada`}.
- Filtro opcional por `tipo`; cualquier otro filtro (número, nombre, id) **no existe** como
  parámetro (TT2, Principio III).
- `compras_internet` / `compras_extranjero`: tri-estado `True`/`False`/`None`; el agente nunca
  asume un valor cuando es `None`.
