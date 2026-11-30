# Research — Selector de movimientos por referencia opaca (`id_ref`) `[009]`

Fase 0. Decisiones y amenazas del incremento. Referencias a brechas por ID (`WARNING.MD`).

## D1 — Taxonomía de excepciones del resolver (clave)

- **Problema**: el requisito clarificado exige que un `id_ref` que **no resuelve** (inexistente,
  ajeno, de otro tipo, o **expirado**) termine en `no_pertenece`, mientras que una **caída** del
  servicio de tokenización termine en `error_origen`. Hoy (`008`) `TokenizacionHttp.resolver` captura
  `except Exception` y **colapsa ambos casos** en `TokenizacionNoDisponible`; y `TokenizacionFake.
  resolver` propaga `vault.TokenInvalido`. Son inconsistentes y no permiten el mapeo.
- **Decisión**: introducir en `src/shared/tokenizacion_cliente.py` una excepción propia
  **`ReferenciaNoValida`** (referencia no resoluble, indistinguible por diseño) separada de
  `TokenizacionNoDisponible` (fallo de transporte/servicio):
  - `TokenizacionHttp.resolver`: si la respuesta es **404 TOKEN_NO_VALIDO** ⇒ `ReferenciaNoValida`;
    cualquier otro fallo (timeout, conexión, 5xx, 403) ⇒ `TokenizacionNoDisponible`.
  - `TokenizacionFake.resolver`: traduce `vault.TokenInvalido` ⇒ `ReferenciaNoValida` (para que los
    tests y el modo fake se comporten igual que el real).
- **Rationale**: el handler necesita un contrato de excepciones **estable e independiente del
  transporte** para mapear correctamente; sin esto, con el cliente Http toda referencia inválida se
  vería como caída (`error_origen`), rompiendo la anti-enumeración y el UX clarificado.
- **Alternativas descartadas**: devolver `None`/lista con huecos en vez de excepción (mezcla el "no
  resuelve" con un valor válido vacío y obliga a chequear longitudes); reusar `TokenizacionNoDisponible`
  para todo (no cumple el mapeo clarificado).

## D2 — Mapeo de resultados y mensaje

- **Decisión**: en el handler de movimientos, cuando hay `id_ref`:
  - `ReferenciaNoValida` ⇒ `no_pertenece` (indistinguible; mismo estado que ajeno/inexistente de
    `005`), auditado **sin** el `id_ref`.
  - `TokenizacionNoDisponible` ⇒ `error_origen` (mensaje genérico, sin detalles técnicos).
  - Pertenencia fallida tras resolver ⇒ `no_pertenece` (igual que `005`).
- **Mensaje**: se ajusta el texto de `no_pertenece` en `shared/resultado.py` para que, además de "no
  se encontró ese producto", **invite a volver a consultar** cuentas/tarjetas (cubre el caso de
  referencia expirada sin afirmar que el producto no exista, y sigue sin distinguir la causa). Cambio
  de texto ⇒ gate de evals (Principio IX). Aplica por igual al `no_pertenece` de `005`.
- **Rationale**: sin estados nuevos (Principio III); una sola respuesta indistinguible
  (anti-enumeración); mensaje accionable para el cliente.

## D3 — Renombre `numero` → `id_ref` (supersede `005`)

- **Decisión**: el selector opcional pasa de `numero: str|None` (número en claro, `005`) a
  `id_ref: str|None` (referencia opaca) en las **cuatro** capas: tool del agente (`EntradaConsultar
  MovimientosCuenta/Tarjeta`), cliente MCP (`mcp_*_http.py`), tool del servidor MCP
  (`consultar_movimientos_*_tool`) y handler. **Supersede** la convención de `005`.
- **Rationale**: tras `008` el agente ya no posee el número en claro; mantener `numero` sería
  inservible y reabriría la entrada de PII. El `id_ref` es el único selector que el agente puede
  aportar.
- **Alternativas descartadas**: aceptar ambos (`numero` y `id_ref`) — reabre PII de entrada y duplica
  caminos; mantener solo `numero` — imposible (el agente no lo tiene).

## D4 — Pertenencia defensiva tras resolver

- **Decisión**: tras resolver el `id_ref` al número real, se **mantiene** la validación de pertenencia
  de `005` (el número resuelto debe estar entre `cuentas_del_usuario`/`tarjetas_del_usuario` del JWT)
  antes de consultar movimientos.
- **Rationale**: defensa en profundidad y coherente con `tokenizacion.yaml` ("el sistema que ejecuta
  la operación revalida la pertenencia"). Aunque resolver dentro de la conversación ya implica que el
  valor es del cliente (se tokenizó de su propia lista), no se confía en ello como única barrera.
- **Nota**: el aislamiento por partición del vault ya evita resolver referencias ajenas; la
  pertenencia aquí es la segunda barrera.

## D5 — `tipo` por tool y `id_ref` del tipo equivocado

- **Decisión**: `consultar_movimientos_cuenta` resuelve con `tipo="cuenta"`;
  `consultar_movimientos_tarjeta` con `tipo="tarjeta"`. Un `id_ref` del tipo equivocado (p. ej. uno de
  tarjeta en la tool de cuenta) **resuelve** (el vault no acopla el valor al tipo) pero su número
  **no** estará entre las cuentas del cliente ⇒ `no_pertenece`. Observable: indistinguible.
- **Rationale**: el resultado es el correcto (indistinguible) sin lógica especial. En modo de scope
  estricto (futuro), el scope por tipo lo rechazaría antes (403 ⇒ `TokenizacionNoDisponible` ⇒
  `error_origen`); en el entorno de prueba el scope no se verifica (SEC-005), así que gana la
  pertenencia.

## D6 — Rendimiento y SEC-005

- **Decisión**: con selector, se añade **un** round-trip MCP→vault (resolución) antes de la consulta
  al core; hereda el objetivo de `008` (p95 < 50 ms por operación de tokenización). Sin selector, sin
  coste. No se añade objetivo nuevo.
- **SEC-005**: la resolución desde los MCP de movimientos cae bajo la misma brecha aceptada
  (MCP→vault sin token de aplicación verificado en prueba, apoyo en red privada). Se anota en su ficha.

## Threat Model del incremento (deltas)

| ID | Amenaza | Vector | Mitigación |
|----|---------|--------|------------|
| TM-R1 | Enumeración por el selector | Sondear `id_ref` para distinguir válido/ajeno/expirado | Respuesta única `no_pertenece` para toda no-resolución y para ajeno (D2); auditar sin el `id_ref` |
| TM-R2 | Fuga del número resuelto al LLM | El handler devuelve el valor real | El valor resuelto es interno; nunca entra en `datos` (FR-003) |
| TM-R3 | Resolución cruzada entre conversaciones | Usar un `id_ref` de otra conversación | Aislamiento por partición del vault (`008`); no resuelve ⇒ `no_pertenece` |
| TM-R4 | Caída del vault tratada como "sin datos"/"no pertenece" engañoso | Confundir caída con referencia inválida | Taxonomía D1: caída ⇒ `error_origen`; referencia inválida ⇒ `no_pertenece` |
| TM-R5 | PII en auditoría | Registrar el `id_ref` o el número resuelto | Auditoría sin PII: solo `operacion`/`num_items`/`periodo` (FR-007) |
| TM-R6 | El `id_ref` como prueba de propiedad | Confiar en que "tiene el id_ref" ⇒ es suyo | Pertenencia aguas arriba con el número resuelto (D4, Principios IV/V) |

## Brechas afectadas

- **SEC-004** → sigue **Abierta**; nota aditiva `[009]`: el selector de entrada pasa a `id_ref` opaco
  (mejora la entrada), pero la salida de movimientos sigue en claro.
- **SEC-005** → se extiende a la resolución en los MCP de movimientos (misma clase, solo prueba).
