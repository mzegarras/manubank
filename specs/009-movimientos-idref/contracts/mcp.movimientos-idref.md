# Contrato (actualizado por `[009]`) — MCP de movimientos · selector por `id_ref`

Actualiza `contracts/mcp.movimientos-pertenencia.md` de `005`. Cambia el selector (de `numero` en
claro a `id_ref` opaco) y añade el paso de **resolución** en el MCP. El resto del orden fijo, la
paginación (`007`) y los estados **no cambian**.

## Invariantes del MCP (INV-M)

- **INV-M1 (resolución en el MCP)**: cuando llega `id_ref`, el MCP lo **resuelve** contra el servicio
  de tokenización (interno) ANTES de consultar el core; el agente nunca resuelve (Principio X).
- **INV-M2 (orden fijo)**: `validar JWT → periodo → resolver id_ref → pertenencia → core → paginar →
  auditar → devolver`. El `id_ref` ausente salta el paso de resolución y pertenencia (todos los
  productos).
- **INV-M3 (no-resolución indistinguible)**: un `id_ref` inexistente, de otra conversación, de otro
  tipo o **expirado** ⇒ `no_pertenece`, **indistinguible** entre sí y de un producto ajeno, sin
  consultar el core y sin revelar la causa.
- **INV-M4 (caída ≠ no válida)**: una caída del servicio de tokenización ⇒ `error_origen` (genérico),
  **distinta** de la no-resolución. (Se apoya en la taxonomía `ReferenciaNoValida` vs
  `TokenizacionNoDisponible`.)
- **INV-M5 (pertenencia defensiva)**: tras resolver, el número real debe estar entre los productos del
  `sub` del JWT (`normalizar_numero`, igualdad completa); si no, `no_pertenece`. El `id_ref`/número no
  es prueba de propiedad (Principios IV/V).
- **INV-M6 (valor interno)**: el número resuelto se usa solo para pertenencia y para acotar el core;
  **nunca** aparece en la carga devuelta.
- **INV-M7 (auditoría sin PII)**: ningún registro contiene el `id_ref` ni el número resuelto; se
  mantienen `operacion`, `num_items` (= total del periodo) y `periodo` (YYYY-MM). El intento con
  `id_ref` no resoluble se audita como `no_pertenece` sin el `id_ref`.
- **INV-M8 (sin estados nuevos)**: resultado ∈ `ok | sin_movimientos | no_pertenece | no_autenticado |
  error_origen | periodo_invalido`.

## Taxonomía de resolución (cliente de tokenización)

| Situación | Excepción del cliente | Estado del MCP |
|-----------|-----------------------|----------------|
| `id_ref` no resoluble (404 / inválido / expirado / ajeno) | `ReferenciaNoValida` | `no_pertenece` |
| servicio de tokenización caído / transporte | `TokenizacionNoDisponible` | `error_origen` |
| resuelve pero el número no pertenece al `sub` | — | `no_pertenece` |
