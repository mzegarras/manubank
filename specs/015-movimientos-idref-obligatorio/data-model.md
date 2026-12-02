# Data Model: `id_ref` obligatorio en las consultas de movimientos

No hay entidades nuevas. Cambia la **obligatoriedad** de un parámetro de entrada y el **orden fijo** del
handler (se retira la bifurcación "sin selector ⇒ todos"). Fuente canónica de restricciones.

## Cambio de firma (tool del servidor MCP)

Aplica a `consultar_movimientos_cuenta_tool` (`src/mcp_cuentas/server.py`) y
`consultar_movimientos_tarjeta_tool` (`src/mcp_tarjetas/server.py`).

| Parámetro | Antes (`009`) | Ahora (`015`) |
|-----------|---------------|----------------|
| `jwt_usuario` | `str` (requerido, oculto al LLM) | igual |
| `id_ref` | `str \| None = None` (opcional) | **`str`** (requerido, sin default); **reordenado** tras `jwt_usuario` |
| `anio` | `int \| None = None` | igual |
| `mes` | `int \| None = None` | igual |
| `tipo` | `str \| None = None` | igual |
| `desde` | `int = 0` | igual |

Orden de la firma (para respetar la regla de Python de argumentos sin/ con default):
`(jwt_usuario, id_ref, anio=None, mes=None, tipo=None, desde=0)`.

Efecto en el schema visible al LLM (derivado por el MCP, menos `jwt_usuario`): `id_ref` aparece en
`required`. `anio`/`mes`/`tipo`/`desde` siguen opcionales.

## Cambio de firma (handler)

`consultar_movimientos_cuenta` / `consultar_movimientos_tarjeta`
(`src/mcp_*/handlers/consultar_movimientos.py`): el parámetro pasa de `id_ref: str | None = None` a
`id_ref: str` (requerido). La capa del servidor MCP ya garantiza su presencia; el handler valida
defensivamente el vacío.

## Orden fijo del handler (actualizado)

```
1. validar JWT                      → no_autenticado si falla
2. resolver y validar periodo       → periodo_invalido si futuro/ inválido
3. exigir id_ref                    → si ausente/vacío: no_pertenece (indistinguible), SIN tocar el core   [NUEVO]
4. resolver id_ref (tipo cuenta/tarjeta) contra el vault
      · ReferenciaNoValida          → no_pertenece (indistinguible)
      · TokenizacionNoDisponible    → error_origen
5. pertenencia aguas arriba (número resuelto ∈ productos del sub)
      · no pertenece                → no_pertenece (indistinguible)
6. consultar el core ACOTADO al número resuelto (nunca numero=None por esta vía)
7. ordenar por recencia + paginar (007), por producto
8. auditar (sin PII: operacion, num_items=total, periodo)
9. devolver {resultado, periodo, movimientos, total, desde, hay_mas, periodo_asumido}
```

Diferencia con `009`: desaparece la rama "`id_ref` ausente ⇒ saltar resolución/pertenencia y consultar
el core con `numero=None` (todos)". El paso 3 es nuevo y corta el flujo con `no_pertenece`.

## Estados (sin cambios)

`Resultado ∈ { ok | sin_movimientos | no_pertenece | no_autenticado | error_origen | periodo_invalido }`.
No se añaden estados. `no_pertenece` ahora también cubre el `id_ref` ausente/vacío.

## Invariantes de campo

- `id_ref`: cadena no vacía requerida. Vacía/ausente ⇒ `no_pertenece` (paso 3).
- El **número resuelto** nunca aparece en `datos` (uso interno, INV-M6 de `009`).
- Auditoría: nunca `id_ref` ni número; `num_items = total` del periodo (del producto consultado).
- Paginación (`007`): por producto, `desde<0⇒0`, `desde≥total⇒página vacía con ok`, `hay_mas`/`total`
  presentes, `periodo_asumido` cuando no se indicó mes.
