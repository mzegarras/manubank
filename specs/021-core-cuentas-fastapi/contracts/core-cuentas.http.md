# Contrato HTTP — Core de Cuentas (`src/core_cuentas/server.py`)

Contrato **exacto** que consume `src/mcp_cuentas/clients/core_cuentas.py::CoreCuentasHttp`. El core se
adapta a este cliente (FR-025): no se inventan rutas ni códigos nuevos. Invariantes del servidor:
`INV-CR*`. La base URL interna es `http://core-cuentas:9004` (sin puerto de host).

## 0. Autenticación (resource server OBO) — INV-CR1..CR3

- Toda petición llega con `Authorization: Bearer <token>`.
- **Modo real** (gated por `MANUBANK_APP_TOKEN_AUDIENCE=manubank-core`): el core verifica el token como
  **resource server** (firma/iss/exp vía JWKS + `aud=manubank-core` + `scope` de la capacidad) **antes**
  de tocar la BD, **fail-closed**. La identidad (`sub`) se lee del token verificado.
- **Modo prueba** (sin esa env, suite offline / `MANUBANK_AUTH_FAKE=true`): verifica firma si hay OIDC,
  pero no exige aud/scope (apoyo en red privada), como el vault/MCP en [018].

| Fallo | Respuesta |
|-------|-----------|
| Token ausente/ilegible/firma inválida/expirado | **401** |
| `aud` ≠ `manubank-core` (passthrough/audiencia ajena) — INV-CR2 | **401** |
| `scope` de la capacidad ausente — INV-CR3 | **403** |

Scopes por capacidad: `core:cuentas:leer`, `core:cuentas:movimientos:leer`, `core:pagos:registrar`,
`core:pagos:capturar`, `core:pagos:cancelar`.

## 1. GET /cuentas — consultar cuentas (scope `core:cuentas:leer`)

- **Query**: `tipo` (opcional: `ahorros|corriente`).
- **200** → lista JSON de cuentas del `sub`:
  ```json
  [{"numero_cuenta":"0011-2233-4455-1234","tipo":"ahorros","moneda":"PEN",
    "saldo_disponible":"1530.75","estado":"activa"}]
  ```
- Cliente sin cuentas ⇒ **200 `[]`** (no error). — INV-CR4
- Pertenencia por `sub`; nunca devuelve cuentas de otro titular. — INV-CR5

## 2. GET /cuentas/movimientos — consultar movimientos (scope `core:cuentas:movimientos:leer`)

- **Query**: `anio` (int, req), `mes` (int 1-12, req), `tipo` (opc), `numero` (opc, acota a una cuenta).
- **200** → lista JSON de movimientos del mes para las cuentas del `sub`:
  ```json
  [{"numero_cuenta":"0011-2233-4455-1234","fecha_hora":"2026-11-03T09:41:00",
    "glosa":"Supermercado Metro Lima","moneda":"PEN","importe":"-120.50","saldo":"1410.25",
    "id_tx":null}]
  ```
- Mes sin movimientos ⇒ **200 `[]`**. — INV-CR6
- `numero` que no pertenece al `sub` ⇒ **200 `[]`** (no expone cuenta ajena). — INV-CR7
- `importe` con signo (negativo=cargo). El core NO sanea la glosa (eso es del MCP).

## 3. POST /cuentas/pagos/reservas — registrar reserva (scope `core:pagos:registrar`)

- **Headers**: `Idempotency-Key: <payment_id>`.
- **Body**: `{payment_id, origen, beneficiario, importe, moneda, concepto}`.
- **200** → `{"reserva_ref":"RSV-0001"}`.
- **409** si `saldo_disponible(origen) < importe` (fondos insuficientes) — INV-CR8 / INV-C3.
- Idempotente: mismo `payment_id` ⇒ misma `reserva_ref`, una sola fila — INV-C5.
- **No** debita saldo (INV-C2); valida pertenencia del origen (origen ajeno/inexistente ⇒ 4xx ⇒ cliente
  lo trata como `CoreNoDisponible`).

## 4. POST /cuentas/pagos/reservas/{payment_id}/captura — capturar (scope `core:pagos:capturar`)

- **Headers**: `X-Transaction-Token: <token>` (no vacío, INV-C10), `Idempotency-Key: <payment_id>`.
- **200** → `{"folio":"PAY-0001"}`.
- Ejecuta con la **instrucción guardada** (INV-C7); ignora cualquier dato reenviado.
- Revalida fondos en transacción; insuficiente ⇒ **409** (INV-C9) sin debitar.
- Reserva `expirada` (TTL, INV-C8) / `cerrada` / inexistente ⇒ **4xx** ⇒ cliente `CoreNoDisponible`.
- Idempotente: reserva ya `capturada` ⇒ mismo `folio`, sin re-debitar (INV-C6).
- Sin `X-Transaction-Token` ⇒ **4xx** (no captura).

## 5. POST /cuentas/pagos/reservas/{payment_id}/cancelacion — cancelar (scope `core:pagos:cancelar`)

- **Headers**: `Idempotency-Key: <payment_id>`.
- **2xx** (idempotente): cierra una reserva `registrada`; no-op si ya `capturada`/`cerrada`/inexistente.
  Sin fondos retenidos ⇒ no hay importe que devolver (FR-020).

## 6. Fuera de alcance

- **POST /cuentas/pagos** (pago directo sin reserva, legacy [019]): **NO** se implementa (FR-025b; es
  código muerto en el MCP — nadie llama a `CoreCuentasHttp.pagar`). Si se invocara, **404**.

## 7. Invariante de frontera (Principio X) — INV-CR9

El core **no** aparece como `target` en `gateway/agentgateway/config.yaml` ni expone puerto de host; solo
es alcanzable por `mcp-cuentas` en la red privada `manubank-core`. La eval estructural del Gateway debe
seguir verde (ningún target apunta al core).
