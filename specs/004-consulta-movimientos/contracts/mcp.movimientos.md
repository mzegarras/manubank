# Contrato — MCP: operaciones `consultar_movimientos_cuenta` y `consultar_movimientos_tarjeta`

**Feature**: 004-consulta-movimientos | **Componentes**: `src/mcp_cuentas/`, `src/mcp_tarjetas/`

Dos operaciones nuevas publicadas por los MCP **ya existentes** (cuentas y tarjetas) en el MCP
Gateway. **No** se añaden targets: cada operación es una tool más del MCP que ya es target (D1). Son
los únicos componentes que hablan con el core (por red privada) con el JWT del usuario.

> ⚠️ **Iteración actual (gap SEC-004)**: estas operaciones **no usan el servicio de tokenización** y
> devuelven los datos **en claro**, incluidas la referencia del producto y la glosa. Incumple el
> Principio II / FR-009. La integración con tokenización se difiere a un módulo posterior.

## Autenticación y contexto

- Requiere **JWT de usuario** con claims `sub`, `azp`, `conversacionId`, propagado por el gateway
  sin alterar (feature 002, INV-G3). El contexto viaja en tokens firmados, nunca en el body.
- Tramo agente→gateway: credencial de aplicación exigida por el gateway (002). Tramo gateway→MCP:
  sin token de aplicación, apoyado en aislamiento de red (**SEC-002**, heredado).
- El MCP valida el JWT antes de operar; si no es válido ⇒ error de autenticación (el agente lo
  traduce a `no_autenticado`).

## Entrada

| Parámetro | Tipo | Obligatorio | Descripción |
|-----------|------|-------------|-------------|
| jwt_usuario | string (JWT firmado) | sí | Propagado por el gateway; de él se deriva el `sub` |
| anio | int | no | Año del periodo; si se da, `mes` también |
| mes | int | no | Mes 1–12; si se omiten `anio`/`mes` ⇒ mes actual (reloj inyectado) |
| tipo | enum | no | Cuenta: `ahorros`\|`corriente`. Tarjeta: `credito`\|`debito` |

La identidad y el producto NO se reciben como dato de negocio: se derivan del JWT (`sub`). (TM2)

## Procesamiento (orden obligatorio)

1. Validar JWT y extraer `sub`, `azp`, `conversacionId`. Si falla ⇒ auditar `no_autenticado` y
   devolver.
2. Resolver el periodo: si `anio`/`mes` faltan, usar el mes actual del reloj **inyectado** (`ahora`).
   Validar (`1 ≤ mes ≤ 12`, no futuro). Si es inválido ⇒ auditar `periodo_invalido` y devolver **sin
   llamar al core**.
3. Consultar el core **con el JWT del usuario** (solo movimientos del `sub`, filtro opcional `tipo`,
   del mes resuelto). Si el core falla ⇒ auditar `error_origen` y devolver.
4. Construir `ResumenMovimiento[]` con los datos **en claro** (SEC-004; sin tokenizar ni
   enmascarar), derivando `fecha`/`hora` de `fecha_hora`.
5. Escribir `RegistroAuditoria` (sin PII; `operacion`, `num_items`, `periodo = YYYY-MM`).
6. Devolver `resultado` (`ok` si hay movimientos, `sin_movimientos` si la lista está vacía) + el
   periodo efectivo + los movimientos.

## Salida

> ⚠️ Gap SEC-004: referencia del producto y `glosa` en claro.

```json
{
  "resultado": "ok",
  "periodo": {"anio": 2026, "mes": 11},
  "movimientos": [
    {
      "numero_tarjeta": "4111-1111-1111-1234",
      "fecha": "2026-11-05",
      "hora": "18:12",
      "glosa": "Netflix suscripcion",
      "moneda": "PEN",
      "importe": "-44.90",
      "saldo": "-1320.40"
    }
  ]
}
```

`resultado`: `ok` | `sin_movimientos` | `error_origen` | `periodo_invalido` (el caso de JWT inválido
se devuelve como error de autenticación del MCP, que el agente traduce a `no_autenticado`).

## Invariantes (verificables)

- **INV-MMV1 [SUSPENDIDA — SEC-004]**: Objetivo tras remediar: la respuesta no contiene la
  referencia del producto completa ni `sub` ni glosa en claro sin sanear. Hoy NO se cumple por
  decisión de alcance.
- **INV-MMV2**: Los movimientos provienen de la consulta al core con el JWT del usuario; no hay
  filtrado por identidad ni producto recibido como dato de negocio (TM2, TM3). **VIGENTE**
- **INV-MMV3**: El periodo por defecto es el **mes actual** (resuelto del reloj inyectado); un
  periodo inválido o futuro ⇒ `periodo_invalido` **sin** consultar el core (TM8, FR-006). **VIGENTE**
- **INV-MMV4**: Una consulta devuelve un **único mes calendario** (no rangos ni múltiples meses).
  **VIGENTE**
- **INV-MMV5**: Se escribe auditoría en todos los caminos (ok/sin_movimientos/error/periodo_invalido/
  no_autenticado) sin PII, con `operacion`, `num_items` y `periodo` (YYYY-MM) — nunca glosa/saldo/
  importe/referencia (TM7, FR-014). **VIGENTE**
- **INV-MMV6**: Cada `ResumenMovimiento` incluye `fecha`, `hora`, `glosa`, `moneda`, `importe`
  (cargo/abono con signo) y `saldo` (saldo resultante), sin transformar el signo del importe
  (FR-003). **VIGENTE**
- **INV-MMV7**: La operación es **solo lectura**; no muta estado del core ni de los movimientos
  (FR-011). **VIGENTE**
- **INV-MMV-TOK [DIFERIDA]**: El servicio de tokenización se invoca solo desde el MCP, por red
  privada, y nunca es target del gateway (TM4). Aplica al remediar SEC-004.
