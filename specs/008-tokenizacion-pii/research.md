# Research — Servicio de tokenización genérico de PII `[008]`

Fase 0 del plan. Resuelve las incógnitas técnicas y fija decisiones (con alternativas descartadas).
Incluye el **threat model** del incremento. Referencias a brechas por ID (`WARNING.MD`).

## D1 — Framework HTTP del servicio interno

- **Decisión**: **FastAPI + uvicorn**. El vault es un servicio HTTP interno (no un MCP). Las rutas
  siguen `tokenizacion.yaml` refinado a genérico: `POST /v1/tokens`, `POST /v1/tokens/resolve`,
  `DELETE /v1/conversations/{id}`.
- **Rationale**: validación de request por pydantic (ya es dep), mapeo directo del contrato OpenAPI,
  manejo de errores declarativo, poca ceremonia. `uvicorn` es un runner ASGI estándar (el transporte
  `streamable-http` de `mcp` ya vive en el mundo ASGI, así que no es un ecosistema nuevo).
- **Alternativas descartadas**:
  - *Servidor stdlib (`http.server`)*: mucho código manual de parseo/validación/errores, propenso a
    fugas de detalle técnico (contra FR-022).
  - *Starlette pelado*: válido, pero FastAPI añade validación/tipos con casi el mismo peso.
  - *Reusar `MCPServer`*: NO — publicaría una tool/servicio MCP; el vault **no** debe ser consumible
    como capacidad del agente (Principio X).

## D2 — Modelo de datos y TTL en Redis

- **Decisión**: todo cuelga de la **partición** `p = sha256(sub|azp|conversacionId)` (no se guarda la
  terna en claro). Claves:
  - `tok:{p}:{id_ref}` → `tipo\x1fvalor` (string). **TTL = 900 s fijo** desde la emisión (FR-011).
  - `idem:{p}:{tipo}:{sha256(valor)}` → `id_ref` (string). Mismo TTL que la referencia (idempotencia
    por conversación, FR-006). Se busca antes de emitir uno nuevo.
  - `conv:{p}` → marca de conversación viva (string vacío). **TTL = TTL de conversación**
    (deslizante por inactividad, con tope absoluto; ver D2b). Cada emisión/resolución lo refresca.
  - `convset:{p}` → SET de `id_ref` de la conversación, para el cierre (DELETE masivo). TTL igual al
    de conversación.
- **Resolución**: al resolver `id_ref`, (1) comprobar que existe `conv:{p}` (si no, la conversación
  expiró/cerró ⇒ inválido aunque la referencia no haya cumplido sus 15 min — "gana el menor",
  FR-011/FR-014); (2) leer `tok:{p}:{id_ref}`; (3) si no existe ⇒ inválido. Respuesta
  **indistinguible** en todos los casos (FR-009).
- **Cierre** (`DELETE /v1/conversations/{id}`): leer `convset:{p}`, borrar todas sus `tok:` + el
  `conv:` + el `convset:` + los `idem:`. Idempotente (204 aunque no exista), sin revelar existencia
  (FR-013).
- **Rationale**: el TTL nativo de Redis implementa la expiración sin barrido; la partición hasheada
  evita PII en claves (Principio XI); el SET por conversación hace O(n) el cierre sin `SCAN` global.
- **Alternativas descartadas**: un único reloj por conversación (lo pedía el borrador `tokenizacion.yaml`)
  → **descartado** por el clarify (15 min fijo por referencia). Barrido manual de expirados →
  innecesario con TTL nativo.

### D2b — TTL de conversación (deslizante + tope absoluto)

- **Decisión**: `conv:{p}` se crea en la primera emisión con `EXPIRE = MANUBANK_CONVERSACION_TTL`
  (por defecto 3600 s) y se **refresca** en cada actividad (deslizante), pero nunca más allá de un
  **tope absoluto** (`MANUBANK_CONVERSACION_TTL_ABS`, por defecto 8 h) medido desde la creación
  (se guarda el instante de creación en el valor de `conv:{p}` y se recorta el EXPIRE al tope).
- **Rationale**: coincide con la regla del contrato ("cierre explícito, inactividad o tope absoluto,
  lo que ocurra primero"). La referencia individual sigue su reloj fijo de 15 min, independiente.

## D3 — Generación de `id_ref` opaco

- **Decisión**: `id_ref = f"{prefijo_tipo}_{secrets.token_urlsafe(16)}"` (≈22 chars base64url). El
  **prefijo** se deriva del tipo: `acct` (cuenta), `card` (tarjeta), `cust` (cliente), y es extensible
  por el mapa de scopes (D5). Colisión: `SET ... NX`; si la clave ya existe (práctica improbable con
  128 bits), reintentar con otro aleatorio.
- **Rationale**: opaco e irreversible (no deriva del valor, FR-002); el prefijo ayuda a depurar y a
  enrutar scopes sin filtrar PII. `secrets` (CSPRNG), nunca `random`.
- **Nota sobre el ejemplo del usuario** (`acct_anc23`): era **ilustrativo**; se conserva el patrón
  `prefijo_aleatorio` pero con entropía suficiente (≥128 bits), no 5 chars.
- **Alternativas descartadas**: UUID (no lleva prefijo de tipo legible); hash del valor (reversible
  por diccionario/fuerza bruta sobre números de cuenta → PROHIBIDO).

## D4 — Enmascarado determinista (`mostrar`)

- **Decisión**: se calcula en el servicio al emitir (FR-003/004), **no se persiste**. Regla por tipo:
  - cuenta: `"*** " + ultimos4(valor_normalizado)`.
  - tarjeta: `"**** " + ultimos4(valor_normalizado)`.
  - genérico/otros: `"*** " + ultimos4`.
  - Si el valor tiene <4 dígitos: se revelan los que haya (o ninguno). Se normaliza el número
    (quitar espacios/guiones) reutilizando el criterio de `shared/identificadores.py`.
- **Rationale**: determinista (Principio VII), revela a lo sumo los últimos 4 (uso común en banca),
  y el `mostrar` no es sensible pero no se guarda para minimizar almacenamiento (FR-019).
- **Alternativas descartadas**: enmascarar en la tool del agente → NO, el servicio es la única fuente
  del `mostrar` y el agente nunca ve el valor completo para enmascararlo.

## D5 — Autorización por scope de tipo sobre endpoint genérico

- **Decisión**: endpoint genérico (`/v1/tokens`) con el **tipo como dato** del request; el servicio
  valida que el **token de aplicación** del MCP llamador tenga el scope del tipo pedido
  (`tokens:{tipo}:emitir` / `tokens:{tipo}:resolver`). Un tipo sin scope ⇒ 403 `SCOPE_INSUFICIENTE`,
  auditado, sin revelar si el `id_ref` existía.
- **Rationale**: mantiene **mínimo privilegio por tipo** (Principio X) sobre un modelo genérico: el
  MCP de Cuentas solo obtiene `tokens:cuenta:*`, el de Tarjetas `tokens:tarjeta:*`.
- **Modo de prueba (SEC-005)**: sin authorization server real, el token de aplicación **no se
  verifica criptográficamente**; el servicio funciona en modo relajado apoyándose en el aislamiento
  de red (`manubank-vault`). Misma clase que **SEC-002** (tramo gateway→MCP). Se registra en
  `WARNING.MD` como **SEC-005** y solo se usa en entorno de prueba.
- **Alternativas descartadas**: endpoints por-tipo con un scope por ruta (borrador `tokenizacion.yaml`)
  → descartado por el clarify (modelo genérico). Autorizar por pertenencia en el vault → PROHIBIDO
  (el vault no consulta el core; la pertenencia es aguas arriba/abajo).

## D6 — Disciplina fake-first (sin Redis/red en tests)

- **Decisión**: dos piezas simétricas a `CoreCuentasHttp`/`CoreCuentasFake`:
  - `AlmacenEnMemoria` (en `src/tokenizacion/almacen.py`): dict en memoria con **reloj inyectado**
    (`ahora: datetime` por operación, como `consultar_movimientos`), que modela TTL comparando
    instantes. Para TTL, guarda `(valor, tipo, expira_en)` y purga perezosamente al leer.
  - `TokenizacionFake` (en `src/tokenizacion/cliente_fake.py`): implementa el Protocolo
    `ClienteTokenizacion` ejecutando el `vault` sobre `AlmacenEnMemoria`, sin HTTP. Lo usan los
    tests (vía conftest) y los servers locales con `MANUBANK_TOKENIZACION_FAKE=true`.
  - `TokenizacionHttp` (en `src/shared/tokenizacion_cliente.py`): cliente real httpx → servicio.
- **Rationale**: respeta "los tests usan dobles y no requieren red" (CLAUDE.md). El reloj inyectado
  permite probar expiración a los 15 min y TTL de conversación de forma determinista (SC-003) sin
  dormir ni depender de Redis.
- **Alternativas descartadas**: `fakeredis` como dep de test → añade peso y acopla a la semántica de
  Redis; el `AlmacenEnMemoria` prueba la **lógica del vault**, que es lo que importa.

## D7 — Objetivo de rendimiento (ítem Outstanding del clarify)

- **Decisión**: **p95 < 50 ms** por operación emitir/resolver en local con Redis; lote de hasta 50
  ítems en **una** llamada atómica (pipeline/`MULTI` de Redis). Sin objetivo de escala/concurrencia
  elevada (servicio interno).
- **Rationale**: es una llamada de red interna + 1–2 operaciones Redis; 50 ms deja margen holgado y
  es verificable. El rate limit (del contrato) protege de bucles de un MCP, no de abuso externo.

## D8 — Auditoría del servicio (Principio XI)

- **Decisión**: el servicio reutiliza `shared/auditoria.py`. Operaciones: `tokenizar`,
  `resolver_token`, `cerrar_conversacion`. `num_items` = nº de ítems del lote; `periodo = None`.
  Para el resultado de resolución inválida se **amplía aditivamente** `Resultado` con
  `token_invalido` (neutro; no revela causa). Nunca se registra el valor, el `id_ref` ni el `mostrar`.
- **Rationale**: un solo módulo de auditoría, neutro de capacidad, sin PII. Ampliación aditiva (no
  rompe sitios de llamada de 001/003/004/005/007).

## Threat Model del incremento (deltas sobre features previas)

| ID | Amenaza | Vector | Mitigación en este diseño |
|----|---------|--------|----------------------------|
| TM-T1 | Reversión del `id_ref` a PII | `id_ref` derivado del valor o con baja entropía | `id_ref` aleatorio CSPRNG ≥128 bits, sin relación con el valor (D3) |
| TM-T2 | Enumeración de referencias | Sondear `resolve` con `id_ref` inventados para distinguir válido/ajeno/expirado | Respuesta **indistinguible** única (FR-009/D2); auditar sin revelar causa |
| TM-T3 | Cruce entre conversaciones/usuarios | Resolver un `id_ref` de otra partición | Aislamiento **estructural** por partición hasheada; no se compara nada (D2) |
| TM-T4 | PII en logs/claves | `sub`/valor/`mostrar` en auditoría o en claves Redis | Partición y `sub` hasheados; claves sin valor; auditoría neutra (D8/Principio XI) |
| TM-T5 | Exposición del vault al agente | Publicar el servicio en el Gateway | El vault **no** es target; red `manubank-vault` sin el agente ni el Gateway (Principio X, SC-006) |
| TM-T6 | Fuga del valor resuelto al LLM | El MCP devuelve el `valor` al agente | `valor` es de uso **interno**; la tool solo expone `{id_ref, mostrar}` (FR-010/FR-023) |
| TM-T7 | Confianza en el `mostrar` enviado por el agente | Tratar el `mostrar` como prueba de acceso/pertenencia | El `mostrar` no autoriza nada; solo el `id_ref` resuelve y la pertenencia es aguas arriba (FR-024) |
| TM-T8 | Suplantación de MCP ante el vault | Un componente no autorizado emite/resuelve | Scope por tipo en token de aplicación (D5); en prueba, aislamiento de red → **SEC-005** |
| TM-T9 | Caída de Redis tratada como "sin datos" | El MCP continúa y expone el valor en claro como fallback | Fallo del vault ⇒ `error_origen` en el MCP; **nunca** fallback en claro (FR-022/FR-026) |

## Brechas afectadas (resumen, detalle en `WARNING.MD`)

- **SEC-001** y **SEC-003** → se **CIERRAN** al integrar en cuentas y tarjetas (tests objetivo XPASS).
- **SEC-004** → sigue **Abierta**; nota aditiva (gap del selector de movimientos; tokenización de
  movimientos y saneo de glosa = seguimiento).
- **SEC-005** (NUEVA, Media) → tramo MCP→vault sin token de aplicación verificado en entorno de prueba
  (aislamiento de red) + vault en modo relajado. Análoga a SEC-002. Solo entorno de prueba.
