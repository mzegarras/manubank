# Contrato (actualizado por `[015]`) — MCP de movimientos · `id_ref` obligatorio

Actualiza `contracts/mcp.movimientos-idref.md` de `009`. El `id_ref` pasa de **opcional** a
**requerido**; se retira la rama "sin selector ⇒ todos los productos". El resto de invariantes de
`009` (resolución en el MCP, taxonomía de excepciones, pertenencia, valor interno, auditoría, sin
estados nuevos) y la paginación de `007` **se conservan**.

## Invariantes del MCP (INV-M)

- **INV-M1 (id_ref requerido)**: la operación de movimientos **exige** `id_ref`. No existe consulta de
  movimientos sin selector. **Supersede** INV-M2 de `009` (que permitía omitirlo para "todos").
- **INV-M2 (ausente ⇒ no_pertenece)**: un `id_ref` ausente o vacío que llegue al handler ⇒
  `no_pertenece` **indistinguible**, **sin** consultar el core. No se activa el camino de "todos los
  productos" (eliminado).
- **INV-M3 (orden fijo)**: `validar JWT → periodo → exigir id_ref → resolver id_ref → pertenencia →
  core (acotado) → paginar → auditar → devolver`. El core **nunca** se consulta con `numero=None` por
  esta vía.
- **INV-M4 (resolución en el MCP)**: cuando llega un `id_ref`, el MCP lo resuelve contra el servicio de
  tokenización interno ANTES de consultar el core; el agente nunca resuelve (Principio X). *(= INV-M1
  de `009`.)*
- **INV-M5 (no-resolución indistinguible)**: un `id_ref` inexistente, de otra conversación, de otro
  tipo o **expirado** ⇒ `no_pertenece`, indistinguible entre sí, del producto ajeno **y del `id_ref`
  ausente** (INV-M2), sin consultar el core y sin revelar la causa.
- **INV-M6 (caída ≠ no válida)**: una caída del servicio de tokenización ⇒ `error_origen` (genérico),
  distinta de la no-resolución. *(= INV-M4 de `009`; taxonomía `ReferenciaNoValida` vs
  `TokenizacionNoDisponible`.)*
- **INV-M7 (pertenencia defensiva)**: tras resolver, el número real debe estar entre los productos del
  `sub` del JWT (`normalizar_numero`, igualdad completa); si no, `no_pertenece`. *(= INV-M5 de `009`.)*
- **INV-M8 (valor interno)**: el número resuelto se usa solo para pertenencia y para acotar el core;
  **nunca** aparece en la carga devuelta. *(= INV-M6 de `009`.)*
- **INV-M9 (auditoría sin PII)**: ningún registro contiene el `id_ref` ni el número resuelto; se
  mantienen `operacion`, `num_items` (= total del periodo del producto) y `periodo` (YYYY-MM). El
  intento con `id_ref` ausente/no resoluble se audita como `no_pertenece` sin el `id_ref`. *(= INV-M7
  de `009`.)*
- **INV-M10 (sin estados nuevos)**: resultado ∈ `ok | sin_movimientos | no_pertenece | no_autenticado |
  error_origen | periodo_invalido`.

## Taxonomía de resolución (cliente de tokenización) — sin cambios respecto a `009`

| Situación | Excepción del cliente | Estado del MCP |
|-----------|-----------------------|----------------|
| `id_ref` ausente / vacío (no llega al resolver) | — (corte previo, INV-M2) | `no_pertenece` |
| `id_ref` no resoluble (404 / inválido / expirado / ajeno) | `ReferenciaNoValida` | `no_pertenece` |
| servicio de tokenización caído / transporte | `TokenizacionNoDisponible` | `error_origen` |
| resuelve pero el número no pertenece al `sub` | — | `no_pertenece` |
