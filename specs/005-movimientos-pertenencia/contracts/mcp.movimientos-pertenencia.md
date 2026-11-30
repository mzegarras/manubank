# Contrato — MCP: pertenencia en `consultar_movimientos_cuenta` / `consultar_movimientos_tarjeta` (delta [005])

**Feature**: 005-movimientos-pertenencia | **Componentes**: `src/mcp_cuentas/`, `src/mcp_tarjetas/`

Actualiza el contrato de operaciones de `004` ([mcp.movimientos.md](../../004-consulta-movimientos/contracts/mcp.movimientos.md)). Solo se describen los **cambios**; lo no mencionado se mantiene. Sigue sin añadirse targets al gateway (D1/[004]).

## Cambio en la entrada

Se añade el parámetro **opcional** `numero`:

| Parámetro | Tipo | Obligatorio | Descripción |
|-----------|------|-------------|-------------|
| jwt_usuario | string (JWT) | sí | (igual que `004`) de él se deriva el `sub` y la pertenencia |
| numero | string | no | **[NUEVO 005]** Número del producto a consultar (selector). Ausente ⇒ todos los productos del `sub` |
| anio / mes / tipo | — | no | (igual que `004`) |

El `numero` es un selector; la identidad y la pertenencia se derivan **solo** del JWT (`sub`). (TP4)

## Procesamiento (orden obligatorio, actualizado)

1. Validar JWT y extraer `sub`, `azp`, `conversacionId`. Si falla ⇒ auditar `no_autenticado` y
   devolver.
2. Resolver y validar el periodo (`1 ≤ mes ≤ 12`, no futuro). Inválido ⇒ auditar `periodo_invalido`
   y devolver **sin** tocar el core.
3. **[NUEVO 005] Si `numero` está presente**: resolver los productos del usuario con el JWT
   (`cuentas_del_usuario` / `tarjetas_del_usuario`). Si el core falla ⇒ auditar `error_origen` y
   devolver. Si `normalizar_numero(numero)` **no** está entre los números (normalizados) de esos
   productos ⇒ auditar `no_pertenece` (sin el número) y devolver **sin** consultar movimientos.
4. Consultar el core con el JWT (solo movimientos del `sub`; si hay `numero`, acotados a ese
   producto; filtro opcional `tipo`; del mes resuelto). Si el core falla ⇒ auditar `error_origen`.
5. Construir `ResumenMovimiento[]` en claro (SEC-004).
6. Escribir `RegistroAuditoria` (sin PII; `operacion`, `resultado`, `num_items`, `periodo`).
7. Devolver `resultado` (`ok` / `sin_movimientos`) + periodo + movimientos.

La **validación de pertenencia precede** a toda consulta de movimientos del producto (paso 3 antes
del 4).

## Cambio en la salida

`resultado` ∈ `ok` | `sin_movimientos` | **`no_pertenece`** | `error_origen` | `periodo_invalido`
(JWT inválido ⇒ error de autenticación del MCP → el agente lo traduce a `no_autenticado`).

- `no_pertenece`: `movimientos = []`, sin atributos del recurso; idéntico para ajeno e inexistente.

## Invariantes (verificables)

- **INV-MP1**: La pertenencia del `numero` se decide por **membresía en los productos del `sub`**,
  resueltos aguas arriba con el JWT; nunca por el número recibido como dato de negocio (Principio III,
  TP1/TP4). **VIGENTE**
- **INV-MP2**: Un `numero` que no está entre los productos del usuario (ajeno **o** inexistente) ⇒
  `no_pertenece`, sin devolver movimientos ni atributos; la respuesta es **indistinguible** entre
  ambos casos (anti-enumeración, TP2, FR-004). **VIGENTE**
- **INV-MP3**: Un producto **propio** sin actividad en el periodo ⇒ `sin_movimientos`, estado
  **distinto** de `no_pertenece` (FR-006). **VIGENTE**
- **INV-MP4**: Orden del handler = JWT → periodo → pertenencia (si hay `numero`) → movimientos →
  auditar → devolver; la validación de pertenencia ocurre **antes** de consultar movimientos del
  producto. **VIGENTE**
- **INV-MP5**: Se audita en todos los caminos, incluido `no_pertenece`, **sin PII** y **sin el
  número** (solo `operacion`, `resultado`, `num_items=0`, `periodo`) (FR-009). **VIGENTE**
- **INV-MP6**: La comparación de números normaliza espacios/guiones (`normalizar_numero`) y **no**
  admite coincidencias parciales (TP2/D4). **VIGENTE**
- **INV-MP7**: Sin `numero` ⇒ comportamiento de `004` (movimientos de todos los productos del `sub`)
  (FR-010). **VIGENTE**
- **INV-MMV2 [de 004, reforzada]**: Los movimientos provienen de la consulta al core con el JWT; con
  `numero`, además, del producto validado como propio. **VIGENTE**
- Las demás invariantes de `004` (INV-MMV3 periodo, INV-MMV4 un mes, INV-MMV6 campos, INV-MMV7 solo
  lectura, INV-MMV5 auditoría sin PII) se mantienen. INV-MMV1 sigue **suspendida** por SEC-004;
  INV-MMV-TOK sigue **diferida**.
