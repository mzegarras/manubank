# Contrato HTTP — Core de Tarjetas (`src/core_tarjetas/server.py`)

Contrato **exacto** que consume `src/mcp_tarjetas/clients/core_tarjetas.py::CoreTarjetasHttp`. El core se
adapta a este cliente (FR-014): no se inventan rutas ni códigos nuevos. Invariantes del servidor:
`INV-CT*` (ver `data-model.md`). La base URL interna es `http://core-tarjetas:9001` (sin puerto de
host). **Solo lectura** (FR-015): no hay endpoints de escritura.

## 0. Autenticación (resource server OBO) — INV-CT2

- Toda petición llega con `Authorization: Bearer <token>`.
- **Modo real** (gated por `MANUBANK_APP_TOKEN_AUDIENCE=manubank-core-tarjetas`): el core verifica el
  token como **resource server** (firma/iss/exp vía JWKS + `aud=manubank-core-tarjetas` + `scope` de la
  capacidad) **antes** de tocar la BD, **fail-closed**. La identidad (`sub`) se lee del token verificado.
- **Modo prueba / fallback relajado** (sin esa env, suite offline / `MANUBANK_AUTH_FAKE=true`): verifica
  firma si hay OIDC, pero no exige `aud`/scope (apoyo en red privada), como el core de cuentas en el demo
  (SEC-017). Ver `research.md` D4/D6.

| Fallo | Respuesta |
|-------|-----------|
| Token ausente/ilegible/firma inválida/expirado | **401** |
| `aud` ≠ `manubank-core-tarjetas` (passthrough/audiencia ajena) | **401** |
| `scope` de la capacidad ausente | **403** |

Scopes por capacidad: `core:tarjetas:leer`, `core:tarjetas:movimientos:leer`.

## 1. GET /tarjetas — consultar tarjetas (scope `core:tarjetas:leer`)

- **Query**: `tipo` (opcional: `credito|debito`).
- **200** → lista JSON de tarjetas del `sub`:
  ```json
  [{"numero_tarjeta":"4111-1111-1111-4321","tipo":"credito","marca":"visa","moneda":"PEN",
    "estado":"activa","compras_internet":true,"compras_extranjero":false},
   {"numero_tarjeta":"5500-0000-0000-6789","tipo":"debito","marca":"mastercard","moneda":"USD",
    "estado":"activa","compras_internet":false,"compras_extranjero":null}]
  ```
- Cliente sin tarjetas ⇒ **200 `[]`** (no error). — INV-CT3
- Pertenencia por `sub`; nunca devuelve tarjetas de otro titular. — INV-CT1
- `compras_internet`/`compras_extranjero` tri-estado: `true`/`false`/`null` (no se asume default). — INV-CT4

## 2. GET /tarjetas/movimientos — consultar movimientos (scope `core:tarjetas:movimientos:leer`)

- **Query**: `anio` (int, req), `mes` (int 1-12, req), `tipo` (opc: `credito|debito`), `numero` (opc,
  acota a una tarjeta propia).
- **200** → lista JSON de movimientos del mes para las tarjetas del `sub`:
  ```json
  [{"numero_tarjeta":"4111-1111-1111-4321","fecha_hora":"2026-11-05T18:12:00",
    "glosa":"Netflix suscripcion","moneda":"PEN","importe":"-44.90","saldo":"-1320.40",
    "id_tx":null}]
  ```
- Mes sin movimientos ⇒ **200 `[]`**. — INV-CT6
- `numero` que no pertenece al `sub` (ajeno o inexistente) ⇒ **200 `[]`** (indistinguible). — INV-CT7
- `importe` con signo (negativo=consumo). El core **NO** sanea la glosa (eso es del MCP, `016`). — INV-CT9
- Dos movimientos iguales con `id_tx` distinto se devuelven ambos. — INV-CT8

## 3. Errores de origen

- Fallo interno del core / BD ⇒ el cliente del MCP lo traduce a `CoreNoDisponible` ⇒ el handler devuelve
  `error_origen` (genérico, sin detalles técnicos). Nunca se filtra traza, ruta ni número en claro.

## 4. Mapeo con el cliente (`CoreTarjetasHttp`)

| Método del cliente | Ruta | Scope |
|--------------------|------|-------|
| `tarjetas_del_usuario(jwt, tipo=)` | `GET /tarjetas` | `core:tarjetas:leer` |
| `movimientos_de_tarjeta(jwt, anio, mes, tipo=, numero=)` | `GET /tarjetas/movimientos` | `core:tarjetas:movimientos:leer` |

El cliente adjunta `Authorization: Bearer <token>`: token delegado OBO (si hay `delegado`, canje
`aud=manubank-core-tarjetas` + scope) o el JWT de usuario crudo (modo prueba/relajado). Mapeo de errores:
cualquier `HTTPError`/JSON inválido ⇒ `CoreNoDisponible` (drop-in, `research.md` D7).
