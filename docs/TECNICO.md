# ManuBank — Documentación técnica

> Esta es la parte técnica del repo. La presentación corta está en el [README](../README.md).

**Un agente conversacional bancario (LangChain + Claude + MCP) construido para responder una
pregunta: ¿cómo dejas que un LLM consulte cuentas y mueva dinero sin confiar en el LLM?**

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![OWASP](https://img.shields.io/badge/OWASP-LLM%20Top%2010%202025-orange)
![OAuth](https://img.shields.io/badge/OAuth-RFC%208693%20token%20exchange-green)
![Entorno](https://img.shields.io/badge/entorno-solo%20demo-red)

![Transferencia con autorización fuerte: el agente prepara el pago con datos enmascarados, el enlace llega al WhatsApp del cliente, que aprueba en el banco desde su celular con contraseña y reconocimiento facial, y el banco captura](../assets/manubank-transferencia.gif)

*Recreación del flujo de [pago por enlace](#pago--transferencia), con datos ficticios. El envío del enlace por WhatsApp y el reconocimiento facial son el diseño propuesto: hoy la demo imprime el enlace en la consola y autentica solo con usuario y contraseña (ver SEC-021).*

Cada capacidad es una tool del agente que viaja por un único camino:
**Agente → Gateway (agentgateway) → MCP → Core bancario**. El repo documenta cada control de
seguridad, y también cada brecha que sigue abierta.

> 📝 **Nota.** Los patrones, mitigaciones y soluciones propuestas en este repositorio son
> **recomendaciones**, no una guía normativa ni una garantía de seguridad. Antes de adoptarlos,
> **debes evaluar el riesgo con tu equipo** según tu contexto, tu modelo de amenazas y tu regulación.

> ⚠️ **Usar solo con datos y entorno de prueba.** Ver [Demo vs. producción](#6-demo-vs-producción).

## Contenido

1. [Por qué mirar este repo](#1-por-qué-mirar-este-repo)
2. [Arquitectura](#2-arquitectura)
3. [Quickstart](#3-quickstart)
4. [Capacidades y patrones de defensa](#4-capacidades-y-patrones-de-defensa)
5. [Brechas vigentes](#5-brechas-vigentes)
6. [Demo vs. producción](#6-demo-vs-producción)
7. [Guía de operación](#7-guía-de-operación)
8. [Estructura del proyecto y pruebas](#8-estructura-del-proyecto-y-pruebas)
9. [Solución de problemas](#9-solución-de-problemas)
10. [Contribuir](#10-contribuir)
11. [Trazabilidad a specs](#11-trazabilidad-a-specs)

---

## 1. Por qué mirar este repo

| Problema real | Cómo lo resuelve ManuBank | Dónde verlo |
|---------------|---------------------------|-------------|
| El LLM recibe números de cuenta o de tarjeta en claro. | El MCP **tokeniza** antes de responder: el modelo solo ve `id_ref` + `masked`. | [Consulta de cuentas](#consulta-de-cuentas) |
| El agente llama a los servicios con una credencial propia y todopoderosa. | **Delegación OBO**: un token por salto, atado a un destino y a un permiso mínimo. | [Flujo de identidad](#vista-2--identidad-y-tokens) |
| Un prompt injection guardado en un movimiento da órdenes al agente. | El texto del origen se **sanea en el MCP** y se trata siempre como dato. | [Consulta de movimientos](#consulta-de-movimientos) |
| El agente ejecuta una operación que el usuario no pidió. | **Dos pasos** con un token de confirmación que se verifica en código. | [Gestión de reclamos](#gestión-de-reclamos) |
| Un prompt injection vacía una cuenta. | **Autorización fuerte fuera de banda**: el usuario aprueba en el banco y el enlace nunca llega al LLM. | [Pago / transferencia](#pago--transferencia) |

### Reglas de oro

Todo el diseño sale de estas seis reglas:

1. **El LLM es superficie no confiable.** Nunca ve PII en claro (número de cuenta, PAN),
   credenciales (JWT) ni URLs de autorización.
2. **El gateway es la única salida.** El agente alcanza el modelo y los MCP solo a través del
   gateway. El vault, el core y Keycloak nunca son destino del gateway.
3. **Toda operación con efecto pasa por un gate verificable en código.** No basta con que el
   modelo "pida confirmación"; mover dinero exige además autorización fuerte fuera de banda.
4. **La identidad viene del token, nunca del mensaje.** La pertenencia se resuelve por el `sub`
   del JWT y cada salto verifica `aud` + scope. Si algo falta, se rechaza (fail-closed).
5. **El texto del origen es dato, nunca instrucción.** Aplica a glosas de movimientos y
   descripciones de reclamos.
6. **Las brechas se documentan.** Lo que no está cerrado aparece en la tabla de
   [brechas vigentes](#5-brechas-vigentes).

> En [`CLAUDE.md`](../CLAUDE.md) y en los specs estas reglas aparecen como *Principios*: el IV cubre
> las reglas 1 y 2, el VIII la regla 3 y el X las reglas 2 y 4.

### Antes vs. después

Lo que recibe un agente ingenuo:

```json
{"cuenta": "191-12345678-0-99", "saldo": 1530.75}
```

Lo que recibe el agente de ManuBank (valores ilustrativos):

```json
{"id_ref": "tok_9f8a", "masked": "*** 1234", "saldo": 1530.75}
```

El `id_ref` es una referencia opaca que vive 15 minutos y que solo el MCP puede resolver contra
el vault. Si el contexto del modelo se filtra, no se filtra ningún número real.

### ¿Qué patrón necesito?

| Si tu agente… | Necesitas como mínimo | Ejemplo en este repo |
|---------------|-----------------------|----------------------|
| Solo lee datos del cliente | Tokenización de PII + OBO + pertenencia por `sub` | Cuentas, tarjetas |
| Lee texto libre de terceros | Lo anterior + saneo determinista antes del LLM | Movimientos |
| Escribe (operación con efecto) | Lo anterior + dos pasos con token de un solo uso e idempotencia | Reclamos |
| Mueve dinero | Lo anterior + reserva en el core + autorización fuerte fuera de banda | Pago / transferencia |

---

## 2. Arquitectura

### Componentes

| Componente | Rol | Código |
|------------|-----|--------|
| **Agente** | LangChain + Claude. Sus tools envuelven a los MCP; el wrapper inyecta el JWT, que nunca aparece en el schema que ve el LLM. | `src/agent/` |
| **Gateway** (agentgateway) | Frontera de confianza. Exige credencial de aplicación, valida el JWT de usuario, canjea el token delegado por destino, custodia la `ANTHROPIC_API_KEY` y emite trazas. | configuración del compose |
| **MCP de Cuentas / Tarjetas / Reclamos** | Publican la descripción y el schema de cada tool (`tools/list`, fuente única), verifican el token delegado, tokenizan y sanean. Sin puerto de host. | `src/mcp_cuentas/`, `src/mcp_tarjetas/`, `src/mcp_reclamos/` |
| **Core de cuentas** | Dueño de la lógica de negocio y de la pertenencia de cuentas y pagos; es el cliente OAuth del pago. FastAPI + SQLite durable. | `src/core_cuentas/` |
| **Core de tarjetas** | Lo mismo para tarjetas, solo lectura. FastAPI + SQLite durable. | `src/core_tarjetas/` |
| **Core de reclamos** | En la demo corre en memoria dentro del MCP de Reclamos; no es un servicio aparte. | `src/mcp_reclamos/` |
| **Vault de PII** | Tokenización `id_ref ↔ valor` sobre Redis, vigencia 15 min. Solo lo alcanzan los MCP. En la demo la tokenización corre en memoria dentro de cada MCP. | `src/tokenizacion/` |
| **Keycloak** | Authorization server: firma el JWT de usuario, hace el token-exchange y el login fuerte del pago. | `keycloak/realms/` |
| **Borde de pagos** | nginx + app fino con TLS. Dos rutas (`/pagar`, `/callback`) que relayan al core. Sin secretos ni criptografía. | `src/pagos_borde/` |
| **Jaeger** | Trazas con solo metadatos (modelo, tokens, herramienta, duración, estado), correlacionadas por `conversacionId`. | — |

### Vista 1 — Topología de red

Qué red habla con cuál. Las flechas marcadas «diseño» no se usan en la demo: ahí la tokenización
corre en memoria dentro de cada MCP.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagramas/topologia-oscuro.svg">
  <img alt="Topología de red de ManuBank: el agente solo alcanza el gateway; el gateway alcanza Anthropic, Jaeger y los tres MCP; los MCP de cuentas y tarjetas alcanzan su core y el vault; el navegador del cliente entra por el borde de pagos hacia el core de cuentas." src="../assets/diagramas/topologia-claro.svg">
</picture>

**Quién verifica identidad contra Keycloak.** El diagrama no dibuja estas líneas para que se lea;
todas existen:

| Componente | Qué hace con Keycloak |
|------------|-----------------------|
| Gateway | Valida el JWT de usuario (JWKS, `iss`, `aud`) y pide el token delegado de cada MCP (token-exchange, RFC 8693). |
| MCP de Cuentas, Tarjetas y Reclamos | Verifican el token delegado que reciben (`aud` + scope) como resource server (RFC 9068). Cuentas y Tarjetas piden además el token delegado para su core. |
| Core de cuentas y core de tarjetas | Verifican el token delegado del MCP (`aud` + scope). El core de cuentas es además el cliente OAuth del pago. |
| Vault de PII | Verifica el token delegado del MCP (`aud=manubank-vault` + scope por tipo). En la demo no se usa: la tokenización corre en memoria dentro de cada MCP. |
| Navegador del cliente | Inicia sesión en Keycloak para aprobar un pago. |

Fuente del diagrama: [`assets/diagramas/topologia.mmd`](../assets/diagramas/topologia.mmd).

Tres propiedades a retener:

- El agente no tiene ruta a los cores, al vault ni a Jaeger. Agregar trazas no le abre camino a nada.
- Cada capacidad nueva se publica como un destino más del mismo gateway; el agente no conoce
  direcciones internas.
- El navegador del cliente entra por el borde de pagos, un camino separado del agente.

### Vista 2 — Identidad y tokens

Cómo cambia el token en cada salto de una consulta.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagramas/identidad-oscuro.svg">
  <img alt="Cómo cambia el token en cada salto: el usuario obtiene un JWT en Keycloak, el agente lo presenta al gateway, el gateway lo canjea por un token para el MCP, y el MCP lo canjea por otro para el core." src="../assets/diagramas/identidad-claro.svg">
</picture>

| Paso | Tramo | Detalle |
|------|-------|---------|
| 1–2 | Usuario ↔ Keycloak | Login fuera de banda. Keycloak firma el JWT de usuario (RS256, vigencia de 15 min). |
| — | Agente | El LLM nunca ve el JWT: lo inyecta el wrapper de la tool y está excluido del schema que ve el modelo. |
| 3 | Agente → Gateway | App-token en `Authorization` y JWT de usuario en la cabecera `x-user-authorization`. |
| 4–5 | Gateway ↔ Keycloak | El gateway valida el JWT (JWKS, `iss`, `aud`) y pide un token-exchange (RFC 8693). Recibe un token delegado con `aud` = ese MCP y el scope mínimo de la capacidad. |
| 6 | Gateway → MCP | El MCP recibe solo el token delegado y verifica `aud` + scope como resource server (RFC 9068) antes de ejecutar nada. |
| 7–8 | MCP ↔ Keycloak | Segundo canje (RFC 8693): el MCP cambia el token que recibió por uno con `aud` = ese core y el scope mínimo. |
| 9 | MCP → Core | Consulta filtrada por el `sub` del token. El core verifica `aud` + scope antes de responder. |
| 10 | MCP → Vault | Tokeniza la salida o resuelve un `id_ref`. En la demo esto corre en memoria dentro del MCP. |
| 11 | MCP → Agente | Devuelve `id_ref` + `masked`, nunca el número real. |

Fuente del diagrama: [`assets/diagramas/identidad.mmd`](../assets/diagramas/identidad.mmd).

El segundo canje (MCP → core) está activo y verificado en vivo para cuentas y tarjetas (SEC-017 y
SEC-022, cerradas). Reclamos no lo hace: su core corre en memoria en la demo. La cadena de actor
(`act`) está diseñada, pero hoy no aparece en el token: depende de una función preliminar de
Keycloak (SEC-013).

### Controles por riesgo OWASP

| Riesgo | Control | Estado |
|--------|---------|--------|
| **LLM01:2025** Prompt Injection | Saneo determinista de la glosa en el MCP; texto del origen tratado como dato; enlace de pago fuera del LLM. | Parcial (SEC-004, SEC-008) |
| **LLM02:2025** Sensitive Information Disclosure | Tokenización `id_ref` + `masked` de cuentas y tarjetas. | Cerrado en cuentas y tarjetas |
| **LLM06:2025** Excessive Agency | Dos pasos con gate verificable; autorización fuerte fuera de banda en pagos. | Cubierto (residual SEC-009) |
| **A01:2021 / API1:2023** BOLA | Pertenencia por `sub`; producto ajeno o inexistente devuelve un `no_pertenece` indistinguible. | Cubierto (residual SEC-010) |
| **A07:2021 / API2:2023** Broken Authentication | JWT firmado por Keycloak + token delegado OBO con `aud` y scope por salto. | Cerrado |
| **A04:2021** Insecure Design | Reserva del pago en el core antes de ejecutar; captura idempotente. | Cerrado (residuales SEC-009, SEC-021) |

Estándares usados: **RFC 8693** (token exchange), **RFC 8707** (resource indicators), **RFC 9068**
(JWT access tokens), **RFC 6749** (Authorization Code), **RFC 9126** (PAR), **RFC 7636** (PKCE),
**RFC 7523** (`private_key_jwt`), **RFC 9207** (`iss` en la respuesta).

---

## 3. Quickstart

**Requisitos:** Python 3.11+, Docker + Docker Compose y una `ANTHROPIC_API_KEY`
(<https://console.anthropic.com>). La key no hace falta para correr las pruebas.

```bash
# 1. Instala y configura
python3 -m venv .venv && .venv/bin/python -m pip install -e ".[dev]"
cp .env.example .env        # edita .env y pon ANTHROPIC_API_KEY=sk-ant-...

# 2. Levanta el stack
./src/pagos_borde/nginx/tls/gen-cert.sh
docker compose up -d --build keycloak core-cuentas core-tarjetas mcp-cuentas mcp-tarjetas mcp-reclamos \
  tokenizacion redis agentgateway jaeger pagos-borde-app pagos-borde

# 3. Obtén el JWT del usuario de prueba (dura 15 min)
export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"

# 4. Primera consulta
docker compose run --rm --build -e MANUBANK_DEMO_JWT agent "¿me muestras mis cuentas?"
```

Si algo falla, casi siempre es una de estas dos cosas:

- **El gateway salió con error al arrancar.** Lee el JWKS de Keycloak al iniciar; si Keycloak aún
  no estaba listo, relánzalo: `docker compose up -d agentgateway`.
- **El agente responde `no_autenticado`.** El JWT expiró. Repite el paso 3.

Más consultas para probar:

```bash
docker compose run --rm -e MANUBANK_DEMO_JWT agent "¿qué tarjetas tengo y puedo comprar por internet?"
docker compose run --rm -e MANUBANK_DEMO_JWT agent "¿qué movimientos tuve este mes en mi cuenta de ahorros?"
docker compose run --rm -it -e MANUBANK_DEMO_JWT agent -i     # chat interactivo; 'salir' para terminar
```

Para parar y limpiar: `docker compose down -v`.

Datos de prueba: `cli-001` tiene cuentas y tarjetas; `cli-002` no tiene ninguna. Los flujos de
reclamos y pagos están en la [Guía de operación](#7-guía-de-operación).

---

## 4. Capacidades y patrones de defensa

Cada capacidad sigue el mismo formato: qué hace, un ejemplo, el diagrama del flujo con sus pasos
numerados, una tabla con el detalle de cada paso (tokens, scopes y RFC), las consideraciones de
seguridad y lo pendiente.

Los diagramas son imágenes generadas desde las fuentes Mermaid de `assets/diagramas/`. Para
cambiarlos, edita el `.mmd` y corre `./scripts/generar_diagramas.sh`.

### Consulta de cuentas

**Qué hace.** Lista las cuentas del usuario con tipo, moneda, saldo y estado
(`consultar_cuentas` → MCP de Cuentas). El agente nunca ve el número real: recibe una referencia
opaca (`id_ref`) y el número enmascarado (`masked`, p. ej. `*** 1234`).

**Ejemplo.**
> **Usuario:** lista mis cuentas con saldo
>
> **Agente:** Tienes dos cuentas:
> - Ahorros `*** 1234` (PEN) — saldo **S/ 1,530.75** — activa
> - Corriente `*** 9876` (USD) — saldo **$ 240.00** — activa

**Flujo.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagramas/consulta-cuentas-oscuro.svg">
  <img alt="Consulta de cuentas: el agente llama al gateway, el gateway canjea el token, el MCP de Cuentas consulta el core, tokeniza los números y responde con las cuentas enmascaradas." src="../assets/diagramas/consulta-cuentas-claro.svg">
</picture>

Ejemplo: «lista mis cuentas con saldo».

| Paso | Tramo | Detalle |
|------|-------|---------|
| 1 | Agente → Gateway | Tool `consultar_cuentas`. App-token en `Authorization` y JWT de usuario en `x-user-authorization`. |
| 2 | Gateway → Keycloak | Valida el JWT de usuario (JWKS, RS256, `iss`, `aud`) y hace el canje OBO (RFC 8693, audiencia por RFC 8707). |
| 3 | Gateway → MCP | Token delegado con `aud=manubank-mcp-cuentas` y scope `cuentas:leer`. El MCP lo verifica como resource server (`aud` + scope, RFC 9068). |
| 4 | MCP → Keycloak | Segundo canje: token con `aud=manubank-core` y scope `core:cuentas:leer`. |
| 5 | MCP → Core de cuentas | El core filtra por `sub` (pertenencia) y devuelve las cuentas con su número real. |
| 6 | MCP → Vault | Tokeniza cada número de cuenta: `id_ref` + `masked`. En la demo corre en memoria dentro del MCP. |
| 7 | MCP → Agente | Responde, por ejemplo: `*** 1234` S/ 1,530.75 y `*** 9876` $ 240.00. El agente solo ve `id_ref` + `masked`. |

Fuente del diagrama: [`assets/diagramas/consulta-cuentas.mmd`](../assets/diagramas/consulta-cuentas.mmd).

**Seguridad.**

- **SEC-001** (Alta, cerrada) · LLM02:2025 — el número de cuenta en claro hacia el LLM. El MCP
  tokeniza antes de responder.
- **SEC-002** (cerrada) · A07:2021 / API2:2023 — el tramo gateway → MCP va autenticado con token
  delegado OBO (RFC 8693, atado a la audiencia por RFC 8707) que el MCP verifica como resource
  server (RFC 9068).
- **Pertenencia** · A01:2021 / API1:2023 (BOLA) — la resuelve el core por el `sub` del JWT, nunca
  por un identificador del mensaje.

**Pendientes.**

| Problema | Solución propuesta |
|----------|--------------------|
| **SEC-010**: el vault no liga el `type` al resolver, así que «otro tipo ⇒ `no_pertenece`» depende solo de un control aguas abajo. | Ligar el `type` en la resolución del vault: rechazar si no coincide con el del `id_ref`. |

### Consulta de tarjetas

**Qué hace.** Lista las tarjetas con tipo, marca, moneda, estado y si las compras por internet y
en el extranjero están habilitadas. Los flags son tri-estado (`bool|None`): `None` significa «no
disponible» y nunca se asume un valor por defecto. El PAN sale tokenizado igual que las cuentas.

**Ejemplo.**
> **Usuario:** ¿mis tarjetas tienen activadas las compras por internet?
>
> **Agente:** Tienes dos tarjetas:
> - Visa crédito `**** ***** ***** 4321` (PEN): compras por internet **habilitadas**, en el
>   extranjero deshabilitadas.
> - Mastercard débito `**** ***** ***** 6789` (USD): compras por internet **deshabilitadas**; el
>   estado de las compras en el extranjero **no está disponible**.

**Flujo.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagramas/consulta-tarjetas-oscuro.svg">
  <img alt="Consulta de tarjetas: el agente llama al gateway, el gateway canjea el token, el MCP de Tarjetas consulta el core de tarjetas, tokeniza los PAN y responde con las tarjetas enmascaradas y sus flags." src="../assets/diagramas/consulta-tarjetas-claro.svg">
</picture>

Ejemplo: «¿mis tarjetas tienen compras por internet?».

| Paso | Tramo | Detalle |
|------|-------|---------|
| 1 | Agente → Gateway | Tool `consultar_tarjetas`. App-token y JWT de usuario, igual que en cuentas. |
| 2 | Gateway → Keycloak | Valida el JWT (JWKS) y hace el canje OBO (RFC 8693, RFC 8707). |
| 3 | Gateway → MCP | Token delegado con `aud=manubank-mcp-tarjetas` y scope `tarjetas:leer`. El MCP lo verifica (RFC 9068). |
| 4 | MCP → Keycloak | Segundo canje: token con `aud=manubank-core-tarjetas` y scope `core:tarjetas:leer`. |
| 5 | MCP → Core de tarjetas | El core filtra por `sub` (pertenencia) y devuelve las tarjetas con su PAN y sus flags de uso. |
| 6 | MCP → Vault | Tokeniza cada PAN: `id_ref` + `masked`. En la demo corre en memoria dentro del MCP. |
| 7 | MCP → Agente | Responde, por ejemplo: Visa `***4321` internet habilitada y Mastercard `***6789` deshabilitada. El agente ve `id_ref` + `masked` + flags. |

Fuente del diagrama: [`assets/diagramas/consulta-tarjetas.mmd`](../assets/diagramas/consulta-tarjetas.mmd).

**Seguridad.**

- **SEC-003** (Alta, cerrada) · LLM02:2025 — el PAN en claro hacia el LLM; cerrada por la
  tokenización.
- Los flags de uso no son PII y viajan tal cual.
- Autenticación y pertenencia funcionan igual que en cuentas.

**Pendientes.**

| Problema | Solución propuesta |
|----------|--------------------|
| **SEC-010**: el vault no liga el `type` al resolver el `id_ref` del PAN. | Ligar el `type` en la resolución del vault (rechazar si no coincide). |

### Consulta de movimientos

**Qué hace.** Devuelve los movimientos de **un** producto (`consultar_movimientos_cuenta` /
`consultar_movimientos_tarjeta`) con fecha, hora, glosa, moneda, importe con signo y saldo
resultante.

- La unidad es el **mes calendario**: por defecto el actual, con opción a meses previos. Si falta
  el mes, el agente confirma el periodo asumido.
- El producto se indica con un selector **obligatorio**: el `id_ref` opaco de una consulta previa.
- No hay consulta agregada: las preguntas transversales (p. ej. cargos duplicados) se resuelven
  producto a producto.
- Se devuelven los **10 más recientes** por página, con continuación por `desde`.

**Ejemplo.**
> **Usuario:** muéstrame los movimientos de mi cuenta de ahorros de noviembre
>
> **Agente:** Movimientos de la cuenta `*** 1234` en **noviembre de 2026** (los 10 más recientes):
> - 26 nov · Supermercado Wong · **−S/ 210.40** · saldo S/ 2,374.35
> - 23 nov · Grifo Primax · **−S/ 150.00** · saldo S/ 2,584.75
> - 20 nov · Cine y comida · **−S/ 75.50** · saldo S/ 2,734.75
> - … *(hay más; ¿te muestro el resto?)*

**Flujo.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagramas/consulta-movimientos-oscuro.svg">
  <img alt="Consulta de movimientos: el agente envía un id_ref y un periodo; el MCP resuelve el id_ref en el vault, valida la pertenencia y consulta el core, sanea la glosa, pagina y responde." src="../assets/diagramas/consulta-movimientos-claro.svg">
</picture>

Ejemplo: «movimientos de mi cuenta de ahorros de noviembre».

| Paso | Tramo | Detalle |
|------|-------|---------|
| 1 | Agente → Gateway | Tool `consultar_movimientos_cuenta` o `consultar_movimientos_tarjeta`. Envía el `id_ref` (opaco) y el periodo, con app-token y JWT de usuario. |
| 2 | Gateway → Keycloak | Valida el JWT (JWKS) y hace el canje OBO (RFC 8693, RFC 8707). |
| 3 | Gateway → MCP | Token delegado con scope `cuentas:movimientos:leer` o `tarjetas:movimientos:leer`. El MCP lo verifica (RFC 9068). |
| 4 | MCP → Vault | Resuelve el `id_ref` al número real, solo para uso interno. En la demo corre en memoria dentro del MCP. |
| 5 | MCP → Keycloak | Segundo canje: token para el core de cuentas o de tarjetas, con scope de movimientos. |
| 6 | MCP → Core | Valida la pertenencia aguas arriba y consulta los movimientos del periodo. |
| 7 | MCP | Sanea la glosa de forma determinista y recorta a los 10 más recientes. |
| 8 | MCP → Agente | Responde la página, con `total`, `hay_mas` y la marca de periodo asumido si no se indicó el mes. |

Fuente del diagrama: [`assets/diagramas/consulta-movimientos.mmd`](../assets/diagramas/consulta-movimientos.mmd).

**Seguridad.** **SEC-004** (Alta, aceptada, mitigada parcialmente) · LLM01:2025 + LLM02:2025. La
glosa es texto no confiable del origen: puede traer PII embebida y es un vector de inyección
almacenado. Mitigaciones aplicadas:

- El selector es un `id_ref` opaco, no el número en claro. Un producto ajeno, inexistente o sin
  selector devuelve un `no_pertenece` indistinguible (anti-enumeración, BOLA).
- El número de producto se eliminó del detalle: una consulta es un producto, ya dado por el
  `id_ref`.
- La glosa se sanea de forma determinista en el MCP antes del LLM: colapso de espacios →
  allowlist → redacción de identificadores embebidos (`***` + últimos 4) → recorte.

**Pendientes.**

| Problema | Solución propuesta |
|----------|--------------------|
| **SEC-004**: el nombre de comercio de la glosa sigue en claro (residuo inherente). | Decidir entre tokenizar, minimizar o aceptar formalmente el riesgo residual. |

### Gestión de reclamos

**Qué hace.** Primera operación con efecto, en dos pasos (regla 3):

1. `preparar_reclamo` valida la pertenencia del movimiento (por `id_movimiento`, no PII) y emite
   un **token de confirmación de un solo uso**.
2. `presentar_reclamo` crea el reclamo **solo** con un token válido.

`consultar_reclamos` lee. El token es a la vez el gate verificable en código y la clave de
idempotencia (token → folio: un reintento devuelve el mismo folio, no duplica). El MCP de Reclamos
no usa el vault.

**Ejemplo.**
> **Usuario:** quiero reclamar ese cargo de «Compra Falabella» por S/ 320.00, no lo reconozco
>
> **Agente:** Voy a preparar un reclamo por el cargo de **S/ 320.00** en «Compra Falabella»
> (13 nov). **¿Confirmas que lo presento?**
>
> **Usuario:** sí, confírmalo
>
> **Agente:** Listo, presenté tu reclamo. Folio **REC-7F3A2C**; recibirás respuesta en los próximos
> días hábiles.

**Flujo.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagramas/reclamos-oscuro.svg">
  <img alt="Reclamo en dos pasos: preparar_reclamo valida la pertenencia y emite un token de confirmación; tras la confirmación del usuario, presentar_reclamo comprueba el token de un solo uso, crea el reclamo y devuelve el folio." src="../assets/diagramas/reclamos-claro.svg">
</picture>

Ejemplo: «quiero reclamar ese cargo» (dos pasos).

| Paso | Tramo | Detalle |
|------|-------|---------|
| 1 | Agente → Gateway | Tool `preparar_reclamo` con el `id_movimiento` (no es PII). |
| 2 | Gateway → Keycloak | Valida el JWT (JWKS) y hace el canje OBO (RFC 8693, RFC 8707). |
| 3 | Gateway → MCP | Token delegado con scope `reclamos:preparar`. El MCP lo verifica (RFC 9068). |
| 4 | MCP → Core de reclamos | Valida la pertenencia del movimiento por `sub`. En la demo este core corre en memoria dentro del MCP. |
| 5 | MCP → Agente | Emite el token de confirmación de un solo uso y el detalle a confirmar. |
| — | Usuario | Confirma en la conversación. |
| 6 | Agente → Gateway | Tool `presentar_reclamo` con el token de confirmación. |
| 7 | Gateway → Keycloak | Valida el JWT y hace el canje OBO. |
| 8 | Gateway → MCP | Token delegado con scope `reclamos:presentar`. |
| 9 | MCP | Comprueba el token de confirmación: es el gate verificable en código y la clave de idempotencia. |
| 10 | MCP → Core de reclamos | Crea el reclamo (token → folio: un reintento devuelve el mismo folio). |
| 11 | MCP → Agente | Responde el folio, por ejemplo `REC-7F3A2C`. |

Fuente del diagrama: [`assets/diagramas/reclamos.mmd`](../assets/diagramas/reclamos.mmd).

**Seguridad.** Como operación con efecto cae en **LLM06:2025 (Excessive Agency)**, acotada por el
gate de confirmación.

- **SEC-009** (Alta, abierta) · A04:2021 — condición de carrera **TOCTOU** en
  `presentar_reclamo`: el token de un solo uso podría consumirse dos veces y duplicar la escritura.
- **SEC-008** (Media, aceptada) · LLM01:2025 + LLM02:2025 — la descripción libre del reclamo es
  PII potencial y vector de inyección almacenado. Se trata como dato (nunca se ejecuta y la
  auditoría no la registra); falta sanearla.
- El número de producto nunca aparece en la salida.

**Pendientes.**

| Problema | Solución propuesta |
|----------|--------------------|
| **SEC-009**: el token de un solo uso puede consumirse dos veces. | Consumo atómico del token (*check-and-set*, transacción o lock) al validarlo en `presentar_reclamo`. |
| **SEC-008**: la descripción libre viaja en claro al LLM. | Saneo y minimización en el borde del MCP, igual que la glosa de movimientos. |

### Pago / transferencia

**Qué hace.** Segunda operación con efecto: dos pasos más **autorización fuerte fuera de banda**.

1. `preparar_pago` valida el origen por `id_ref`, enmascara origen y beneficiario, sanea el
   concepto y **registra la reserva** en el core (valida fondos, sin retener). Devuelve un
   `payment_id`, que es el gate y la clave de idempotencia (`payment_id` → folio).
2. `confirmar_pago` emite un **enlace** al banco. El cliente lo abre y se autentica con factor
   fuerte.
3. A la vuelta, el banco (como cliente OAuth) verifica —offline y fail-closed— el **binding**
   (`state` ↔ reserva), la **identidad** (`sub` == dueño), el **`acr`** y el **`iss`**, y solo
   entonces autoriza y captura de forma atómica.

El wrapper de `confirmar_pago` hace el polling del estado de la reserva. **El enlace nunca llega
al LLM.**

**Ejemplo.**
> **Usuario:** transfiere 50 soles de mi cuenta de ahorros a la cuenta 000-111 de Ana
>
> **Agente:** Preparé el pago: **S/ 50.00** desde tu cuenta `*** 1234` a la cuenta `*** 0111`
> (Ana). **¿Confirmas?**
>
> **Usuario:** sí
>
> *(El cliente, no el modelo, muestra el enlace `https://pagos.manubank.test:9007/pagar/pay_9c2f…`;
> el usuario lo abre, se autentica con su factor fuerte y aprueba.)*
>
> **Agente:** ✅ Pago realizado. Transferí **S/ 50.00** a la cuenta de Ana. Folio **PAG-4B81D9**.

**Flujo.**

**Parte 1: preparar el pago.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagramas/pago-preparar-oscuro.svg">
  <img alt="Preparar el pago: el MCP de Cuentas resuelve la cuenta origen, registra la reserva en el core y devuelve al agente el detalle enmascarado y el payment_id." src="../assets/diagramas/pago-preparar-claro.svg">
</picture>

Ejemplo: «transfiere 50 soles de ahorros a la cuenta de Ana».

| Paso | Tramo | Detalle |
|------|-------|---------|
| 1 | Agente → Gateway | Tool `preparar_pago` con el `id_ref` de la cuenta origen. |
| 2 | Gateway → Keycloak | Valida el JWT (JWKS) y hace el canje OBO (RFC 8693, RFC 8707). |
| 3 | Gateway → MCP | Token delegado con scope `cuentas:pagos:preparar`. El MCP de Cuentas no publica puerto. |
| 4 | MCP → Vault | Resuelve el `id_ref` de la cuenta origen. En la demo corre en memoria dentro del MCP. |
| 5 | MCP → Keycloak | Segundo canje: token con `aud=manubank-core` y scope `core:pagos:registrar`. |
| 6 | MCP → Core de cuentas | Registra la reserva: valida pertenencia y fondos, sin retener saldo. |
| 7 | Core → MCP | Devuelve el `payment_id`, que es el gate y la clave de idempotencia. |
| 8 | MCP → Agente | Detalle enmascarado (origen y beneficiario) + `payment_id`. El agente pide confirmación al usuario. |

**Parte 2: aprobar y capturar.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/diagramas/pago-aprobar-oscuro.svg">
  <img alt="Aprobar el pago: confirmar_pago emite un enlace que intercepta el código del agente; el cliente lo abre en su navegador, inicia sesión en Keycloak y aprueba; el core verifica la vuelta y captura; el agente recibe el folio." src="../assets/diagramas/pago-aprobar-claro.svg">
</picture>

| Paso | Tramo | Detalle |
|------|-------|---------|
| 9 | Agente → MCP | Tool `confirmar_pago`, por el gateway y con canje OBO a scope `cuentas:pagos:confirmar` (el diagrama omite el gateway para que se lea). |
| 10 | MCP → código del agente | Emite el enlace `/pagar/{payment_id}` del borde de pagos. El wrapper lo intercepta (HTTPS + allowlist) y nunca lo pasa al LLM. |
| 11 | Código del agente → cliente | Entrega el enlace. En la demo lo imprime en la consola. |
| 12 | Navegador → Borde de pagos | Abre `/pagar/{payment_id}`. El borde es nginx + una app fina con TLS y solo dos rutas. |
| 13 | Borde → Core de cuentas | Pide iniciar la autorización. El core genera `state` y `code_verifier`. |
| 14 | Core → Keycloak | Registra la solicitud por PAR (RFC 9126) con PKCE (RFC 7636). En la demo el core se autentica con client-secret; `private_key_jwt` (RFC 7523) queda para producción. |
| 15 | Borde → Navegador | Redirige al login de Keycloak (Authorization Code, RFC 6749). |
| 16 | Navegador → Keycloak | El cliente inicia sesión con factor fuerte y aprueba. |
| 17 | Navegador → Borde | Vuelve a `/callback` con `code`, `state` e `iss`. |
| 18 | Borde → Core | Reenvía la vuelta tal cual. El borde no guarda secretos ni decide nada. |
| 19 | Core → Keycloak | Canjea el código por el token (PKCE). |
| 20 | Core | Verifica, offline y fail-closed: `state` de un solo uso ↔ reserva (binding), `iss` (RFC 9207), firma del token (JWKS), `sub` == dueño y `acr` (en la demo el `acr` exigido está vacío, SEC-021). Solo entonces autoriza y captura de forma atómica. |
| 21 | MCP → Core | El wrapper de `confirmar_pago` sondea el estado de la reserva. |
| 22 | MCP → Agente | Pago realizado, con folio (por ejemplo `PAG-4B81D9`). |

Fuentes de los diagramas: [`pago-preparar.mmd`](../assets/diagramas/pago-preparar.mmd) y
[`pago-aprobar.mmd`](../assets/diagramas/pago-aprobar.mmd).

**Seguridad.** Como acción con efecto cae en **LLM06:2025 (Excessive Agency)**, acotada por el gate
de confirmación más la autorización fuerte.

- **SEC-016** (Media, cerrada) · A04:2021 — la instrucción de pago se registra como reserva en el
  core antes de ejecutar: el banco es la única fuente de verdad. `confirmar_pago` captura por
  `payment_id` con la instrucción guardada.
- **SEC-019** (Alta, cerrada) · A07:2021 / API2:2023 — la autorización fuerte por enlace
  (RFC 6749 + 9126 + 7636 + 7523 + 9207 + 9068) reemplaza a un step-up frágil basado en Device
  Grant (RFC 8628).
- **SEC-015** (Alta, cerrada) — el binding se verifica a la vuelta, del lado del banco.
- **SEC-020** (aceptada, demo) · A02:2021 + A05:2021 / API8:2023 — superficie del borde, TLS
  self-signed y secreto del cliente del core.
- **SEC-021** (aceptada, demo) · A04:2021 — el IdP del demo da un solo nivel de `acr`, y Keycloak
  no soporta RAR (RFC 9396), así que el authorization server no atestigua importe ni beneficiario:
  el binding lo sostiene el banco por el mapa `state` ↔ reserva.

**Pendientes.**

| Problema | Solución propuesta |
|----------|--------------------|
| **SEC-020**: borde de pagos + TLS self-signed + secreto del cliente del core. | TLS con CA real, secreto en un gestor de secretos (o `private_key_jwt` con clave rotada) y endurecer nginx. |
| **SEC-021**: un solo nivel de `acr` y sin RAR. | MFA real + RAR (RFC 9396) cuando el IdP lo soporte. |
| La cabecera `x-user-authorization` es estática (un usuario por proceso). | Cabecera por petición para un servidor multiusuario; choca con la sesión persistente del cliente del gateway. |

---

## 5. Brechas vigentes

Solo las que permanecen, abiertas o aceptadas temporalmente. La ficha completa de cada una, con una
explicación en lenguaje simple, está en
[`WARNING.MD`](WARNING.MD).

| ID | Sev. | Estado | Brecha | OWASP | Alcance |
|----|------|--------|--------|-------|---------|
| **SEC-004** | Alta | Aceptada (mitigada en parte) | Glosa de movimientos hacia el LLM: nombre de comercio en claro y vector de inyección almacenado | LLM01:2025 · LLM02:2025 | Movimientos |
| **SEC-009** | Alta | Abierta | TOCTOU en `presentar_reclamo`: el token de un solo uso podría consumirse dos veces | A04:2021 | Reclamos |
| **SEC-010** | Media | Abierta | El vault no liga el `type` al resolver: la autorización por tipo depende de un control aguas abajo | A01:2021 · API1:2023 | Tokenización |
| **SEC-008** | Media | Aceptada | Descripción libre del reclamo en claro hacia el LLM | LLM01:2025 · LLM02:2025 | Reclamos |
| **SEC-006** | Media | Aceptada | UI de Jaeger expuesta al host sin autenticación | A05:2021 · API8:2023 | Trazabilidad |
| **SEC-012** | Media | Aceptada | Consola de admin de Keycloak y secretos del realm de prueba sin endurecer | A05:2021 | Identidad |
| **SEC-013** | Media | Aceptada | OBO apoyado en *features preview* de Keycloak (`token-exchange-delegation`, `parameterized-scopes`) | A06:2021 | OBO |
| **SEC-020** | Media | Aceptada | Borde de pagos + TLS self-signed + secreto del cliente del core | A02:2021 · A05:2021 | Pago |
| **SEC-021** | Media | Aceptada | `acr`/MFA residual + el AS no atestigua el detalle del pago (Keycloak sin RAR) | A04:2021 | Pago |
| SEC-GATE-001 | Info | Aceptada | *Constitution gate* no limpio en `001-consulta-cuentas` (gobierno, no seguridad) | — | Gobierno |

**Condicional — SEC-007:** falta verificar en runtime que la versión fijada del gateway no capture
el contenido de los mensajes en las trazas.

**Cerradas:** SEC-001 y SEC-003 (tokenización), SEC-002 y SEC-005 (OBO), SEC-011 (JWT emitido y
verificado contra Keycloak), SEC-016 (reserva en el core), SEC-015 y SEC-019 (autorización fuerte
por enlace), SEC-017 y SEC-022 (OBO MCP → core, verificado en vivo) y SEC-018. Detalle en [`WARNING.MD`](WARNING.MD).

> Catálogos: **LLM** = [OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/) ·
> **API** = [OWASP API Security Top 10 2023](https://owasp.org/API-Security/) ·
> **A0x** = [OWASP Top 10 2021](https://owasp.org/Top10/).

---

## 6. Demo vs. producción

Único lugar donde se listan los atajos del demo. **No copies estas configuraciones tal cual.**

| Aspecto | En el demo | En producción |
|---------|-----------|---------------|
| Core de cuentas | Core real (FastAPI + SQLite), sin datos fake: si no responde, devuelve `error_origen`. | Igual, con base de datos gestionada. |
| Core de tarjetas | Core real (FastAPI + SQLite, solo lectura; `[031]`), sin datos fake. | Igual, con base de datos gestionada. |
| Core de reclamos | En memoria (`MANUBANK_CORE_FAKE=true` en el compose). | Core real. |
| Vault de PII | En memoria dentro de los MCP (`MANUBANK_TOKENIZACION_FAKE=true`); el canje MCP → vault en vivo está pendiente. | Servicio de tokenización con token delegado (`aud=manubank-vault` + scope por tipo). |
| Tramo MCP → core (cuentas) | **OBO activo y verificado en vivo** (`MANUBANK_CORE_OBO=true`): el core exige `aud=manubank-core` + scope por capacidad (SEC-017 cerrada). | Igual, con Client Policies anti-escalada de scope + `act` GA. |
| Tramo MCP → core (tarjetas) | **OBO activo y verificado en vivo** (`MANUBANK_CORE_OBO=true`): el core exige `aud=manubank-core-tarjetas` + scope (SEC-022 cerrada). | Igual, con Client Policies anti-escalada de scope + `act` GA. |
| Cliente OAuth del pago | `client-secret`. | `private_key_jwt` (RFC 7523) con clave rotada. |
| TLS del borde | Certificado self-signed (SEC-020). | CA real. |
| Factor fuerte | Un solo nivel de `acr` (SEC-021). | MFA real + RAR. |
| Keycloak | `start-dev` con BD en memoria, consola de admin sin endurecer y features preview (SEC-012, SEC-013). | Despliegue endurecido y persistente. |
| Consolas | Jaeger (`:16686`) y admin de agentgateway (`:15000/ui`) sin autenticación (SEC-006). | Sin exponer, o detrás de autenticación. |
| Usuario por proceso | La cabecera `x-user-authorization` es estática. | Cabecera por petición. |
| Verificación de identidad | `MANUBANK_AUTH_FAKE=true` solo en pruebas unitarias offline. Sin `MANUBANK_OIDC_ISSUER` los servicios no arrancan. | Siempre verificada. |

---

## 7. Guía de operación

Todos los flujos asumen el stack levantado y `MANUBANK_DEMO_JWT` exportado
([Quickstart](#3-quickstart)). `--build` solo hace falta tras cambiar el código del agente. Para
otro cliente, cambia `--sub` y `--conv` en `scripts/token_usuario.py`.

### Credenciales

- **JWT de usuario.** Lo emite y firma Keycloak; el agente no autofirma tokens. Sin
  `MANUBANK_DEMO_JWT`, el agente aborta con un mensaje claro.
- **Credencial de aplicación.** `MANUBANK_GATEWAY_APP_TOKEN` (la que envía el agente) debe
  coincidir con `MANUBANK_GATEWAY_API_KEY` (la que exige el gateway). `.env.example` trae un valor
  de prueba ya coincidente.
- **`ANTHROPIC_API_KEY`.** La consume el gateway, no el agente.

### Reclamos (dos pasos)

Requiere una terminal real (TTY):

```bash
docker compose run --rm --build -it -e MANUBANK_DEMO_JWT agent -i
```

```text
tú> quiero reclamar un cargo que no reconozco en mi cuenta de ahorros de este mes
tú> sí, confírmalo
tú> ¿qué reclamos tengo?
```

### Pago por enlace

Una sola vez, para que el navegador resuelva el borde y Keycloak:

```bash
echo "127.0.0.1  pagos.manubank.test" | sudo tee -a /etc/hosts
echo "127.0.0.1  keycloak"            | sudo tee -a /etc/hosts
```

Luego:

```bash
docker compose run --rm --build -it -e MANUBANK_DEMO_JWT agent -i
```

```text
tú> transfiere 50 soles de mi cuenta de ahorros a la cuenta 0099-8877-6655-4321, concepto pago almuerzo
```

1. El agente prepara el pago, muestra importe y beneficiario enmascarado, y pide confirmar.
2. Al confirmar, el **cliente** imprime el enlace
   `https://pagos.manubank.test:9007/pagar/<payment_id>`.
3. Ábrelo, inicia sesión en Keycloak **como `cli-001`** (el `sub` debe ser el dueño) y aprueba.
4. El banco verifica y captura; el agente informa el folio.

Si dejas vacía la credencial del cliente `core-pago-cliente`, el core cae a un authorization
server fake y el login real no completa. Más detalle en
[`specs/030-pago-stepup-authcode-par/quickstart.md`](../specs/030-pago-stepup-authcode-par/quickstart.md).

**Probar el borde aislado** (sin agente):

```bash
docker compose up -d --build core-cuentas keycloak pagos-borde-app pagos-borde
curl -k https://localhost:9007/pagar/pay_demo                               # 200 si hay reserva; 404/410 si no
curl -k -o /dev/null -w "%{http_code}\n" https://localhost:9007/otra-ruta   # 404: solo existen 2 rutas
```

### Validar la frontera sin gastar API de Claude

Usa el cliente real del agente contra el gateway ya levantado:

```bash
set -a; source .env; set +a
export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
.venv/bin/python - <<'PY'
import os, warnings; warnings.filterwarnings("ignore")
from src.agent.clients.gateway_bridge import GatewayMcpBridge
j = os.environ["MANUBANK_DEMO_JWT"]
url, tok = "http://localhost:3000/mcp", "token-de-prueba-agente"
c1 = GatewayMcpBridge(url, app_token=tok)
print("E1 con credencial :", c1.invocar("consultar_cuentas_tool", {"jwt_usuario": j})["resultado"]); c1.cerrar()   # ok
c3 = GatewayMcpBridge(url, app_token=None)
print("E3 sin credencial :", c3.invocar("consultar_cuentas_tool", {"jwt_usuario": j})["resultado"]); c3.cerrar()  # error_origen
PY
```

Con el gateway detenido (`docker compose stop agentgateway`) no hay ruta directa al MCP: el mismo
bloque devuelve `error_origen` también en E1. Para tarjetas, invoca `consultar_tarjetas_tool`
sobre el mismo cliente.

### Modo local sin gateway

> ⚠️ Este modo **omite la frontera**: el agente habla directo con el MCP y el JWT no se verifica.
> Sirve solo para depurar un MCP aislado.

```bash
# Terminal 1 — un MCP por HTTP en :8000/mcp
MANUBANK_AUTH_FAKE=true MANUBANK_CORE_FAKE=true MANUBANK_MCP_TRANSPORT=streamable-http \
  .venv/bin/python -m src.mcp_cuentas.server
# también: src.mcp_tarjetas.server | src.mcp_reclamos.server

# Terminal 2 — agente apuntando directo al MCP
set -a; source .env; set +a
MANUBANK_AUTH_FAKE=true \
MANUBANK_DEMO_JWT="$(.venv/bin/python -c 'import jwt;print(jwt.encode({"sub":"cli-001","azp":"app","conversacionId":"c1"},"clave-de-prueba",algorithm="HS256"))')" \
MANUBANK_MCP_GATEWAY_URL=http://localhost:8000 \
  .venv/bin/python -m src.agent.main "¿me muestras mis cuentas?"
```

Core de cuentas aislado, con BD temporal:

```bash
MANUBANK_AUTH_FAKE=true MANUBANK_CORE_DB_PATH=/tmp/core_cuentas.db \
  .venv/bin/python -m src.core_cuentas.server   # http://localhost:9004
```

Core de tarjetas aislado (solo lectura, `[031]`), con BD temporal:

```bash
MANUBANK_AUTH_FAKE=true MANUBANK_CORE_DB_PATH=/tmp/core_tarjetas.db \
  .venv/bin/python -m src.core_tarjetas.server   # http://localhost:9001
```

Shell dentro del contenedor del agente:

```bash
docker compose run --build -it --entrypoint sh agent
# dentro: python -m src.agent.main "mensaje"  |  python -m src.agent.main -i
```

### Activar OBO en un stack propio

- Define `MANUBANK_APP_TOKEN_AUDIENCE` por servicio (p. ej. `manubank-mcp-cuentas`,
  `manubank-vault`). Sin esa variable, los MCP y el vault corren en modo prueba sin OBO.
- Keycloak 26.8 con `--features=token-exchange-delegation,parameterized-scopes` (ya en el compose).

### Cliente del gateway

`GatewayMcpBridge` mantiene una sesión MCP viva por proceso, reintenta con reconexión ante
microcortes (`502/503/504`, `ConnectError`, `ReadTimeout`) y reutiliza un pool HTTP. El gateway
corre en modo stateless, así que un reinicio no invalida la sesión del cliente.

| Variable | Default |
|----------|---------|
| `MANUBANK_MCP_MAX_REINTENTOS` | 3 |
| `MANUBANK_MCP_BACKOFF_BASE_SEG` | 0.2 |
| `MANUBANK_MCP_MAX_CONNECTIONS` | 200 |
| `MANUBANK_MCP_MAX_KEEPALIVE` | 50 |

### Consolas locales

| Consola | URL |
|---------|-----|
| Jaeger (trazas) | <http://localhost:16686> |
| Admin de agentgateway | <http://localhost:15000/ui> |
| Admin de Keycloak | <http://localhost:8081> (puerto configurable con `KC_HOST_PORT`) |
| Readiness del gateway | `curl -sf http://localhost:15021/healthz/ready` |

---

## 8. Estructura del proyecto y pruebas

### Dónde está cada patrón

```text
src/
├── agent/                  Agente LangChain; wrappers de tools (inyectan el JWT, hacen el polling del pago)
│   └── clients/gateway_bridge.py   Cliente único del gateway (sesión, reintentos, pool)
├── mcp_cuentas/            MCP de cuentas, movimientos y pagos: tokeniza y sanea la glosa
├── mcp_tarjetas/           MCP de tarjetas
├── mcp_reclamos/           MCP de reclamos: dos pasos con token de un solo uso
├── core_cuentas/           Core bancario (FastAPI + SQLite): pertenencia, reservas, captura, cliente OAuth
├── tokenizacion/           Vault de PII: id_ref ↔ valor
└── pagos_borde/            Borde de pagos: nginx (TLS) + app fino, 2 rutas
keycloak/realms/            Realm de prueba versionado
scripts/token_usuario.py    Obtiene el JWT de usuario desde Keycloak
specs/                      Un spec por capacidad o mecanismo
tests/
├── unit/                   Lógica aislada (vault, verificación JWT, reservas, autorización)
├── contract/               Contratos de MCP, gateway, realm y borde
├── integration/            Una prueba objetivo por brecha (test_sec0XX_*.py)
└── evals/
    ├── estructurales/      Reglas de diseño (gate de confirmación, rechazos OBO)
    └── comportamiento/     Agente real; requieren ANTHROPIC_API_KEY
WARNING.MD                  Ficha completa de cada brecha
CLAUDE.md                   Arquitectura, convenciones y disciplina de versiones
```

### Correr las pruebas

No requieren Claude, red, Redis ni Keycloak: usan dobles en memoria, un par RSA de prueba y un
JWKS inyectado.

```bash
.venv/bin/python -m pytest -q
```

Resultado esperado: **440 passed, 15 skipped, 2 xfailed**.

- **15 skipped:** las evals de comportamiento ejecutan el agente real y se omiten sin
  `ANTHROPIC_API_KEY`. Incluyen la de cargos duplicados (movimientos producto a producto) y la que
  verifica que una transferencia no se rechaza por «fuera de alcance» y un préstamo sí.
- **2 xfailed:** son intencionales. Las pruebas objetivo de SEC-004 y SEC-008 seguirán fallando
  hasta que esas salidas se tokenicen o saneen.

### Pruebas por tema

| Tema | Archivos |
|------|----------|
| Tokenización (vault) | `tests/unit/test_tokenizacion_vault.py` |
| No exposición de PII | `tests/integration/test_sec001_datos_en_claro.py`, `test_sec003_datos_en_claro.py` |
| Identidad (JWT, JWKS, realm) | `tests/unit/test_verificacion.py`, `tests/unit/test_cliente_credenciales.py`, `tests/contract/test_verificacion_identidad.py`, `tests/contract/test_keycloak_realm.py`, `tests/integration/test_sec011_identidad_verificada.py` |
| Delegación OBO | `tests/unit/test_verificar_scope.py`, `tests/unit/test_token_exchange_cliente.py`, `tests/contract/test_mcp_resource_server.py`, `tests/contract/test_gateway_config_obo.py`, `tests/contract/test_realm_obo.py`, `tests/evals/estructurales/test_obo_rechazos.py`, `tests/integration/test_sec002_datos_en_claro.py`, `tests/integration/test_sec005_scope_vault.py` |
| Pago: MCP y tool del agente | `tests/unit/test_almacen_intents.py`, `tests/contract/test_mcp_pagos.py`, `tests/contract/test_agent_tool_pagos.py`, `tests/integration/test_sec004_pago_en_claro.py`, `tests/evals/estructurales/test_principio_viii_pago.py` |
| Pago: reserva, captura y step-up | `tests/unit/test_core_reservas.py`, `tests/integration/test_sec016_reserva.py`, `tests/unit/test_core_autorizacion.py`, `tests/contract/test_borde_pagos.py` |
| Core de cuentas | `tests/unit/test_core_servicio.py`, `tests/contract/test_core_cuentas_api.py`, `tests/contract/test_core_resource_server.py`, `tests/integration/test_core_drop_in.py` |
| Cliente del gateway | `tests/integration/test_sesion_singleton.py`, `tests/contract/test_cliente_reintentos.py`, `tests/contract/test_cliente_pool_http.py` |

Un archivo o un caso:

```bash
.venv/bin/python -m pytest tests/integration/test_consulta_tarjetas.py
.venv/bin/python -m pytest tests/unit/test_shared.py::test_validar_jwt_extrae_terna
```

El step-up del pago se prueba offline con un authorization server fake (`ClienteOIDCFake`): camino
feliz y negativas de `iss`, `sub`, `acr`, token y `state` reusado. No hay MFA real en el Keycloak
del demo (SEC-021).

### Lint y formato

```bash
.venv/bin/ruff check src tests      # --fix para autocorregir
.venv/bin/black src tests
```

---

## 9. Solución de problemas

**El agente responde «inicia sesión» o `no_autenticado`.** Casi siempre es el JWT caducado: dura
15 minutos. Vuelve a obtenerlo:

```bash
export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
```

Para ver cuántos segundos le quedan (negativo = expiró):

```bash
.venv/bin/python -c "import jwt,os,time;c=jwt.decode(os.environ['MANUBANK_DEMO_JWT'],options={'verify_signature':False});print('segs_para_exp', c['exp']-int(time.time()))"
```

**El gateway no arranca.** Lee el JWKS de Keycloak al iniciar. Si Keycloak no estaba listo:
`docker compose up -d agentgateway`.

**El contenedor `pagos-borde` no arranca.** Falta el certificado. Corre
`./src/pagos_borde/nginx/tls/gen-cert.sh` (es idempotente).

**El REPL (`-i`) sale solo o da `the input device is not a TTY`.** Necesita una terminal real: usa
`-it` en una terminal nativa, no en un panel del IDE ni por una tubería.

**Keycloak dice «Client not found».** El realm se importa solo en el primer arranque. Si cambiaste
`keycloak/realms/manubank-realm.json`, recréalo:

```bash
docker compose up -d --force-recreate keycloak
```

Al recrear rotan las claves de firma: vuelve a obtener el JWT y reinicia el gateway y los MCP.

**El navegador da `DNS_PROBE_FINISHED_NXDOMAIN` en `http://keycloak:8080/...`.** Falta la entrada
`127.0.0.1  keycloak` en `/etc/hosts`. Verifica con:

```bash
curl -s -o /dev/null -w "%{http_code}\n" http://keycloak:8080/realms/manubank/.well-known/openid-configuration   # 200
```

**El pago no completa.** Revisa que el enlace use el puerto `:9007`, que hayas iniciado sesión como
`cli-001` y que la credencial del cliente `core-pago-cliente` no esté vacía.

**El token delegado no trae `sub`.** El realm necesita el mapper de `sub` en el cliente
`core-pago-cliente`: Keycloak 26 no lo incluye si el realm no crea el scope `basic`.

---

## 10. Contribuir

Las brechas abiertas son buenos puntos de entrada, cada una con una solución propuesta y una prueba
objetivo:

| Brecha | Qué hay que hacer | Dificultad |
|--------|-------------------|------------|
| **SEC-009** | Consumo atómico del token de confirmación en `presentar_reclamo`. | Baja |
| **SEC-010** | Ligar el `type` al resolver un `id_ref` en el vault. | Baja |
| **SEC-008** | Sanear la descripción libre del reclamo en el MCP (ya existe una prueba `xfail`). | Media |
| **SEC-004** | Decidir y aplicar el tratamiento del nombre de comercio en la glosa (ya existe una prueba `xfail`). | Media |

Antes de abrir un cambio, lee [`CLAUDE.md`](../CLAUDE.md) y corre `pytest`, `ruff` y `black`.

---

## 11. Trazabilidad a specs

Cada mecanismo tiene un spec numerado en `specs/`. Esta tabla reemplaza las etiquetas que antes
aparecían dentro del texto.

| Spec | Tema |
|------|------|
| `001` | Consulta de cuentas |
| [`002`](../specs/002-gateway-agentgateway/spec.md) | Gateway como frontera de confianza |
| [`008`](../specs/008-tokenizacion-pii/spec.md) | Tokenización de PII (cierra SEC-001 y SEC-003) |
| `009` | Selector `id_ref` en movimientos |
| [`011`](../specs/011-trazabilidad-llm-gateway/spec.md) | LLM Gateway y trazabilidad |
| [`012`](../specs/012-descripciones-tools-mcp/spec.md) | Descripción y schema de tools publicados por el MCP |
| `013` | Gestión de reclamos |
| `014` | Sesión persistente del cliente del gateway |
| `015` | Movimientos por producto con selector obligatorio |
| `016` | Saneo de la glosa |
| [`017`](../specs/017-keycloak-identidades/spec.md) | Identidades con Keycloak (cierra SEC-011) |
| [`018`](../specs/018-app-token-gateway-mcp/spec.md) | Delegación OBO / token-exchange (cierra SEC-002 y SEC-005) |
| `019` | Pago / transferencia |
| `020` | Reserva y captura en el core (cierra SEC-016) |
| `021` | Core de cuentas como microservicio |
| `022` | `no_autenticado` como resultado de herramienta |
| `023` | Core real por defecto |
| [`030`](../specs/030-pago-stepup-authcode-par/quickstart.md) | Autorización fuerte por enlace (cierra SEC-015 y SEC-019) |