# Contrato — Consumidores del vault: campo `masked` de punta a punta `[010]`

Invariantes de los MCP (`INV-M*`) y del agente (`INV-A*`) afectados por el renombrado `mostrar →
masked` (FR-001b, SC-004). Revisan los de `[008]`.

## MCP de cuentas / tarjetas

- **INV-M3′** (revisado) — `ResumenCuenta` y `ResumenTarjeta` exponen `id_ref` (opaco) + `masked`
  (enmascarado), **no** `mostrar` ni el número/PAN en claro. El handler mapea el `masked` producido
  por el vault al campo `masked` del resumen.
  *Prueba*: `tests/contract/test_mcp_tarjetas_consultar_tarjetas.py` (set de `masked` con el formato
  por tipo), contract de cuentas análogo.

- **INV-M7** — Los flags de tarjeta (tri-estado) y el resto de la forma del resumen no cambian; solo
  se renombra el campo del valor enmascarado.
  *Prueba*: `tests/integration/test_consulta_tarjetas_flags.py` (clave `masked`).

## Agente (tools)

- **INV-A1′** (revisado) — La salida de `consultar_cuentas`/`consultar_tarjetas` entrega cada
  producto con `id_ref` + `masked` dentro de `datos`; NO aparece `mostrar` ni el número completo. La
  forma `{estado, mensaje, datos}` (Principio III) no cambia; no hay estados nuevos.
  *Prueba*: `tests/contract/test_agent_tool_consultar_*`, `tests/evals/estructurales/
  test_tokenizacion_salida.py` (asertan `c["masked"]`/`t["masked"]` y el formato por tipo).

- **INV-A2** — Las **descripciones** de las tools nombran `masked` (antes `mostrar`); el **system
  prompt** no se toca (Principio I). Cambiar descripciones y forma del resultado obliga a pasar el
  set de evals (Principio IX).
  *Prueba*: eval estructural de Principio I (prompt intacto) + evals de salida actualizados.

## Fuera de alcance (deuda anotada)

- El documento OpenAPI `tokenizacion.yaml` conserva los nombres antiguos; **no** es parte de SC-004
  (ver Asunciones del spec). Gap conocido para una feature futura de realineado del contrato
  documental.
