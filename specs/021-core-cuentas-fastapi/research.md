# Research — 021 Core de Cuentas (microservicio FastAPI)

Decisiones de diseño (Phase 0). Formato: **Decisión / Razón / Alternativas**. Threat model al final.

No quedan `NEEDS CLARIFICATION`: las tres aclaraciones de spec (OBO, TTL propio del core, SQLite durable)
se resolvieron en `/speckit-clarify` (Session 2026-12-07).

---

## D1 — Acceso a SQLite con `sqlite3` de la stdlib (sin ORM)

- **Decisión**: usar el módulo `sqlite3` de la biblioteca estándar; sin SQLAlchemy ni ORM.
- **Razón**: el repo es deliberadamente minimalista (sin ORM en ningún módulo); el esquema es pequeño y
  estable; `sqlite3` evita dependencias nuevas y mantiene el diseño testeable. Se usan transacciones
  explícitas para la captura (atomicidad de "revalidar fondos → debitar → registrar folio").
- **Alternativas**: *SQLAlchemy* (potente pero dependencia pesada e innecesaria aquí); *aiosqlite*
  (asíncrono, pero FastAPI puede ejecutar los endpoints síncronos en threadpool y SQLite es de escritura
  serializada; no aporta a esta escala).

## D2 — Persistencia durable + siembra idempotente

- **Decisión**: la BD vive en un **archivo** sobre un **volumen** persistente (`MANUBANK_CORE_DB_PATH`,
  default `/data/core_cuentas.db`). Al arrancar, el core crea el esquema si no existe y **siembra solo si
  las tablas están vacías** (`MANUBANK_CORE_SEED`, default `true`). Los datos sobreviven al reinicio
  (FR-021/FR-022).
- **Razón**: la aclaración de spec exige durabilidad; sembrar solo-si-vacía evita sobrescribir datos de
  arranques previos.
- **Alternativas**: *efímera re-sembrada cada arranque* (descartada en clarify); *`:memory:`* (no durable).
- **Pruebas**: cada test usa un archivo temporal propio (o `:memory:` con conexión compartida) para
  aislamiento; el reloj se inyecta.

## D3 — TTL propio de la reserva con expiración perezosa

- **Decisión**: cada reserva guarda `creado_en` y `expira_en = creado_en + TTL`
  (`MANUBANK_CORE_RESERVA_TTL_SEGUNDOS`, default **600**, coherente con el intent TTL del MCP de [020]).
  La expiración es **perezosa**: al **capturar** (o consultar) una reserva `registrada` cuyo `expira_en`
  ya pasó (según el reloj del core), se transiciona a `expirada` y **no** se captura. No hay barrido/cron.
- **Razón**: FR-020b pide expiración **autónoma** del core (sin depender del MCP); la expiración perezosa
  lo logra con el reloj del propio core, sin proceso de fondo. Simple y determinista en tests (reloj
  inyectable).
- **Alternativas**: *barrido periódico* (añade un hilo/tarea y complejidad sin beneficio a esta escala);
  *TTL solo en el MCP* (descartado en clarify: el core no sería autónomo).

## D4 — La captura debita el saldo del origen y registra el pago

- **Decisión**: `capturar` ejecuta en **una transacción**: revalida fondos (sin hold, puede haber carrera,
  FR-017) → **debita** `saldo_disponible` del origen → marca la reserva `capturada` con `folio` →
  (opcional) inserta un movimiento de cargo. Idempotente por `payment_id` (si ya `capturada`, devuelve el
  mismo folio sin volver a debitar).
- **Razón**: un core **real** mueve dinero; debitar es lo correcto y hace verificable SC-005 (ejecuta con
  la **instrucción guardada**, no con datos reenviados). `registrar` **no** toca el saldo (FR-011, SC-003).
- **Alternativas**: *no debitar* (lo que hace el `CoreCuentasFake` actual) — rechazada: el fake era un
  stand-in incompleto; el "drop-in" de FR-025 es a nivel de **contrato de operaciones**, no de replicar el
  saldo no-op del fake. *Hold en `registrar`* — rechazada explícitamente en spec (validar fondos **sin**
  retener).

## D5 — Core como resource server OBO (`aud=manubank-core` + scope), gated

- **Decisión**: el core verifica el **token delegado** como resource server con el helper transversal
  `validar_credencial(token, verificador=verificador_desde_config(cfg, audiencia="manubank-core"),
  audiencia="manubank-core", scope=<capacidad>)`, **antes** de la lógica, **fail-closed**. Un middleware
  `seguridad._verificar_acceso(bearer, scope=...)` protege cada endpoint. **Gated por config**: si
  `MANUBANK_APP_TOKEN_AUDIENCE` (=`manubank-core`) no está, el core corre en **modo prueba** (verifica
  firma del token si hay OIDC, pero no exige aud/scope) — igual que el vault/MCP en la suite offline.
  Arranque fail-closed: `verificador_desde_config` aborta si no hay OIDC ni `MANUBANK_AUTH_FAKE=true`.
- **Razón**: reutiliza exactamente la mecánica ya probada de `[017]/[018]` (tokenización y MCP); mínimo
  código nuevo, máxima coherencia. Scopes por capacidad = mínimo privilegio (Principio X).
- **Scopes de capacidad del core**: `core:cuentas:leer`, `core:cuentas:movimientos:leer`,
  `core:pagos:registrar`, `core:pagos:capturar`, `core:pagos:cancelar`.
- **Alternativas**: *verificar el JWT de usuario crudo* (passthrough) — viola Principio X; *solo red
  privada sin verificar* — brecha mayor (clase SEC-011 a nivel core).

## D6 — Canje encadenado MCP→core (transporte de credencial)

- **Decisión**: `CoreCuentasHttp` gana un `delegado: ProveedorTokenDelegado | None` y
  `core_audiencia="manubank-core"`; cuando hay `delegado`, **adjunta** `Authorization: Bearer <token
  delegado>` (reemplaza el JWT de usuario crudo que hoy manda). El token delegado **porta el `sub`** y la
  **cadena de actor**, así el core resuelve identidad desde él. `_construir_core()` en `server.py` cablea
  el `delegado` **gated** (como `_construir_tokenizador`): con `token_exchange_url` + `oidc_client_id` →
  `TokenExchangeHttp` (requester=`mcp-cuentas`, `aud=manubank-core`, scope de la capacidad); sin ellos →
  `None` (modo prueba, manda el JWT como hoy).
- **Razón**: patrón idéntico al canje MCP→vault de [018] (`TokenizacionHttp.delegado`), reutilizando
  `shared/seguridad/token_exchange.py`. Localiza el cambio al **transporte** del cliente del core (FR-025).
- **Demo**: puede quedar **fake/relajado** (como el vault de [018]): `ProveedorTokenDelegadoFake` + core
  sin `APP_TOKEN_AUDIENCE`. Residual del demo ⇒ **SEC-017** (clase SEC-002/005, solo prueba).
- **Alternativas**: canje en el gateway (no aplica: el core **no** es target del gateway, el hop es
  responsabilidad del MCP, como el vault).

## D7 — Mapeo HTTP ↔ excepciones del cliente (drop-in exacto)

- **Decisión**: respetar el mapeo que `CoreCuentasHttp` ya implementa, para no tocar su lógica:
  - `registrar` / `capturar`: **409** ⇒ `FondosInsuficientes` (el handler del MCP lo mapea a
    `fondos_insuficientes`).
  - Reserva inexistente / cerrada / **expirada**, origen no perteneciente, cualquier otro 4xx/5xx ⇒
    `raise_for_status` ⇒ `CoreNoDisponible` ⇒ `error_origen` en el MCP. (El estado de usuario "expirado"
    lo gobierna el MCP vía su intent TTL/step-up de [020]; la expiración del core es defensa en profundidad.)
  - Cuerpos: `registrar`→`{"reserva_ref": ...}`, `capturar`→`{"folio": ...}`, consultas→listas JSON.
- **Razón**: el cliente ya existe y es la referencia de compatibilidad (FR-025); el core se adapta a él.
- **Alternativas**: inventar nuevos códigos/estados — rompería el drop-in y exigiría tocar el MCP.

## D8 — Modelos del core espejo de `Cuenta` / `MovimientoCuenta`

- **Decisión**: los modelos de salida del core producen **exactamente** el JSON que el MCP valida hoy con
  `Cuenta.model_validate` / `MovimientoCuenta.model_validate`: `Cuenta{numero_cuenta, tipo, moneda,
  saldo_disponible, estado}`; `Movimiento{numero_cuenta, fecha_hora, glosa, moneda, importe, saldo,
  id_tx?}`. `importe` con **signo** (negativo=cargo). Decimales como string (coherente con el envío de
  importes del cliente).
- **Razón**: garantiza drop-in sin tocar `src/mcp_cuentas/models.py`.
- **Alternativas**: importar los modelos del MCP en el core — acopla el core al MCP (indeseable para un
  servicio independiente); mejor **duplicar la forma** con modelos propios del core.

## D9 — Reloj inyectable

- **Decisión**: el servicio recibe `ahora: Callable[[], datetime]` (default `lambda: datetime.now(UTC)`),
  usado para `creado_en`/`expira_en` y la decisión de expiración.
- **Razón**: patrón del repo ([004]/[008]/[019]); TTL testeable sin esperas reales.

## D10 — Topología de red y compose

- **Decisión**: nuevo servicio `core-cuentas` (puerto interno 9004, **sin** `ports:` de host) en una red
  privada nueva **`manubank-core`** junto con `mcp-cuentas`; **Keycloak** se multi-homea también en
  `manubank-core` (para que el core alcance el JWKS). El core **no** es target del Gateway (Principio X).
  El demo flipa `mcp-cuentas`: `MANUBANK_CORE_FAKE=false` + `MANUBANK_CORE_CUENTAS_URL=http://core-cuentas:9004`.
- **Razón**: aislamiento de mínimo privilegio; el agente/gateway **no** alcanzan el core. Multi-homear
  Keycloak no enruta tráfico entre redes (igual que en [017]).
- **Alternativas**: reusar `manubank-vault` (mezcla semántica); poner el core en `interna` (lo acerca al
  Gateway). Ambas descartadas.

## D11 — Auditoría sin PII

- **Decisión**: el core reutiliza `src/shared/auditoria.py` (log estructurado neutro: `sub` **hasheado**,
  `operacion`, `num_items`, `periodo` no sensible, `referencia`=folio/reserva_ref no PII, `capacidad`=scope).
  Nunca registra número de cuenta, glosa ni monto; un intento denegado se audita sin el dato.
- **Razón**: Principio XI; `auditoria.py` es transversal y neutra de capacidad (reutilizar, no duplicar).
- **Alternativas**: logger propio del core — duplicaría la política de hashing/PII.

---

## Threat Model (incremento 021)

| ID | Amenaza | Mitigación en este diseño |
|----|---------|----------------------------|
| TM-021-1 | Un componente comprometido del borde (agente/gateway) alcanza el core directamente | Core en red privada `manubank-core`, sin puerto de host, **no** target del Gateway (X). |
| TM-021-2 | *Confused deputy* / passthrough: token de otro servicio usado contra el core | Verificación resource-server `aud=manubank-core` **explícita**; token con audiencia ajena ⇒ rechazo (INV-CR2). |
| TM-021-3 | Escalada de capacidad (leer pago con token de solo-lectura) | **Scope por capacidad**; scope insuficiente ⇒ 403 fail-closed (INV-CR3). |
| TM-021-4 | Acceso a cuentas ajenas (enumeración) | Pertenencia por `sub` del token; cuenta ajena/inexistente **indistinguibles** (misma respuesta). |
| TM-021-5 | Doble cargo por reintento | Idempotencia por `payment_id` (clave primaria de reserva; captura idempotente) — INV-C5/INV-C6. |
| TM-021-6 | Manipulación de la instrucción al aprobar | La captura usa **solo** la instrucción guardada; ignora importe/beneficiario reenviados (INV-C7, SC-005). |
| TM-021-7 | Aprobar una reserva vencida | Expiración perezosa por TTL del core ⇒ reserva `expirada` no capturable (INV-C8). |
| TM-021-8 | Carrera de fondos (sin hold) entre registrar y capturar | Revalidación de fondos **dentro de la transacción** de captura; insuficiente ⇒ 409 sin debitar (INV-C9). |
| TM-021-9 | PII en logs | Auditoría con `sub` hasheado y campos neutros (XI) — D11. |
| TM-021-10 | Glosa como inyección (TM9) | El core la trata como **dato**; el saneo sigue en el MCP ([016]); SEC-004 sin cambios. |

**Brecha residual del demo**: el canje OBO MCP→core puede quedar fake/relajado en el demo (no en el
diseño ni en los tests de contrato) ⇒ **SEC-017** (Aceptada, temporal; clase SEC-002/005).
