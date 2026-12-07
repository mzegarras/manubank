# Implementation Plan: Core de Cuentas (microservicio bancario independiente)

**Branch**: `021-core-cuentas-fastapi` | **Date**: 2026-12-07 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/021-core-cuentas-fastapi/spec.md`

## Summary

Crear el **core de cuentas** como **microservicio independiente** (FastAPI + SQLite durable), dueño de
**toda la lógica de negocio** (pertenencia, fondos, ciclo de vida del pago, idempotencia, expiración).
Hoy el core no existe como servicio: solo vive como cliente en el MCP (`CoreCuentasFake` en memoria y
`CoreCuentasHttp` apuntando a un backend inexistente). Este plan materializa ese backend como un
**reemplazo directo de `CoreCuentasFake` a nivel de operaciones**: implementa el **contrato HTTP que
`CoreCuentasHttp` ya consume** (consultar cuentas, consultar movimientos, registrar reserva, capturar
por `payment_id`, cancelar reserva) para que activar el core real **no toque handlers, schemas de
tools ni el agente**.

Enfoque técnico: reutilizar al máximo la infraestructura existente —el patrón del servicio de
tokenización (`src/tokenizacion/server.py`: FastAPI + verificador OIDC perezoso + fail-closed de
arranque) y los helpers transversales de seguridad (`validar_credencial`, `verificador_desde_config`,
`TokenExchangeHttp`)—. El core se verifica como **resource server** del **token delegado OBO**
(`aud=manubank-core` + scope por capacidad, Principio X); el MCP adjunta ese token mediante el canje
encadenado MCP→core (reutilizando `shared/seguridad/token_exchange.py`), reemplazando el JWT de
usuario crudo que hoy envía `CoreCuentasHttp`. Única excepción al "no tocar el MCP" (FR-025).

## Technical Context

**Language/Version**: Python 3.11+ (imports absolutos `src.`, raíz en PYTHONPATH; no se instala como paquete).

**Primary Dependencies**: FastAPI + uvicorn (ya en `pyproject.toml`), `sqlite3` (stdlib, sin deps nuevas),
pydantic 2, `pyjwt[crypto]` (verificación OIDC RS256), httpx (cliente del MCP). **Sin dependencias nuevas.**

**Storage**: SQLite **durable** (archivo en volumen persistente). Acceso con `sqlite3` de la stdlib (sin
ORM), coherente con la disciplina minimalista del repo.

**Testing**: pytest + `fastapi.testclient.TestClient`; BD temporal por test (aislamiento, Assumptions);
reloj inyectable; sin red ni Keycloak (dobles/fakes).

**Target Platform**: Linux server (contenedor Docker, `src/core_cuentas/docker/Dockerfile`, build context = raíz).

**Project Type**: web-service (microservicio HTTP interno), análogo a `src/tokenizacion/`.

**Performance Goals**: consultas de saldo/movimientos < 1 s en el 95% con la BD sembrada de demo (SC-002).

**Constraints**: servicio **interno** (Principio X): sin puerto de host, **NO** target del Gateway, solo
alcanzable por `mcp-cuentas` en red privada. Verificación resource-server **fail-closed** antes de la BD.

**Scale/Scope**: escala de demo/pruebas (handful de clientes sembrados); diseño correcto, no optimización.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Aplica | Cómo lo cumple este diseño |
|-----------|--------|-----------------------------|
| **I** System prompt mínimo | No afecta | No se toca el system prompt (no cambia ninguna tool). |
| **II** Tools autodescriptivas | No afecta | No cambian descripciones ni schemas de tools (el contrato de operaciones es idéntico). |
| **III** Resultados `{estado,mensaje,datos}` | Indirecto | La forma `{estado,mensaje,datos}` es de las **tools del agente**, que no cambian. El core está **por debajo** de esa capa: devuelve JSON de dominio que el MCP ya mapea. |
| **IV** Identidad desde la sesión | **Sí** | El core resuelve el `sub` del **token** verificado, nunca de un parámetro de negocio. `numero`/`origen` son **selectores/recursos**, no identidad. |
| **V** Controles fuera del modelo | **Sí** | Pertenencia, fondos, autorización y expiración se garantizan en **código** del core. |
| **VI** Datos no confiables | Sí | El core almacena/devuelve la glosa **cruda** (como hoy el fake); el **saneo** sigue en el MCP (`sanear_glosa`, [016]). SEC-004 **no** cambia. |
| **VII** Normalización determinista | Sí | Normalización de números con `normalizar_numero` (pertenencia sin parciales); mapeos fijos en código. |
| **VIII** Operaciones con efecto | **Sí** | El pago tiene su spec (ésta), **idempotencia** por `payment_id` y **auditoría** en el core; la **confirmación** (step-up) sigue en el MCP ([019]/[020]). |
| **IX** Evals obligatorias | Sí | No cambian prompt/descripciones/forma de resultado ⇒ el set de evals no se altera; se añaden **tests de contrato/integración** del core y se mantiene verde la eval estructural (core **no** es target del Gateway). |
| **X** Frontera de confianza del Gateway | **Sí (núcleo de la feature)** | Core **interno**: **no** publicado en el Gateway, red privada, sin puerto de host; verifica como **resource server** el **token delegado OBO** (`aud=manubank-core` + scope, cadena de actor), **fail-closed**, antes de la lógica. Mínimo privilegio: scopes por capacidad. |
| **XI** Auditoría sin PII | **Sí** | El core emite auditoría estructurada reutilizando `src/shared/auditoria.py`: `sub` **hasheado**, sin números de cuenta, glosas ni montos; intento denegado sin revelar el dato. |

**Excepción documentada (Gobierno)**: la **integración viva** del canje OBO MCP→core en el *demo* puede
quedar en **modo relajado/fake** (como el canje MCP→vault de [018], que quedó fake), para no requerir la
cascada de audiencias por-cliente de Keycloak. El **diseño** cierra el tramo (verificación resource-server
presente y probada offline con dobles); el residual del demo se registra como **SEC-017** en `WARNING.MD`
(clase SEC-002/005, solo entorno de prueba). Ver Complexity Tracking.

**Resultado del gate**: PASA. Sin violaciones no justificadas.

## Project Structure

### Documentation (this feature)

```text
specs/021-core-cuentas-fastapi/
├── plan.md              # Este archivo
├── research.md          # Phase 0 (decisiones D1..D11)
├── data-model.md        # Phase 1 (entidades, esquema SQLite, invariantes INV-C*)
├── quickstart.md        # Phase 1 (validación end-to-end)
├── contracts/           # Phase 1 (contrato HTTP del core + resource-server)
│   └── core-cuentas.http.md
└── tasks.md             # Phase 2 (/speckit-tasks — NO lo crea este comando)
```

### Source Code (repository root)

```text
src/core_cuentas/                 # NUEVO módulo = nuevo microservicio interno
├── __init__.py
├── server.py                     # FastAPI: endpoints + verificación resource-server + uvicorn __main__ (fail-closed)
├── db.py                         # SQLite: conexión, creación de esquema, migración idempotente, ruta por env
├── repositorio.py                # acceso a datos (cuentas/movimientos/reservas) — lógica de negocio
├── servicio.py                   # reglas: fondos (sin hold), registrar/capturar/cancelar, expiración por TTL, idempotencia
├── models.py                     # pydantic entrada/salida (shape compatible con Cuenta/MovimientoCuenta del MCP)
├── seguridad.py                  # middleware resource-server por capacidad (aud=manubank-core + scope), gated
├── seed.py                       # datos semilla demo (espejo de _datos_demo/_movimientos_demo del fake)
└── docker/
    └── Dockerfile                # build context = raíz; imagen slim; CMD uvicorn

# Cambios acotados en el MCP (ÚNICA excepción de FR-025: transporte de credencial)
src/mcp_cuentas/clients/core_cuentas.py   # CoreCuentasHttp: adjunta el token delegado OBO (reemplaza el JWT crudo)
src/mcp_cuentas/server.py                 # _construir_core(): cablea el ProveedorTokenDelegado (gated por config)

# Infra / identidad
keycloak/realms/manubank-realm.json       # + cliente `manubank-core`, scope `aud-core`, scopes de capacidad del core
docker-compose.yml                        # + servicio `core-cuentas` en red privada nueva `manubank-core`; flip CORE_FAKE del MCP
WARNING.MD                                # + SEC-017 (demo del core en modo relajado/fake OBO, si aplica)

tests/
├── contract/
│   ├── test_core_cuentas_api.py          # TestClient vs BD temporal: endpoints, estados, idempotencia
│   └── test_core_resource_server.py      # Principio X: aud/scope ausente/ajeno ⇒ rechazo fail-closed (sin tocar BD)
├── unit/
│   └── test_core_servicio.py             # fondos sin hold, captura con instrucción guardada, TTL/expiración, idempotencia
└── integration/
    └── test_core_drop_in.py              # CoreCuentasHttp (MCP) contra el core real (transporte TestClient) — drop-in
```

**Structure Decision**: un módulo = una carpeta bajo `src/` (convención del repo). El core es un
microservicio HTTP interno con su `docker/Dockerfile` (build context = raíz, comparte `src/shared` y
`pyproject.toml`), **espejo estructural** de `src/tokenizacion/`. El MCP conserva su cliente
`CoreCuentasHttp`; solo cambia el **transporte de credencial** de ese cliente (FR-025).

## Complexity Tracking

| Violación / Complejidad | Por qué es necesaria | Alternativa simple rechazada porque |
|--------------------------|----------------------|--------------------------------------|
| **Red privada nueva `manubank-core`** + Keycloak multi-homeado en ella | Principio X: el core es interno, no puede estar en el borde ni ser target del Gateway; `mcp-cuentas` debe alcanzarlo y el core debe alcanzar el JWKS de Keycloak | Reusar `manubank-vault` mezclaría el vault con el core (semántica distinta, acoplamiento); exponer el core en `interna` lo acercaría al Gateway. |
| **Cliente Keycloak `manubank-core` + scopes de capacidad + canje encadenado MCP→core** | Principio X v2.0.0: token delegado audience-bound + downscoped + cadena de actor; el MCP (requester) canjea el token entrante por uno `aud=manubank-core` | Reenviar el JWT crudo (passthrough) viola el Principio X; un único token compartido entre servicios rompe la audiencia por destino. |
| **Demo del canje OBO MCP→core en modo relajado/fake** (SEC-017) | Evita la cascada de audiencias por-cliente de Keycloak (mismo coste que llevó a dejar fake el canje MCP→vault en [018]); el diseño queda cerrado y probado offline | Cablearlo vivo en el demo multiplicaría la configuración frágil del realm sin aportar al objetivo de la feature; se registra como brecha de prueba. |

## Phase 0: Outline & Research

Ver [research.md](./research.md). Decisiones (todas sin `NEEDS CLARIFICATION` pendientes; las 3
aclaraciones de spec ya están resueltas):

- **D1** SQLite con `sqlite3` stdlib (sin ORM) vs SQLAlchemy.
- **D2** Persistencia durable por volumen; **seed idempotente** (solo si la BD está vacía); ruta por env.
- **D3** **TTL propio del core** con **expiración perezosa** (al capturar/consultar), autónoma, sin barrido.
- **D4** La **captura debita** el saldo del origen y registra el pago (realismo); idempotente por `payment_id`.
- **D5** Core como **resource server** OBO (`aud=manubank-core` + scope), gated por `MANUBANK_APP_TOKEN_AUDIENCE`.
- **D6** Canje **MCP→core** reutilizando `TokenExchangeHttp`/`ProveedorTokenDelegadoFake`; demo fake (SEC-017).
- **D7** **Mapeo HTTP↔excepciones** del cliente (409→`FondosInsuficientes`; otros→`CoreNoDisponible`) ⇒ drop-in sin tocar la lógica del cliente.
- **D8** Modelos del core **espejo** de `Cuenta`/`MovimientoCuenta` (mismo JSON) ⇒ `model_validate` del MCP no cambia.
- **D9** **Reloj inyectable** (`ahora`) para TTL y pruebas deterministas.
- **D10** Red privada nueva `manubank-core`; core sin puerto de host, no target del Gateway; demo flip `MANUBANK_CORE_FAKE=false`.
- **D11** Auditoría reutilizando `src/shared/auditoria.py` (sub hasheado, campos neutros); sin PII.

## Phase 1: Design & Contracts

- **data-model.md**: entidades (Cliente, Cuenta, Movimiento, Reserva/Intención, Pago), **esquema SQLite**
  (tablas, claves, índices), transiciones de estado de la reserva (`registrada → capturada | cerrada |
  expirada`) e invariantes verificables `INV-C*`.
- **contracts/core-cuentas.http.md**: contrato HTTP **exacto** que consume `CoreCuentasHttp` (métodos,
  rutas, cabeceras, payloads, códigos), más el contrato de **verificación resource-server** (aud+scope,
  fail-closed) e invariantes `INV-CR*`.
- **quickstart.md**: validación end-to-end (levantar el core, sembrar, consultar saldo/movimientos,
  registrar+capturar un pago idempotente, drop-in del MCP contra el core real).

### Paso de mantenimiento (fase final)

Actualizar `CLAUDE.md` con las decisiones de diseño y convenciones nuevas de esta feature, **una línea
por decisión**, con referencia a la spec (`[021] ...`). Solo información **transversal y relevante** para
futuras features (p. ej.: el core como microservicio interno espejo del vault; el contrato HTTP del core
como fuente de compatibilidad; el canje OBO MCP→core y su audiencia `manubank-core`; la red
`manubank-core`; la expiración perezosa de reservas con TTL propio; la captura que debita saldo). No
añadir entradas por añadir.

## Post-Design Constitution Re-check

Tras el diseño de Phase 1 el gate **sigue pasando**: el core no se publica en el Gateway (X), verifica
resource-server fail-closed (X), resuelve identidad del token (IV), controles en código (V), idempotencia
+ auditoría del pago (VIII/XI), sin cambios en prompt/tools/forma de resultado (I/II/III/IX). La única
excepción (demo OBO relajado/fake) queda documentada como SEC-017, en la línea de [018].
