# ManuBank — Agente bancario

Agente conversacional bancario construido **módulo a módulo**, cuyo objetivo rector es
**identificar brechas de seguridad**. Capacidades actuales, cada una como una tool del agente
(LangChain + Claude) → **MCP Gateway (agentgateway)** → su MCP → core:

- **Consulta de cuentas** (`consultar_cuentas` → MCP de Cuentas): tipo, moneda, saldo, estado.
- **Consulta de tarjetas** (`consultar_tarjetas` → MCP de Tarjetas): tipo, marca, moneda, estado
  y si las **compras por internet** y las **compras en el extranjero** están habilitadas o
  deshabilitadas. Ver [`specs/003-mcp-tarjetas`](specs/003-mcp-tarjetas/spec.md).
- **Consulta de movimientos** (`consultar_movimientos_cuenta` / `consultar_movimientos_tarjeta` →
  MCP de Cuentas / Tarjetas): por movimiento, fecha, hora, glosa, moneda, **importe** (cargo/abono
  con signo) y **saldo** resultante; por defecto el **mes actual**, con opción a meses previos.
  Cada consulta se acota a **un producto concreto**, indicado con un selector **obligatorio**
  (`[015]`): el **`id_ref` opaco** devuelto por una consulta previa de cuentas/tarjetas, que el MCP
  resuelve contra el vault (nunca el agente) y valida la **pertenencia** aguas arriba con el JWT; si
  el producto es ajeno, inexistente o el selector no se indica, responde `no_pertenece` de forma
  **indistinguible** (anti-enumeración). **No** existe consulta agregada "todos los productos":
  preguntas transversales (p. ej. **cargos duplicados** en cuentas y tarjetas) se resuelven
  **producto a producto** (una consulta por `id_ref`). Los resultados se **ordenan por recencia** y
  se muestran los **10 más recientes** por producto, con opción a **ver el resto** (continuación por
  `desde`); si no se indica el mes, el agente **confirma** el periodo asumido. La **glosa** de cada
  movimiento se **sanea de forma determinista en el MCP** antes de llegar al LLM (`[016]`): se
  neutralizan los vehículos de inyección (dato no confiable, TM9) y se redactan los identificadores
  embebidos (p. ej. un número de cuenta dentro del texto → `***4444`); el nombre de comercio se
  conserva legible.
  Ver [`specs/004-consulta-movimientos`](specs/004-consulta-movimientos/spec.md),
  [`005-movimientos-pertenencia`](specs/005-movimientos-pertenencia/spec.md),
  [`007-movimientos-paginacion`](specs/007-movimientos-paginacion/spec.md),
  [`009-movimientos-idref`](specs/009-movimientos-idref/spec.md),
  [`015-movimientos-idref-obligatorio`](specs/015-movimientos-idref-obligatorio/spec.md) y
  [`016-saneo-glosa`](specs/016-saneo-glosa/spec.md).
- **Tokenización de PII** (servicio interno `src/tokenizacion/`): las consultas de cuentas y tarjetas
  ya **no** devuelven el número en claro, sino una **referencia opaca** (`id_ref`) + el número
  **enmascarado** (`masked`, p. ej. `*** 1234`). El servicio es interno —nunca se publica en el
  gateway— y guarda la relación `id_ref → valor` en **Redis** con vigencia de **15 min**; el valor
  real solo lo resuelve el MCP, nunca el agente. Ver [`specs/008-tokenizacion-pii`](specs/008-tokenizacion-pii/spec.md).
- **LLM Gateway + trazabilidad** (`[011]`): el agente tampoco llama a Claude directamente —el
  **modelo** también sale por el gateway, que custodia la `ANTHROPIC_API_KEY`—, y agentgateway emite
  **trazas** (un span por llamada al modelo y uno por herramienta) hacia **Jaeger** para ver una
  conversación completa. Las trazas solo llevan metadatos (modelo, tokens, herramienta, duración,
  estado) y se correlacionan por `conversacionId`: **nunca** número/`id_ref`/`sub`/glosa/tokens ni
  contenido de mensajes. Ver [`specs/011-trazabilidad-llm-gateway`](specs/011-trazabilidad-llm-gateway/spec.md).
- **Identidades con Keycloak** (`[017]`): un **authorization server** (Keycloak) emite y firma el **JWT
  de usuario** y da **identidad de servicio** a cada componente; la frontera **verifica** el JWT de
  usuario **offline** contra el JWKS del realm (firma + `exp`/`iss`/`aud`). El JWT se entrega al agente
  **fuera de banda** y nunca pasa por el modelo (Principio IV). Cierra **SEC-011** (identidad
  autoafirmada). Ver [`specs/017-keycloak-identidades`](specs/017-keycloak-identidades/spec.md).
- **Gestión de reclamos** (`preparar_reclamo` / `presentar_reclamo` / `consultar_reclamos` → MCP de
  Reclamos): primera **operación con efecto** (Principio VIII), en **dos pasos** con un token de
  confirmación de un solo uso que es, a la vez, el gate verificable en código y la clave de
  idempotencia. Ver [`specs/013-gestion-reclamos`](specs/013-gestion-reclamos/spec.md).
- **Pago/transferencia** (`preparar_pago` / `confirmar_pago` → MCP de Cuentas, `[019]`): segunda
  **operación con efecto**. `preparar_pago` valida la cuenta **origen por `id_ref`**, enmascara origen y
  beneficiario, sanea el concepto, **registra la reserva** en el core (valida fondos, sin retener) y
  devuelve un `payment_id`; `confirmar_pago` conduce la **autorización fuerte por enlace** (`[030]`, ver
  abajo) y el banco captura por `payment_id` (ejecuta con la instrucción guardada). El `payment_id` del
  patrón de dos pasos es el **gate** del Principio VIII y la clave de idempotencia (`payment_id→folio`, no
  duplica). El MCP sigue **sin puerto de host** (Principio X).
  Ver [`specs/019-pago-transferencia-stepup`](specs/019-pago-transferencia-stepup/spec.md) y
  [`specs/020-pago-reserva-y-vinculo`](specs/020-pago-reserva-y-vinculo/spec.md) (reserva/captura en el core).
- **Step-up de pago retirado y re-introducido por enlace** (`[029]` → `[030]`): `029` retiró el step-up
  frágil basado en Device Grant + node-oidc-provider (regresión SEC-019). `030` **re-introduce la
  autorización fuerte** por un camino estándar y cerrable: **Authorization Code + PAR + PKCE + private_key_jwt
  sobre Keycloak**, con el **banco (core) como cliente OAuth** y un **borde fino + nginx** (2 rutas públicas)
  que recibe el navegador. El cliente aprueba abriendo un enlace, se autentica con factor fuerte y el banco
  verifica a la vuelta —offline, fail-closed— el **binding** (`state`↔reserva), la **identidad** (`sub`==dueño),
  el **`acr`** y el **`iss`**, antes de **autorizar+capturar** atómico. El enlace lo intercepta el cliente del
  agente (nunca el modelo); el MCP sigue **sin puerto**. Como Keycloak no tiene RAR, el detalle no viaja al AS:
  el binding lo sostiene el banco (residual **SEC-021**). **Cierra SEC-019, re-cierra SEC-015**; abre SEC-020/021.
  Verificado **offline** (AS fake) **y en vivo end-to-end** (PAR → login fuerte en Keycloak → captura con folio). Ver
  [`specs/030-pago-stepup-authcode-par`](specs/030-pago-stepup-authcode-par/spec.md).
- **Transferencias habilitadas en el agente** (`[022]`): se retira del system prompt la restricción de
  "solo lectura / no transferencias" y se generaliza el gate de confirmación (Principio VIII) a
  **cualquier acción con efecto**, sin nombrar tools (Principio I). El backend y las tools de pago ya
  existían (`019`/`020`); además se **completó el cableado OBO** que faltaba: los scopes
  `cuentas:pagos:preparar` y `cuentas:pagos:confirmar` se **definen en el realm**, se asignan al cliente
  `gateway-manubank` y se **piden en el canje OBO** del target `mcp-cuentas` (antes el token delegado no
  los llevaba y todo pago caía en `no_autenticado`). Verificado en vivo: una transferencia produce
  `preparar_pago → pago_preparado` (reserva en el core) y el agente pide confirmación explícita antes de
  capturar. Además se **endureció el comportamiento de sesión**: el modelo **ya no juzga** si hay una
  sesión activa (reformulación del system prompt) — el "inicia sesión" lo dispara **solo** un
  `no_autenticado` de herramienta, no una corazonada del LLM (el JWT es invisible al modelo, Principio
  IV; quien valida la identidad es la frontera/MCP). Esto elimina un falso "inicia sesión" intermitente
  que aparecía según el fraseo de la consulta.

El agente **solo** alcanza los MCP —y, desde `011`, también el modelo— a través del gateway
(frontera de confianza, Principio IV/X): el gateway exige una credencial de aplicación y los MCP
quedan aislados en una red interna sin puerto de host. Cada capacidad nueva se publica como un
**target** más del mismo gateway, sin que el agente conozca su dirección interna. Ver
[`specs/002-gateway-agentgateway`](specs/002-gateway-agentgateway/spec.md).

La **descripción y el schema** de cada tool los publica el propio MCP (`tools/list`) y el agente los
toma de ahí (fuente única): el wrapper del agente solo inyecta el JWT desde el contexto —que **nunca**
aparece en el schema que ve el LLM (Principio IV)— y transforma la salida a `{estado, mensaje, datos}`.
Ver [`specs/012-descripciones-tools-mcp`](specs/012-descripciones-tools-mcp/spec.md).

### Diagrama de componentes

```mermaid
flowchart LR
    subgraph zona_llm["Zona del LLM (solo ve resúmenes)"]
        agente["Agente<br/>LangChain + Claude<br/>tools: consultar_cuentas · consultar_tarjetas ·<br/>consultar_movimientos_cuenta/_tarjeta ·<br/>preparar_reclamo · presentar_reclamo · consultar_reclamos ·<br/>preparar_pago · confirmar_pago"]
    end

    subgraph frontera["Frontera de confianza / egress único"]
        gw["LLM + MCP Gateway<br/>(agentgateway)<br/>exige app-token (Authorization) + valida el JWT de usuario (jwtAuth: JWKS · iss · aud)<br/>[018] canjea OBO por target (token delegado: aud=ese MCP + scope)<br/>custodia ANTHROPIC_API_KEY · emite trazas"]
    end

    subgraph red_interna["Red interna (sin puerto de host)"]
        mcp_c["MCP de Cuentas<br/>src/mcp_cuentas"]
        mcp_t["MCP de Tarjetas<br/>src/mcp_tarjetas"]
        mcp_r["MCP de Reclamos<br/>src/mcp_reclamos<br/>(escritura: dos pasos + token)"]
        core["Core bancario<br/>(pertenencia por JWT del usuario)"]
    end

    subgraph red_vault["Red privada manubank-vault (nunca target del gateway)"]
        vault["Tokenización de PII<br/>src/tokenizacion<br/>id_ref ↔ valor · TTL 15 min"]
        redis[("Redis")]
    end

    subgraph red_obs["Red manubank-observabilidad (sin el agente)"]
        jaeger["Jaeger<br/>trazas: spans de modelo y herramienta<br/>sin PII · UI solo prueba"]
    end

    subgraph red_auth["Authorization server (borde + interna + vault · nunca target del gateway)"]
        keycloak["Keycloak<br/>[017] realm versionado · firma el JWT de usuario (direct-grant)<br/>identidad de servicio (client-credentials)<br/>audiencias por consumidor · scopes de vault por MCP<br/>[030] AS del step-up de pago: Auth Code (RFC 6749) + PAR (RFC 9126) + PKCE (RFC 7636) + iss (RFC 9207)"]
    end

    subgraph red_pagos["Borde de pagos [030] (nunca target del gateway)"]
        borde["Borde de pagos<br/>src/pagos_borde · nginx + app fino<br/>2 rutas (TLS): /pagar · /callback<br/>relaya al core · sin secretos ni crypto"]
    end

    agente -- "modelo (anthropic/…) · sin la clave del proveedor<br/>+ herramientas (MCP) · app-token (Authorization) + JWT de usuario (x-user-authorization)<br/>+ traceparent + x-conversation-id" --> gw
    gw -- "llamada al modelo (clave real)" --> anthropic["Proveedor del modelo<br/>(Anthropic)"]
    gw -- "target: cuentas · token delegado (OBO)" --> mcp_c
    gw -- "target: tarjetas · token delegado (OBO)" --> mcp_t
    gw -- "target: reclamos · token delegado (OBO)" --> mcp_r
    gw -- "trazas OTLP (metadatos)" --> jaeger
    mcp_c -- "JWT de usuario" --> core
    mcp_t -- "JWT de usuario" --> core
    mcp_r -- "JWT de usuario" --> core
    mcp_c -- "tokeniza salida / resuelve id_ref" --> vault
    mcp_t -- "tokeniza salida / resuelve id_ref" --> vault
    vault --> redis
    keycloak -. "emite/firma JWT de usuario (fuera de banda)" .-> agente
    gw -. "[018] valida JWT de usuario (JWKS) + canje OBO/token-exchange (RFC 8693)" .-> keycloak
    mcp_c -. "verifica JWT (JWKS, RS256)" .-> keycloak
    mcp_t -. "verifica JWT (JWKS, RS256)" .-> keycloak
    mcp_r -. "verifica JWT (JWKS, RS256)" .-> keycloak
    vault -. "[018] verifica token delegado (aud + scope) · fake en el demo" .-> keycloak
    cliente(["Cliente<br/>(navegador)"]) -- "[030] abre el enlace del pago (el modelo NUNCA lo ve)" --> borde
    borde -- "[030] inicia autorización / reenvía la vuelta (code, state, iss · RFC 9207)" --> core
    borde -. "[030] redirige el navegador a Keycloak (Authorization Code · RFC 6749)" .-> cliente
    cliente -. "[030] login fuerte + aprobación (PKCE · RFC 7636)" .-> keycloak
    core -. "[030] cliente OAuth: PAR (RFC 9126) + canje del código + verifica token JWT (RFC 9068)<br/>client-secret (prod: private_key_jwt · RFC 7523) · binding state↔reserva · sub==dueño · acr · iss (RFC 9207)" .-> keycloak
    mcp_c -. "[030] sondea estado de la reserva (polling)" .-> core

    %% [030] Flujo de pago por enlace resaltado en naranja
    classDef pago fill:#fff0dd,stroke:#d9480f,stroke-width:2px,color:#000;
    class borde,cliente pago;
    linkStyle 18,19,20,21,22,23 stroke:#d9480f,stroke-width:2px;
```

> El LLM **nunca** toca el core ni el vault: solo ve `ResumenCuenta`/`ResumenTarjeta`/`ResumenMovimiento`
> (con `id_ref` + `masked`, no el número). El vault **no** es alcanzable por el gateway (Principio X), y
> `[011]` el **agente** no comparte la red de Jaeger (añadir trazas no le abre ruta a MCP/vault).


> ⚠️ **Brechas** (ver [`WARNING.MD`](WARNING.MD)). **Usar solo con datos y entorno de prueba.**
> - **SEC-001**: ✅ **Cerrada** por `008` — las cuentas ya se tokenizan (`id_ref` + enmascarado).
> - **SEC-002**: ✅ **Cerrada** por `018` (OBO / token-exchange) — el gateway **valida el JWT de usuario**
>   en el borde (`jwtAuth` · JWKS · `iss`/`aud`) y **canjea** un token delegado por target (`aud`=ese MCP
>   + scope) que cada MCP **verifica** como resource server. Integración agente→gateway→MCP **verificada
>   en vivo**.
> - **SEC-003**: ✅ **Cerrada** por `008` — las tarjetas (PAN) ya se tokenizan. Los flags de compras
>   por internet / en el extranjero no son sensibles.
> - **SEC-004**: la **salida** de movimientos. `009` tokenizó el **selector de entrada** (`id_ref`), `016`
>   **sanea la glosa** (neutraliza inyección/TM9 + redacta identificadores embebidos) y se **eliminó el
>   número de producto** del detalle (una consulta = un producto, ya dado por el `id_ref`). La brecha
>   permanece **abierta** solo por el **residuo inherente**: el **nombre de comercio** de la glosa sigue
>   en claro. Pendiente: decidir qué hacer con esa glosa (tokenizar / minimizar / aceptar formalmente).
> - **SEC-005**: ✅ **Cerrada (diseño)** por `018` — el vault verifica el token delegado (`aud=manubank-vault`
>   + scope de tipo) y exige scope. **En el demo** los MCP de cuentas/tarjetas corren con vault **en
>   memoria** (`MANUBANK_TOKENIZACION_FAKE=true`); el canje **MCP→vault en vivo** queda pendiente (misma
>   cascada de audiencias; ver WARNING.MD).
> - **SEC-006** (`[011]`): la **UI de Jaeger** se publica al host **sin autenticación** (solo prueba);
>   las trazas no llevan PII ni contenido. (Y **SEC-007** queda *condicional*: pendiente de verificar
>   en runtime que la versión fijada del gateway no capture el contenido de mensajes.)
> - **SEC-011** (`[017]`): ✅ **Abordada** — el JWT de usuario lo emite **Keycloak** y la frontera lo
>   **verifica** (firma RS256 + `exp`/`iss`/`aud`); un `sub` forjado o un JWT expirado se rechazan.
>   Fuera de la ruta de prueba (`MANUBANK_AUTH_FAKE`), sin verificación configurada los servicios no
>   arrancan (fail-closed).
> - **SEC-012** (`[017]`): la **consola de admin de Keycloak** (<http://localhost:8081>) y los secretos
>   del realm de prueba están **sin endurecer** (solo entorno de prueba; clase SEC-006).
> - **SEC-008** (`[013]`): la **descripción libre del reclamo** viaja en claro al contexto del LLM (clase
>   SEC-004 / inyección almacenada). **Abierta**; mitigada como dato, nunca como instrucción.
> - **Cadena de pago/step-up** (`[019]`→`[030]`): **SEC-016** ✅ cerrada por `020` (reserva/captura en el
>   core); **SEC-015** ✅ re-cerrada por `030` (binding verificado a la vuelta, del lado del banco);
>   **SEC-019** ✅ cerrada por `030` (re-introducida la autorización fuerte por enlace, Auth Code + PAR +
>   PKCE sobre Keycloak). **Nuevas de `030` (demo)**: **SEC-020** (superficie del borde + nginx/TLS
>   self-signed + clave del `private_key_jwt`) y **SEC-021** (`acr`/MFA residual + el AS no atestigua
>   importe/beneficiario; el binding lo sostiene el banco). **SEC-017** (tramo MCP→core relajado en el demo)
>   y **SEC-013** (features *preview* de Keycloak para OBO) siguen **aceptadas**. Ver [`WARNING.MD`](WARNING.MD).

Arquitectura, convenciones y disciplina de versiones: ver [`CLAUDE.md`](CLAUDE.md).

## Requisitos

- Python 3.11+ (para las pruebas y el modo local)
- Docker + Docker Compose (para el flujo completo a través del gateway)
- Una `ANTHROPIC_API_KEY` para conversar con Claude (créala en https://console.anthropic.com).
  No es necesaria para correr las pruebas ni para validar la frontera (ver más abajo).

## Instalación

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

Configura el entorno copiando la plantilla y rellenando tu key:

```bash
cp .env.example .env
# edita .env y pon ANTHROPIC_API_KEY=sk-ant-...
```

`.env` está en `.gitignore`. **`[023]` Por defecto el MCP de cuentas usa el CORE REAL**
(`MANUBANK_CORE_FAKE=false` es el default; apunta a `:9004`): en ejecución nunca se sirven datos fake y,
si el core no responde, la consulta devuelve `error_origen` (sin fallback a datos de demostración). El
**core en memoria** (`CoreCuentasFake`, con clientes de prueba: `cli-001` tiene cuentas y tarjetas —una
con compras por internet habilitadas y en el extranjero deshabilitadas, otra con un flag no informado—;
`cli-002` no tiene ninguna) queda **confinado a pruebas** y requiere opt-in explícito
`MANUBANK_CORE_FAKE=true` (útil para depurar un MCP en local sin levantar el core). Las pruebas lo
**inyectan** directamente, así que corren sin red con `.venv/bin/python -m pytest -q`. El MCP de
**tarjetas/reclamos** sigue con su core en memoria (`MANUBANK_CORE_FAKE=true` en el compose).

**Identidad (`[017]`)**: el JWT de usuario lo **emite y firma Keycloak** (authorization server) y la
frontera lo **verifica** (firma RS256 + `exp`/`iss`/`aud` contra el JWKS del realm). El agente **no**
autofirma tokens: el JWT se mina **fuera de banda** con `scripts/token_usuario.py` y se le pasa por
`MANUBANK_DEMO_JWT` (ver el flujo de abajo). Fuera de ese flujo, sin `MANUBANK_OIDC_ISSUER` configurado
los servicios **no arrancan** (fail-closed, cierra **SEC-011**); la ruta sin verificar queda **solo**
para las pruebas unitarias offline (`MANUBANK_AUTH_FAKE=true`).

La credencial de aplicación agente→gateway viene de `.env`: `MANUBANK_GATEWAY_APP_TOKEN` (la que
envía el agente) debe coincidir con `MANUBANK_GATEWAY_API_KEY` (la que exige el gateway). En
`.env.example` ambas traen un valor ficticio de prueba ya coincidente.

## Ejecutar y probar (Docker Compose, a través del gateway)

Este es el flujo real de la arquitectura: el agente pasa por **agentgateway**.

```bash
# 1a) [030] Genera el cert TLS del borde de pagos ANTES de levantarlo (sin pagos.crt/pagos.key el
#     contenedor `pagos-borde`/nginx no arranca). Es idempotente; para SOLO consultas puedes omitir el borde.
./src/pagos_borde/nginx/tls/gen-cert.sh

# 1b) Levanta TODO el stack, incluido el borde de pagos:
docker compose up -d --build keycloak core-cuentas mcp-cuentas mcp-tarjetas mcp-reclamos tokenizacion \
  redis agentgateway jaeger pagos-borde-app pagos-borde
#    [030] `pagos-borde` (nginx, TLS :9007) + `pagos-borde-app` (FastAPI fino): reciben el navegador para la
#     autorización fuerte del pago y relayan al core; exponen SOLO 2 rutas, NO son target del gateway, el MCP
#     sigue sin puerto. Para abrir el enlace en el navegador hace falta además /etc/hosts (una vez) → ver el
#     flujo 5 / "Probar el pago por enlace [030]" → C.1.
#     [030] Integración viva VALIDADA end-to-end (PAR + login fuerte + captura). El core es cliente OAuth
#     con client-secret; el cliente `core-pago-cliente` del realm trae PAR+PKCE+mapper de `sub`.
#    ⚠️ ORDEN: agentgateway hace fetch del JWKS de Keycloak al arrancar; si Keycloak aún no está listo,
#     el gateway SALE con error. Si pasa (o tras recrear Keycloak): `docker compose up -d agentgateway`.
#    [021] core-cuentas es el microservicio bancario real (FastAPI + SQLite durable): el MCP de cuentas lo
#     consulta por la red privada manubank-core (MANUBANK_CORE_FAKE=false), sin puerto de host ni target del
#     gateway (Principio X). La BD se siembra sola al primer arranque y persiste en un volumen. El tramo
#     MCP→core corre relajado en el demo (reenvía el JWT de usuario; canje OBO fake, WARNING.MD → SEC-017).
#    [017] keycloak (authorization server) importa el realm de prueba (keycloak/realms/manubank-realm.json);
#     multi-homeado en borde/interna/vault, NO es target del gateway (Principio X). Consola: http://localhost:8081
#     (puerto de host configurable con KC_HOST_PORT; interno siempre 8080). Si choca, para el otro servicio.
#    (tokenizacion y redis viven en la red privada manubank-vault, solo alcanzable por los MCP;
#     [018] en el demo los MCP de cuentas/tarjetas usan el vault EN MEMORIA (MANUBANK_TOKENIZACION_FAKE=true)
#     para no requerir el canje MCP→vault en vivo; ver WARNING.MD → SEC-005)
#    [011] Jaeger recibe las trazas del gateway; su UI (solo prueba) está en http://localhost:16686
#    La ANTHROPIC_API_KEY la consume el servicio `agentgateway` (LLM Gateway), no el agente.

# 2) [017] Mina el JWT del usuario en Keycloak (direct-grant) y pásalo fuera de banda. El agente NO
#    lo autofirma: sin MANUBANK_DEMO_JWT aborta con un mensaje claro.
export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"

# 3) FLUJO — Consultas (solo lectura): cuentas, tarjetas y movimientos. Va agente → gateway → MCP →
#    core/vault. Requiere ANTHROPIC_API_KEY en .env. Nota: `agent` NO se construyó en el paso 1 → usa
#    --build (o `docker compose build agent` antes); sin --build, `run` reutiliza una imagen vieja.
docker compose run --rm --build -e MANUBANK_DEMO_JWT agent "¿me muestras mis cuentas?"
docker compose run --rm -e MANUBANK_DEMO_JWT agent "¿qué tarjetas tengo y puedo comprar por internet y en el extranjero?"
docker compose run --rm -e MANUBANK_DEMO_JWT agent "¿qué movimientos tuve este mes en mi cuenta de ahorros?"
docker compose run --rm -e MANUBANK_DEMO_JWT agent "¿y en octubre?"   # periodo relativo: el modelo traduce a año/mes

# 4) FLUJO — Reclamos ([013], escritura de DOS pasos: preparar → presentar con token de confirmación).
#    El agente muestra el detalle y PIDE CONFIRMACIÓN antes de registrar; luego se consultan. Requiere TTY:
docker compose run --rm --build -it -e MANUBANK_DEMO_JWT agent -i
#   tú> quiero reclamar un cargo que no reconozco en mi cuenta de ahorros de este mes
#   tú> sí, confírmalo              # el agente presenta el reclamo y devuelve el folio
#   tú> ¿qué reclamos tengo?

# 5) FLUJO — Pago/transferencia por enlace ([019]/[030], escritura con autorización FUERTE). El agente prepara
#    (reserva en el core), muestra origen/beneficiario ENMASCARADOS + importe y pide confirmar; al confirmar,
#    el CLIENTE (no el LLM) valida y muestra el ENLACE del borde (https://pagos.manubank.test:9007/pagar/...); lo
#    abres, te autenticas con factor fuerte en Keycloak y apruebas; el banco verifica y captura; el agente da
#    el folio. El borde ya está arriba (paso 1b); para abrir el enlace en el navegador añade las entradas de
#    /etc/hosts (una vez). Detalle y pruebas por nivel: "Probar el pago por enlace [030]" más abajo.
docker compose run --rm --build -it -e MANUBANK_DEMO_JWT agent -i
#   tú> transfiere 50 soles de mi cuenta de ahorros a la cuenta 0099-8877-6655-4321, concepto pago almuerzo

# 6) FLUJO — Chat interactivo (REPL: escribe, Enter, respuesta, repite; 'salir' o Ctrl-D). Necesita -it + -i:
docker compose run --rm --build -it -e MANUBANK_DEMO_JWT agent -i

# 7) (opcional) Shell del contenedor para depurar (sobrescribe el entrypoint; el prompt `#` es de sh, NO
#    acepta lenguaje natural). Dentro: python -m src.agent.main "mensaje"  |  python -m src.agent.main -i
docker compose run --build -it --entrypoint sh agent
```

El compose ya conecta el agente al gateway (`MANUBANK_MCP_GATEWAY_URL=http://agentgateway:3000/mcp`),
le pasa la credencial de aplicación y lee `ANTHROPIC_API_KEY` de `.env`. `[017]` El **JWT del usuario**
lo debes **minar en Keycloak** (paso 2) y propagar con `-e MANUBANK_DEMO_JWT`; para otro cliente, cambia
el `--sub`/`--conv` del helper. `--build` solo es necesario tras cambiar el código del agente.

En el **modo interactivo** (`-i`) mantienes una conversación con contexto entre mensajes; se sale con
`salir` (o `Ctrl-D`):

```text
ManuBank — chat interactivo. Escribe tu consulta y pulsa Enter.
Para salir: 'salir' (o Ctrl-D).

tú> ¿qué movimientos tuve este mes en mi cuenta?
ManuBank> ...
tú> ¿y en octubre?
ManuBank> ...
tú> salir
```

**Consola de admin de agentgateway** (⚠️ sin autenticación; solo inspección local):
<http://localhost:15000/ui>. Readiness: `curl -sf http://localhost:15021/healthz/ready`.

Para parar y limpiar: `docker compose down -v`.

### Probar el pago por enlace (`[030]`)

La autorización fuerte del pago (Auth Code + PAR + PKCE sobre Keycloak, con el **banco/core como cliente
OAuth** y un **borde fino + nginx** para el navegador) se prueba en tres niveles: **A)** offline con dobles,
**B)** el borde aislado, **C)** el flujo vivo end-to-end.

**A) Offline, sin red (lo verificado en CI):** el núcleo —verificación del `state` de un solo uso, `iss`,
token, binding `state`↔reserva, `sub`==dueño y `acr`, y la captura atómica— se prueba con un **AS fake**
(`ClienteOIDCFake`), sin Keycloak ni navegador:

```bash
# Step-up del banco (camino feliz + negativas: iss/sub/acr/token/state) y el borde (relay + 2 rutas):
.venv/bin/python -m pytest -q tests/unit/test_core_autorizacion.py tests/contract/test_borde_pagos.py
# Flujo pollable del MCP y del wrapper del agente (enlace fuera del LLM) + reserva/captura:
.venv/bin/python -m pytest -q tests/contract/test_mcp_pagos.py tests/contract/test_agent_tool_pagos.py \
  tests/integration/test_sec016_reserva.py tests/evals/estructurales/test_principio_viii_pago.py
```

Esperado: todo verde. Cubre US1 (pago completo), US2 (solo ese pago/dueño), US3 (frontera) y US4
(idempotencia). El `acr` insuficiente, el `iss` ajeno y el `state` reusado se ejercitan con dobles (no hay
MFA real en el Keycloak del demo — **SEC-021**).

**B) Servicio del borde aislado (sin Keycloak):** levanta solo el borde + el core y comprueba que nginx
expone **exactamente** dos rutas con TLS:

```bash
./src/pagos_borde/nginx/tls/gen-cert.sh                 # cert self-signed (demo, SEC-020)
docker compose up -d --build core-cuentas keycloak pagos-borde-app pagos-borde
# El enlace por pago (el core responde 404/410 si el payment_id no existe aún → "enlace no válido"):
curl -k https://localhost:9007/pagar/pay_demo           # 200 con la página del banco si hay reserva
curl -k -o /dev/null -w "%{http_code}\n" https://localhost:9007/otra-ruta   # 404 (superficie mínima)
```

**C) Flujo vivo end-to-end (agente → enlace → login fuerte → captura):** requiere el stack completo con el
**borde ya levantado** (pasos 1a–1b), `ANTHROPIC_API_KEY` y un navegador:

```bash
# C.1 Solo para el navegador (una vez): /etc/hosts para resolver el borde y Keycloak
echo "127.0.0.1  pagos.manubank.test" | sudo tee -a /etc/hosts
echo "127.0.0.1  keycloak"            | sudo tee -a /etc/hosts
# C.2 Pide la transferencia en el REPL (JWT minado en el paso 2):
docker compose run --rm --build -it -e MANUBANK_DEMO_JWT agent -i
# tú> transfiere 500 soles a la cuenta 0099-8877-6655-4321, concepto alquiler
#  → el agente prepara, muestra importe + beneficiario ENMASCARADO y pide confirmar;
#  → al confirmar, el CLIENTE imprime el enlace https://pagos.manubank.test:9007/pagar/<payment_id>
#    (el modelo NUNCA lo ve); lo abres, inicias sesión en Keycloak con factor fuerte y apruebas;
#  → el banco verifica (binding/sub/acr/iss/state) y captura; el agente informa el folio.
```

✅ **Integración viva validada end-to-end** (a diferencia de `024`/`025`, que quedaron en scaffold): PAR →
login fuerte en Keycloak → callback → verificación (binding `state`↔reserva, `sub`==dueño, `iss`) → captura
con débito durable y folio. En el demo el cliente `core-pago-cliente` usa **client-secret** (no
`private_key_jwt`, que queda para producción, FR-003); el realm trae el cliente con **PAR + PKCE + mapper de
`sub`** (sin ese mapper, Keycloak 26 no incluye `sub` en el token porque el realm no crea el scope `basic`).
Si dejas vacía la credencial del cliente, el core cae al **AS fake** y el login real no completa. Brechas del
demo: **SEC-020** (borde/nginx/TLS/secreto del cliente) y **SEC-021** (`acr` residual + binding del lado del
banco). Ver [`specs/030-pago-stepup-authcode-par/quickstart.md`](specs/030-pago-stepup-authcode-par/quickstart.md).

Notas por si no completa en la 1.ª corrida (lecciones de hoy, ya cableadas en el repo): el enlace usa el
**puerto publicado `:9007`**; tras `--force-recreate keycloak` **re-mina el JWT y reinicia gateway+MCP** (rotan
las claves); y recuerda loguearte en el navegador **como `cli-001`** (el `sub` del step-up debe == el dueño).

### Solución de problemas

- **El agente responde "inicia sesión" o `no_autenticado`.** Casi siempre es el **JWT caducado**: el
  token de usuario dura **15 min** (`accessTokenLifespan: 900` del realm). Si lo minaste hace rato
  —sobre todo en una sesión larga del REPL—, re-mínalo y reintenta:
  ```bash
  export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
  ```
  Para descartar expiración puedes inspeccionar el `exp` del token:
  ```bash
  .venv/bin/python -c "import jwt,os,time;c=jwt.decode(os.environ['MANUBANK_DEMO_JWT'],options={'verify_signature':False});print('segs_para_exp', c['exp']-int(time.time()))"
  ```
  (un valor negativo ⇒ ya expiró). El JWT es **invisible al modelo** (Principio IV): quien lo verifica
  es la frontera/MCP, por eso el `no_autenticado` viaja como resultado de herramienta, no como juicio
  del LLM (`[022]`).
- **El REPL (`-i`) sale solo o da `the input device is not a TTY`.** El modo interactivo necesita una
  **terminal real**: usa `-it` y córrelo en una terminal nativa (no en un panel de ejecución del IDE
  ni por una tubería).
- **Keycloak dice "Client not found".** El realm se **importa solo al primer arranque** de Keycloak. Si
  añadiste/cambiaste un cliente (p. ej. `mcp-cuentas`) en `keycloak/realms/manubank-realm.json` con Keycloak
  ya levantado, no lo ve. Recréalo para reimportar:
  ```bash
  docker compose up -d --force-recreate keycloak
  ```
  **OJO**: `start-dev` usa una BD en memoria efímera ⇒ al recrear **rotan las claves de firma** del realm
  ⇒ tu `MANUBANK_DEMO_JWT` anterior deja de validar: **re-mínalo** (comando de arriba). Y como el gateway
  hace fetch del JWKS al arrancar, si se cayó por el race: `docker compose up -d agentgateway`.
- **`[025]` El navegador da `DNS_PROBE_FINISHED_NXDOMAIN` en `http://keycloak:8080/...` durante el login.**
  Falta la entrada de `/etc/hosts`: `127.0.0.1  keycloak` (ver "Probar el pago por enlace [030]" → C.1). Keycloak genera sus páginas de
  login con `KC_HOSTNAME=http://keycloak:8080`; el navegador debe resolver ese host (el compose publica
  `keycloak` también en el host `:8080`). Verifica: `curl -s -o /dev/null -w "%{http_code}\n"
  http://keycloak:8080/realms/manubank/.well-known/openid-configuration` debe dar `200`.

### Validar la frontera sin Claude (opcional)

Comprueba el aislamiento y la credencial **sin** gastar API de Claude, usando el cliente real del
agente contra el gateway ya levantado (paso 1 de arriba):

```bash
set -a; source .env; set +a
# [017] El MCP verifica el JWT contra Keycloak (JWKS): usa el token minado por el helper (paso 2),
# no uno autofirmado (lo rechazaría con no_autenticado).
export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
.venv/bin/python - <<'PY'
import os, warnings; warnings.filterwarnings("ignore")
from src.agent.clients.gateway_bridge import GatewayMcpBridge  # [014] cliente único (sesión persistente)
j = os.environ["MANUBANK_DEMO_JWT"]  # [017] JWT real emitido por Keycloak
url, tok = "http://localhost:3000/mcp", "token-de-prueba-agente"
# [012] se invoca la tool por su nombre base; el JWT viaja como argumento `jwt_usuario`.
# [014] GatewayMcpBridge mantiene UNA sesión viva; conviene cerrarla con .cerrar() al terminar.
c1 = GatewayMcpBridge(url, app_token=tok)
print("E1 con credencial :", c1.invocar("consultar_cuentas_tool", {"jwt_usuario": j})["resultado"]); c1.cerrar()   # ok
c3 = GatewayMcpBridge(url, app_token=None)
print("E3 sin credencial :", c3.invocar("consultar_cuentas_tool", {"jwt_usuario": j})["resultado"]); c3.cerrar()  # error_origen
PY

# E2: con el gateway detenido, no hay ruta directa al MCP → falla de forma controlada:
docker compose stop agentgateway
# (repite el bloque Python: ahora E1 también devuelve 'error_origen')
```

Para tarjetas es idéntico invocando `.invocar("consultar_tarjetas_tool", {"jwt_usuario": j})` sobre
el mismo `GatewayMcpBridge` (un único cliente con sesión persistente sirve todos los targets a través
del gateway; `[014]` añade reintentos y reconexión ante microcortes).

### Modo local sin gateway (solo depurar el MCP)

> ⚠️ Este modo **omite la frontera**: el agente habla directo con el MCP. Úsalo solo para
> depurar el MCP de forma aislada, no para validar la arquitectura.

```bash
# Terminal 1 — un MCP por HTTP (escucha en :8000/mcp); el de cuentas o el de tarjetas.
#   [017] Sin Keycloak, activa la ruta de prueba (MANUBANK_AUTH_FAKE=true); si no, el MCP no arranca
#   (fail-closed). En esa ruta el JWT no se verifica (solo depuración local).
#   [023] Para depurar SIN levantar el core real, usa el doble en memoria con MANUBANK_CORE_FAKE=true
#   (por defecto el MCP de cuentas va al core real en :9004; sin él, las consultas darían error_origen).
MANUBANK_AUTH_FAKE=true MANUBANK_CORE_FAKE=true MANUBANK_MCP_TRANSPORT=streamable-http .venv/bin/python -m src.mcp_cuentas.server
#   (o: .venv/bin/python -m src.mcp_tarjetas.server  |  .venv/bin/python -m src.mcp_reclamos.server)
# Terminal 2 — agente apuntando directo al MCP (el MCP no exige credencial; la frontera se omite).
#   [017] En AUTH_FAKE basta un JWT HS256 de prueba; pásalo por MANUBANK_DEMO_JWT (el agente no lo autofirma):
set -a; source .env; set +a
MANUBANK_AUTH_FAKE=true \
MANUBANK_DEMO_JWT="$(.venv/bin/python -c 'import jwt;print(jwt.encode({"sub":"cli-001","azp":"app","conversacionId":"c1"},"clave-de-prueba",algorithm="HS256"))')" \
MANUBANK_MCP_GATEWAY_URL=http://localhost:8000 \
  .venv/bin/python -m src.agent.main "¿me muestras mis cuentas?"
```

## Ejecutar las pruebas

No requieren Claude, red ni Redis (usan dobles en memoria; el vault de tokenización corre con un
almacén en memoria y reloj inyectado):

```bash
.venv/bin/python -m pytest -q
# un archivo / un caso:
.venv/bin/python -m pytest tests/integration/test_consulta_tarjetas.py
.venv/bin/python -m pytest tests/unit/test_tokenizacion_vault.py       # lógica del vault [008]
.venv/bin/python -m pytest tests/unit/test_shared.py::test_validar_jwt_extrae_terna
# cliente del gateway: sesión singleton, reintentos/reconexión, pool HTTP [014]
.venv/bin/python -m pytest tests/integration/test_sesion_singleton.py tests/contract/test_cliente_reintentos.py tests/contract/test_cliente_pool_http.py
# [017] identidad: verificación JWT (JWKS/RS256), proveedor de token de servicio, realm y SEC-011
.venv/bin/python -m pytest tests/unit/test_verificacion.py tests/unit/test_cliente_credenciales.py \
  tests/contract/test_verificacion_identidad.py tests/contract/test_keycloak_realm.py \
  tests/integration/test_sec011_identidad_verificada.py
# [018] delegación OBO: verificación resource-server (aud+scope), token-exchange, realm/gateway, SEC-002/005
.venv/bin/python -m pytest tests/unit/test_verificar_scope.py tests/unit/test_token_exchange_cliente.py \
  tests/contract/test_mcp_resource_server.py tests/contract/test_gateway_config_obo.py \
  tests/contract/test_realm_obo.py tests/evals/estructurales/test_obo_rechazos.py \
  tests/integration/test_sec002_datos_en_claro.py tests/integration/test_sec005_scope_vault.py
# [019]/[030] pago/transferencia: núcleo MCP (pollable), tool del agente (enlace fuera del LLM), gate VIII, SEC-004
.venv/bin/python -m pytest tests/unit/test_almacen_intents.py \
  tests/contract/test_mcp_pagos.py tests/contract/test_agent_tool_pagos.py \
  tests/integration/test_sec004_pago_en_claro.py tests/evals/estructurales/test_principio_viii_pago.py
# [020]/[030] reserva/captura en el core (SEC-016) + step-up por enlace del banco (binding/iss/sub/acr/state, SEC-015/019)
.venv/bin/python -m pytest tests/unit/test_core_reservas.py tests/integration/test_sec016_reserva.py \
  tests/unit/test_core_autorizacion.py tests/contract/test_borde_pagos.py
# [021] core de cuentas (microservicio FastAPI + SQLite): lógica de negocio, contrato HTTP,
#       resource-server (Principio X) y drop-in del MCP contra el core real
.venv/bin/python -m pytest tests/unit/test_core_servicio.py tests/contract/test_core_cuentas_api.py \
  tests/contract/test_core_resource_server.py tests/integration/test_core_drop_in.py
```

**[021] Core de Cuentas (microservicio).** El core bancario deja de ser un fake en memoria y pasa a ser
un **microservicio FastAPI + SQLite durable** (`src/core_cuentas/`), dueño de toda la lógica de negocio;
el MCP solo orquesta. Para correrlo en local de forma aislada (BD temporal, modo prueba sin OBO):

```bash
MANUBANK_AUTH_FAKE=true MANUBANK_CORE_DB_PATH=/tmp/core_cuentas.db \
  .venv/bin/python -m src.core_cuentas.server   # escucha en http://localhost:9004
```

En el stack Docker el MCP de cuentas lo consulta por la red privada `manubank-core`
(`MANUBANK_CORE_FAKE=false`); el core no tiene puerto de host ni es target del gateway (Principio X). El
tramo MCP→core corre relajado en el demo (reenvía el JWT de usuario; canje OBO fake → **SEC-017**).

**[018] Delegación OBO / token-exchange (Principio X v2.0.0).** La auth entre componentes usa un
**token de usuario delegado** (OAuth On-Behalf-Of, RFC 8693): el **gateway** canjea el JWT de usuario
por un token **audience-bound** al MCP destino y **downscoped** a la capacidad, con cadena de actor
(`act`); cada MCP y el vault lo **verifican como resource server** (`aud`=sí mismo + scope) antes de
la lógica, fail-closed. Se activa en el stack real seteando `MANUBANK_APP_TOKEN_AUDIENCE` por servicio
(p. ej. `manubank-mcp-cuentas`, `manubank-vault`); **sin esa variable** los MCP/vault corren en modo
prueba sin OBO (la suite offline, con dobles, no requiere Keycloak). Requiere Keycloak **26.8** con
`--features=token-exchange-delegation,parameterized-scopes` (ya en el compose). Cierra **SEC-002** y
**SEC-005**. El transporte del JWT de usuario por cabecera `x-user-authorization` en el **agente**
(US2) queda como seguimiento: choca con la sesión persistente de `[014]` y se valida en el stack vivo.

El cliente del gateway (`GatewayMcpBridge`, `[014]`) mantiene **una** sesión MCP viva por proceso
(singleton), reintenta ante microcortes (`502/503/504`, `ConnectError`/`ReadTimeout`) con reconexión,
y reutiliza un **pool HTTP** de sockets calientes. Variables opcionales (ver `.env.example`):
`MANUBANK_MCP_MAX_REINTENTOS` (3), `MANUBANK_MCP_BACKOFF_BASE_SEG` (0.2),
`MANUBANK_MCP_MAX_CONNECTIONS` (200), `MANUBANK_MCP_MAX_KEEPALIVE` (50). El gateway corre en modo
**stateless** (`statefulMode: stateless`): un reinicio no invalida la sesión del cliente.

Se espera **440 passed, 15 skipped, 2 xfailed** (las pruebas de identidad `[017]` corren **sin**
Keycloak: usan un par RSA de prueba y un JWKS inyectado).

- Los **15 skipped** son las *evals de comportamiento* (`tests/evals/comportamiento/`): ejecutan el
  agente real y se omiten si no hay `ANTHROPIC_API_KEY` (nunca fallan por su ausencia). Incluyen la
  eval `[015]` de **cargos duplicados** (el agente consulta movimientos por producto con su `id_ref`) y
  la `[022]` que verifica que una **transferencia** ya no se rechaza por "fuera de alcance" (sí lo sigue
  un **préstamo**, para el que no hay herramienta).
- Los **2 xfailed** son intencionales: las pruebas objetivo de **SEC-004** (movimientos en claro) y
  **SEC-008** (descripción de reclamo en claro) seguirán fallando hasta tokenizar/sanear esas salidas.
- `[017]` **SEC-011** (identidad de usuario autoafirmada) queda cubierta a nivel de código:
  `tests/integration/test_sec011_identidad_verificada.py` afirma que, con verificación activa, un `sub`
  **forjado** o un JWT **expirado** se rechazan con `no_autenticado` **sin** tocar el core.
- **SEC-001** (cuentas) y **SEC-003** (tarjetas) quedaron **cerradas** por `008`: sus pruebas
  objetivo (`tests/integration/test_sec00{1,3}_datos_en_claro.py`) ahora afirman la **no exposición**
  y pasan.

## Lint / formato

```bash
.venv/bin/ruff check src tests      # --fix para autocorregir
.venv/bin/black src tests
```
