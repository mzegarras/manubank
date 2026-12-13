# Research — Core de Tarjetas [031]

Decisiones de diseño (Fase 0). Resuelve los "unknowns" del Technical Context. Formato: Decisión /
Rationale / Alternativas. No hay `NEEDS CLARIFICATION` pendientes (las tres de mayor impacto se
resolvieron en `/speckit-clarify`, Session 2026-12-12).

## Threat model (incremental)

El core de tarjetas materializa como servicio una superficie que hoy es memoria del MCP. Amenazas
relevantes:

- **TM-X (frontera de confianza)**: si el core quedara alcanzable por el agente/Gateway, el LLM podría
  tocar el origen directamente. Mitigación: servicio interno, sin puerto de host, no target del Gateway;
  solo `mcp-tarjetas` lo alcanza en `manubank-core` (FR-013). Verificable en evals estructurales.
- **TM-pertenencia**: enumeración de tarjetas ajenas vía el selector `numero`. Mitigación: pertenencia
  por `sub` en el core; `numero` ajeno/inexistente ⇒ lista vacía indistinguible (FR-003/FR-008).
- **TM-credencial**: un token emitido para otro servicio (passthrough) o sin scope. Mitigación:
  verificación resource-server `aud=manubank-core-tarjetas` + scope por capacidad, fail-closed (FR-002).
- **TM9 (prompt injection por glosa)**: la glosa es texto libre del origen. El core la devuelve **cruda**
  (no la interpreta); el saneo determinista ocurre en el borde del MCP (`016`), nunca en el core ni el
  modelo (FR-020, Principio VI/VII).
- **TM-PII en auditoría**: Mitigación: el core usa `auditoria.registrar` (identidad hasheada, campos
  neutros), sin número de tarjeta, glosa ni montos (FR-021, Principio XI).

## D1 — Estructura: espejo recortado de `src/core_cuentas/` (`021`)

**Decisión**: crear `src/core_tarjetas/` reproduciendo `db.py`, `models.py`, `repositorio.py`, `seed.py`,
`seguridad.py`, `server.py`, `docker/Dockerfile` de `core_cuentas`, **omitiendo** `servicio.py`,
`cliente_oidc.py` y toda la maquinaria de reservas/pagos. Inicialización **perezosa** (abre BD, crea
esquema, siembra si vacía, construye repo + verificador) y **fail-closed de arranque** (`__main__` llama
a `_inicializar()`; el verificador aborta si no hay verificación configurada fuera de modo prueba).

**Rationale**: el contrato de lectura y el patrón de aislamiento ya están probados en `021`; reusar su
forma minimiza riesgo y mantiene coherencia. Tarjetas no tiene efecto ⇒ no necesita servicio de
negocio con estado (reservas), reloj inyectado ni cliente OAuth.

**Alternativas**: (a) generalizar un "core genérico" parametrizado por dominio — rechazada: acoplamiento
prematuro, los dominios divergen (flags tri-estado vs reservas). (b) meter tarjetas dentro de
`core_cuentas` — rechazada: viola "un módulo = una carpeta" y mezcla responsabilidades.

## D2 — Contrato HTTP = lo que `CoreTarjetasHttp` ya consume (drop-in, FR-014)

**Decisión**: el servidor implementa **exactamente**:
- `GET /tarjetas?tipo=` → `200` lista JSON de tarjetas del `sub` (campos: `numero_tarjeta`, `tipo`,
  `marca`, `moneda`, `estado`, `compras_internet`, `compras_extranjero`); sin tarjetas ⇒ `200 []`.
- `GET /tarjetas/movimientos?anio=&mes=&tipo=&numero=` → `200` lista JSON de movimientos del mes (campos:
  `numero_tarjeta`, `fecha_hora`, `glosa`, `moneda`, `importe`, `saldo`, `id_tx`); sin datos ⇒ `200 []`;
  `numero` ajeno/inexistente ⇒ `200 []`.

Los modelos de salida (`TarjetaOut`/`MovimientoTarjetaOut`) producen el JSON que el cliente valida con
`Tarjeta.model_validate` / `MovimientoTarjeta.model_validate` (decimales como **texto**, `fecha_hora`
ISO). Contrato detallado en `contracts/core-tarjetas.http.md`.

**Rationale**: activar el core real **no debe** tocar handlers ni schemas de tools (FR-014); el cliente
ya define el contrato de facto. Mismo criterio que `021` (FR-025).

**Alternativas**: inventar un contrato "mejor" — rechazada: rompería el drop-in y obligaría a cambiar el
MCP.

## D3 — Tri-estado de los flags en SQLite

**Decisión**: columnas `compras_internet` y `compras_extranjero` como `INTEGER` **nullable**: `1`→`True`,
`0`→`False`, `NULL`→`None` ("no disponible"). El repositorio mapea explícitamente a `bool | None`;
`TarjetaOut` las tipa `bool | None` y las serializa como JSON `true`/`false`/`null`.

**Rationale**: preserva el tri-estado de principio a fin (FR-005, Principio VII) sin que el core asuma un
default. El MCP resuelve la etiqueta `habilitada/deshabilitada/no disponible`.

**Alternativas**: columna `TEXT` con `"true"/"false"/""` — rechazada: ambigua y menos natural que NULL
para "ausente".

## D4 — Credencial MCP→core: OBO completo (clarificación Q1)

**Decisión**: el tramo usa **token delegado OBO** `aud=manubank-core-tarjetas`, con **scope por
capacidad** (`core:tarjetas:leer`, `core:tarjetas:movimientos:leer`) y cadena de actor (`act`). El core
lo verifica como **resource server** (firma/iss/exp vía JWKS + `aud` propia + `scope`) **antes** de la
lógica, fail-closed, reutilizando `shared/seguridad/verificacion.validar_credencial` +
`verificador_desde_config`. Igual que `core_cuentas.seguridad`, el verificador se construye **sin `aud`
fija** y la audiencia se exige explícitamente en `verificar_acceso`, **gated por
`MANUBANK_APP_TOKEN_AUDIENCE=manubank-core-tarjetas`**. El cliente `CoreTarjetasHttp` gana
`delegado`/`core_audiencia` + un método `_auth(jwt, scope)` que, si hay `delegado`
(`ProveedorTokenDelegado` de `018`), canjea el token delegado; si no, reenvía el JWT crudo (modo prueba).
El canje MCP→core va **gated por `MANUBANK_CORE_OBO`** (como `mcp-cuentas`).

Realm Keycloak: cliente scope `aud-core-tarjetas` (audience-mapper → `manubank-core-tarjetas`) + scopes
`core:tarjetas:leer` / `core:tarjetas:movimientos:leer`, añadidos a `optionalClientScopes` de
`mcp-tarjetas` (que ya tiene `standard.token.exchange.enabled`). Cliente resource-server
`manubank-core-tarjetas` (espejo de `manubank-core`).

**Rationale**: la clarificación eligió OBO completo (no el modo relajado SEC-017 del core de cuentas), lo
que satisface el Principio X "puro" de forma **verificable por salto**. Toda la maquinaria ya existe
(`token_exchange.py`, `validar_credencial`), así que es cableado, no diseño nuevo.

**Posture del demo**: el diseño es OBO y es verificable offline con `ProveedorTokenDelegadoFake` + la
verificación resource-server (gated por `MANUBANK_APP_TOKEN_AUDIENCE`). Para la **integración viva**, el
`docker-compose` activa OBO en `mcp-tarjetas` (`MANUBANK_CORE_OBO=true`) y en `core-tarjetas`
(`MANUBANK_APP_TOKEN_AUDIENCE=manubank-core-tarjetas`). Si la cascada de audiencias por-cliente resultara
frágil en vivo (riesgo observado en `024`/`025`), el fallback es correr el tramo **relajado** (quitar esas
dos env) y registrar la salvedad en `WARNING.MD` como entrada de clase SEC-017; el diseño en código
**sigue siendo OBO** (verificado por los tests de contrato). Ver D6.

**Alternativas**: modo relajado (como cuentas en el demo) — rechazada por la clarificación; se conserva
solo como fallback operativo documentado.

## D5 — Puerto, red y variables de entorno

**Decisión**: `core-tarjetas` escucha en **:9001** (ya es el default de `MANUBANK_CORE_TARJETAS_URL`),
BD en `MANUBANK_CORE_DB_PATH` default `/data/core_tarjetas.db`, siembra gated por `MANUBANK_CORE_SEED`.
Reusa los nombres genéricos `MANUBANK_CORE_HOST/PORT/DB_PATH/SEED` que `core_cuentas` ya lee, **fijados
por contenedor** en `docker-compose` (no colisionan: son procesos/contenedores separados). El módulo
`core_tarjetas` define sus **propios defaults** (puerto 9001, db `/data/core_tarjetas.db`). Vive en la
red existente **`manubank-core`** (clarificación Q2) junto a `core-cuentas`, `mcp-cuentas` y el JWKS de
Keycloak; `mcp-tarjetas` se multi-homa a `manubank-core` para alcanzarlo. Volumen durable
`core-tarjetas-datos:/data`.

**Rationale**: `:9001` ya estaba reservado en `config.py`; reusar los nombres de env genéricos mantiene
los Dockerfiles/entrypoints homogéneos. Reusar `manubank-core` (Q2) evita crear otra red; el aislamiento
inter-módulo lo sostiene la verificación OBO por-audiencia (un token `manubank-core-tarjetas` no sirve en
`manubank-core`), no una red separada.

**Tradeoff aceptado (Q2)**: al multi-homear `mcp-tarjetas` en `manubank-core`, gana **alcance de red** a
`core-cuentas`. Es un acople de red entre módulos; la defensa efectiva es criptográfica (audiencia por
core), no topológica. Se documenta como consecuencia de la clarificación.

**Alternativas**: red dedicada `manubank-core-tarjetas` — descartada en la clarificación (menos redes
preferido).

## D6 — Confinar el fake al testing: quitarlo del arranque (clarificación Q3, FR-018)

**Decisión**: `mcp_tarjetas/server.py` construye el core con un `_construir_core()` que devuelve
**siempre** `CoreTarjetasHttp` (con el `delegado` OBO gated); **se elimina** la expresión
`CoreTarjetasFake() if _config.core_fake else ...` y el **import** de `CoreTarjetasFake` del server.
`CoreTarjetasFake` permanece en `src/mcp_tarjetas/clients/core_tarjetas.py` **solo** para que las
pruebas lo importen e inyecten directamente en los handlers (que ya reciben `core=`). Un test de unidad
afirma que el módulo de arranque del MCP no referencia `CoreTarjetasFake` (FR-018 verificable por
inspección, SC-003).

**Rationale**: es la lectura estricta de "eliminar las llamadas fake del MCP": no hay rama de producto
que instancie el doble; el default `core_fake=false` deja de ser el único guardia. Más estricto que
`023` (que conservó la rama `if core_fake` en cuentas), coherente con la petición literal.

**Entrada de seguridad (`WARNING.MD`)**: el tramo MCP→core de tarjetas se diseña OBO (D4). Si el demo
vivo corre **relajado** como fallback, se registra **SEC-022** (clase SEC-017, ABIERTA/Aceptada, solo
prueba: tramo MCP→core-tarjetas sin exigir `aud`/scope del token delegado); si corre OBO, SEC-022 nace
**cerrada por diseño**. `/speckit-tasks` incluye la tarea de redactar la ficha según la posture final.

**Alternativas**: bandera por módulo `MANUBANK_CORE_TARJETAS_FAKE` — descartada en la clarificación;
mantener la rama actual — descartada (no cumpliría FR-018 verificablemente).

## D7 — Pruebas: contrato + drop-in, offline (FR-005/SC-008)

**Decisión**:
- `tests/contract/test_core_tarjetas_api.py` (espejo de `test_core_cuentas_api.py`): `TestClient` sobre
  `src.core_tarjetas.server.app` con BD `:memory:`/temporal y `reiniciar()` entre casos; cubre `GET
  /tarjetas` (incluye tri-estado `null`), `GET /tarjetas/movimientos` (periodo vacío, duplicados por
  `id_tx`, `numero` ajeno ⇒ `[]`), y la verificación resource-server (401 aud ajena, 403 sin scope)
  activando `MANUBANK_APP_TOKEN_AUDIENCE`.
- `tests/integration/test_core_tarjetas_drop_in.py` (espejo de `test_core_drop_in.py`): inyecta el
  `TestClient` del core como `http=` en `CoreTarjetasHttp` y ejercita los handlers del MCP end-to-end
  (consultar_tarjetas / consultar_movimientos_tarjeta) con `ProveedorTokenDelegadoFake`, afirmando que el
  resultado coincide con el del doble y que el MCP no cambia su contrato.
- Las pruebas existentes de tarjetas (`test_consulta_tarjetas*.py`, etc.) siguen **inyectando
  `CoreTarjetasFake`** directamente; no dependen del arranque del server.

**Rationale**: reproduce la red de seguridad de `021`/`023` (contrato + drop-in vivo por `TestClient`)
sin red real; garantiza SC-008 (suite offline verde) y SC-007 (durabilidad, cubierta en quickstart).

## D8 — Qué NO cambia

- `gateway/agentgateway/config.yaml` (caso (b): operación/fuente de datos, no target nuevo).
- System prompt, descripciones y schemas de las tools de tarjetas (FR-014, Principio I/II).
- Tokenización/enmascarado (`008`/`010`) y saneo de glosa (`016`) en el borde del MCP (FR-020).
- La paginación (`007`) y la validación de periodo (`004`) siguen en el MCP/agente.
