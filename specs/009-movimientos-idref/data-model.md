# Data Model — Selector de movimientos por `id_ref` `[009]`

Fuente canónica de los cambios de campo y del orden del handler. No hay entidades de datos nuevas;
el cambio es de **parámetro de selección** y de **flujo**.

## 1. Cambio de parámetro (supersede `005`)

En las **cuatro** capas, el selector opcional cambia de nombre y semántica:

| Capa | Antes (`005`) | Ahora (`009`) |
|------|---------------|---------------|
| Tool del agente (`EntradaConsultarMovimientosCuenta`/`…Tarjeta`) | `numero: str \| None` (número en claro) | `id_ref: str \| None` (referencia opaca) |
| Cliente MCP (`mcp_cuentas_http`/`mcp_tarjetas_http`) | reenvía `numero` | reenvía `id_ref` |
| Tool del servidor MCP (`consultar_movimientos_*_tool`) | `numero: str \| None` | `id_ref: str \| None` |
| Handler (`consultar_movimientos_cuenta`/`…tarjeta`) | `numero: str \| None` | `id_ref: str \| None` + `tokenizador: ClienteTokenizacion` |

- `id_ref` sigue siendo **opcional**; sin él, comportamiento de `007` (todos los productos del
  periodo).
- `desde` (paginación `007`) y `anio`/`mes`/`tipo` no cambian.

## 2. Taxonomía de excepciones del cliente de tokenización (`shared/tokenizacion_cliente.py`)

| Excepción | Cuándo | Mapeo en el handler |
|-----------|--------|----------------------|
| `ReferenciaNoValida` (NUEVA) | `id_ref` inexistente/ajeno/otro tipo/expirado (Http: 404 TOKEN_NO_VALIDO; Fake: traduce `vault.TokenInvalido`) | `no_pertenece` (indistinguible) |
| `TokenizacionNoDisponible` (existente) | caída/transporte/5xx/403/timeout | `error_origen` |

`resolver(jwt_usuario, tipo, id_refs)` devuelve `list[str]` (valores en claro) solo si **todos**
resuelven; si no, lanza `ReferenciaNoValida`.

## 3. Orden fijo del handler de movimientos (ACTUALIZADO)

```
1. validar JWT                                   ← sin cambios
2. resolver y validar el periodo                 ← sin cambios (periodo_invalido si futuro/ inválido)
3. si hay id_ref:                                ← NUEVO ([009])
     3a. resolver id_ref → numero_real (tokenizador.resolver, tipo del tool)
          - ReferenciaNoValida        ⇒ no_pertenece (auditar sin id_ref) y return
          - TokenizacionNoDisponible  ⇒ error_origen (auditar) y return
     3b. validar pertenencia aguas arriba: normalizar_numero(numero_real) ∈ productos del sub
          - si no  ⇒ no_pertenece (auditar sin número) y return   (defensa en profundidad, 005)
4. consultar el core (con JWT; si hay id_ref, acotado a numero_real ya validado)
5. ordenar por recencia + paginar (007)          ← sin cambios
6. auditar sin PII (operacion, num_items, periodo); NUNCA id_ref ni número
7. devolver {estado, mensaje, datos} + metadatos de paginación
```

- Estados (sin cambios): `ok | sin_movimientos | no_pertenece | no_autenticado | error_origen |
  periodo_invalido`. **No** se añaden estados nuevos.
- El `numero_real` resuelto se usa solo internamente (pasos 3b y 4); **nunca** en `datos`.

## 4. Mensaje de `no_pertenece` (`shared/resultado.py`) — AJUSTADO

Capacidad `movimientos`, estado `no_pertenece`: el texto se amplía para **invitar a volver a
consultar** cuentas/tarjetas (cubre ajeno/inexistente y referencia expirada sin distinguir la causa).
Cambio de texto ⇒ gate de evals (Principio IX). Sin cambios en otros estados.

## 5. Reglas de validación / invariantes de campo

- `id_ref`: cadena opaca; si no resuelve ⇒ `no_pertenece` (nunca se revela por qué). No se compara
  por prefijo ni parcialmente; la validez la decide el vault.
- `numero_real`: nunca se expone al agente; nunca se audita; se compara por `normalizar_numero`
  (igualdad completa, sin coincidencias parciales — `005`).
- Resolución acotada a la conversación (partición `sub`+`azp`+`conversacionId`), garantizada por el
  vault de `008`.
