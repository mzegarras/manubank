# Research — Identidades de servicio y de usuario con Keycloak (`017`)

Resuelve las incógnitas técnicas del plan. Formato por decisión: **Decisión / Razón / Alternativas /
Riesgo**. El hilo conductor: introducir un **authorization server** (Keycloak) que firme el **JWT de
usuario** y los **tokens de aplicación** de servicio, y **verificarlos offline** (JWKS) en cada
frontera, **sin** tocar el system prompt (I) ni la forma del resultado (III) y **preservando** la
frontera de confianza (X) y la invisibilidad del JWT ante el modelo (IV).

Clarificaciones de `/speckit-clarify` que fijan el alcance:
- **C1**: el JWT de usuario lo mina un **helper de prueba / borde** vía un cliente **direct-grant** del
  realm; el agente no maneja credenciales ni hay UI de login.
- **C2**: verificación **offline contra JWKS** (claves cacheadas, refresco en rotación), sin llamada por
  petición a Keycloak; aplica a JWT de usuario **y** a tokens de aplicación.
- **C3**: se exige token de aplicación verificado en **los tres tramos** (agente→gateway, gateway→MCP,
  MCP→vault) ⇒ cierre de la parte de authorization-server de SEC-002 y SEC-005.
- **C4**: **fail-closed en arranque** fuera de modo prueba; la ruta sin verificar queda tras un flag de
  prueba explícito.

---

## D1 — Librería de verificación de JWT (JWKS, offline)

**Decisión**: Usar **PyJWT** (ya es dependencia del proyecto, `import jwt`) con **`jwt.PyJWKClient`**
para descubrir y **cachear** las claves públicas del realm (`{issuer}/protocol/openid-connect/certs`),
y `jwt.decode(token, signing_key, algorithms=["RS256"], audience=..., issuer=...,
options={"require": ["exp"]})`. `PyJWKClient` cachea por `kid` y **re-descarga** ante un `kid`
desconocido ⇒ tolera la **rotación de claves** (C2 / FR-012) sin reconfiguración. **Sin dependencias
nuevas.**

**Razón**: Ya se usa PyJWT; `PyJWKClient` es la vía estándar y resuelve cacheo + rotación sin código
propio. `decode` valida firma, `exp`, `nbf`, `iss` y `aud` en un solo paso y permite **fijar el
algoritmo** (`algorithms=["RS256"]`) ⇒ rechaza `alg=none`/confusión (FR-004).

**Alternativas**: `python-jose`/`authlib` (dependencia nueva, sin ventaja aquí); introspección online
(descartada por C2: acopla cada petición a Keycloak y añade round-trip).

**Riesgo**: el primer `decode` tras arranque descarga el JWKS (una vez, cacheado). Si Keycloak está
caído en ese momento y no hay claves cacheadas ⇒ la verificación **falla cerrado** (`no_autenticado`,
FR-011b), que es el comportamiento deseado. Mitigación de latencia: *warm-up* opcional del JWKS al
arrancar.

---

## D2 — Abstracción de verificación inyectable (`VerificadorJwt`) y ruta de prueba

**Decisión**: Introducir `src/shared/seguridad/verificacion.py` con un **Protocolo `VerificadorJwt`**
(`validar(token) -> ContextoDeSeguridad`, lanza `ContextoInvalido`) y dos implementaciones:
- `VerificadorOIDC` (JWKS/RS256, D1) — producción y entorno compuesto con Keycloak.
- `VerificadorSinFirma` (decodifica sin verificar, extrae la terna) — **solo** modo prueba, equivale a
  la rama actual de `validar_jwt` sin secreto.

`validar_jwt` se conserva (HS256/sin-firma) para compatibilidad y para el cálculo **best-effort** del
`conversacionId` de trazas en el agente (no es un control). Los **handlers** pasan de recibir
`jwt_secret`/`jwt_algoritmo` a recibir un **`verificador: VerificadorJwt`** (patrón de inyección ya
usado con `core`/`tokenizador`). Una **fábrica** `verificador_desde_config(config)` elige la
implementación.

**Razón**: Centraliza la política de identidad en un punto testeable e inyectable, coherente con el
estilo del repo (dobles en tests). Mantener `validar_jwt` evita romper el camino de `conversacionId`.

**Alternativas**: parchear `validar_jwt` con más parámetros (crece y mezcla responsabilidades);
dejar la verificación en cada server (duplicación, viola “transversal en shared”).

**Riesgo**: cambio mecánico extenso (todos los handlers + sus llamadas en servers y en `conftest`).
Mitigación: la firma del `@mcp.tool()` **no cambia** (sigue recibiendo `jwt_usuario` como argumento);
solo cambia la dependencia interna que el server inyecta al handler. **El schema que ve el LLM no
cambia** (IV intacto).

---

## D3 — Fail-closed en arranque y flag de prueba (C4 / FR-011a)

**Decisión**: Nuevo flag de config **`MANUBANK_AUTH_FAKE`** (bool, **default `false`** = seguro por
defecto). `verificador_desde_config(config)`:
- si `auth_fake` ⇒ devuelve `VerificadorSinFirma` (ruta de prueba explícita);
- si **no** `auth_fake` y falta `oidc_issuer`/`jwks` ⇒ **lanza `ConfiguracionInsegura`** (no arranca);
- si no `auth_fake` y hay OIDC ⇒ `VerificadorOIDC`.

El guardia de arranque se invoca en el **entrypoint** de cada servicio (bloque `__main__` de los
`server.py` y el `main`/`arrancar` del agente), **no** en la importación del módulo: así importar
`src.mcp_*.server` para introspección de `tools/list` en evals **no** dispara el guardia.

**Razón**: implementa C4 (misconfiguración ruidosa en vez de degradar en silencio) sin romper la
introspección de tools ni los tests unitarios (que inyectan `VerificadorSinFirma` directamente).

**Alternativas**: default `auth_fake=true` (preserva el comportamiento actual pero contradice
fail-closed; rechazada); guardia en `cargar_config()` (rompería imports de evals).

**Riesgo**: olvidar `MANUBANK_AUTH_FAKE=true` en una ejecución local sin Keycloak ⇒ el servicio no
arranca. Es el comportamiento buscado; se documenta en quickstart y `.env.example`.

---

## D4 — Keycloak: despliegue, realm e identidades (clientes)

**Decisión**: Añadir un servicio **`keycloak`** (imagen oficial `quay.io/keycloak/keycloak`, **tag
fijado**, `start-dev --import-realm`) que **importa un realm versionado**
(`keycloak/realms/manubank-realm.json`) montado read-only. Realm `manubank` con:
- **Clientes de servicio** (service accounts, `clientAuthenticatorType=client-secret`,
  `serviceAccountsEnabled=true`, `standardFlowEnabled=false`): `agente-manubank`, `gateway-manubank`,
  `mcp-cuentas`, `mcp-tarjetas`, `mcp-reclamos`. Una identidad por componente (mínimo privilegio, X /
  FR-007).
- **Scopes del vault** asignados como roles/scopes al service account de cada MCP que tokeniza:
  `mcp-cuentas` → `tokens:cuenta:emitir`,`tokens:cuenta:resolver`; `mcp-tarjetas` →
  `tokens:tarjeta:*`. `mcp-reclamos` **no** recibe scopes de vault (no tokeniza). El claim `scope` del
  token refleja estos scopes (FR-009).
- **Cliente de usuario** `app-agente` (direct-grant, `directAccessGrantsEnabled=true`) + un **usuario
  de prueba** (`cli-001`) para el helper (C1).
- **Audiencias**: mappers que fijan `aud` según el consumidor (p. ej. `aud=manubank-mcp` para los
  tokens que verán los MCP vía el gateway; `aud=manubank-vault` para los que verá el vault). Permite a
  cada verificador exigir su audiencia (FR-003/FR-010, anti-confusión).

**Razón**: `--import-realm` hace el realm **reproducible y versionado** (como `agentgateway` fija su
config). Service accounts = client-credentials nativo. `aud` por consumidor materializa la separación
de propósitos entre credenciales (FR-010).

**Alternativas**: provisión manual por la consola (no reproducible); `kcadm` por script (más frágil que
el import). Rechazadas.

**Riesgo**: la consola de admin de Keycloak y las credenciales del realm de prueba quedan **sin
endurecer** en entorno de prueba ⇒ **nueva brecha análoga a SEC-006** (ver D8 / WARNING.MD SEC-012).

---

## D5 — `conversacionId` en el JWT de usuario (claim dinámico por conversación)

**Decisión**: El `conversacionId` es **dinámico por conversación**, no un atributo estático del
usuario. En el **realm de prueba** se resuelve con un **protocol mapper** que proyecta un valor
provisto en la petición de token al claim `conversacionId` (mapper tipo *User Session Note* /
*claim* alimentado por el parámetro de la petición direct-grant). El **helper de usuario** (C1) pide
un token **por conversación** indicando `sub` (usuario), `azp` (= `app-agente`) y el `conversacionId`
deseado; el token resultante lleva la terna **firmada**. Se documenta que en **producción** ese
`conversacionId` lo inyecta el servicio de sesión/login al minar el token (fuera de alcance).

**Razón**: mantiene la **terna firmada** (la partición del vault y la auditoría siguen atadas a un
valor verificado) sin convertir `conversacionId` en algo forjable por el borde. Para el entorno de
prueba basta un mapper + parámetro; es determinista y testeable.

**Alternativas**: (a) Keycloak firma solo `sub`/`azp` y el borde añade `conversacionId` aparte →
rompería “la terna viaja en un token firmado” y reintroduce un valor no verificado en la partición
(rechazada). (b) `conversacionId` como atributo estático del usuario → no modela múltiples
conversaciones (rechazada salvo como *fallback* de prueba si el mapper por-parámetro resulta
inviable en la versión fijada de Keycloak — se valida en el quickstart).

**Riesgo**: la forma exacta del mapper depende de la versión de Keycloak (spike en quickstart, como
hizo `[011]` con agentgateway). *Fallback* documentado: atributo por usuario de prueba.

---

## D6 — Tramo agente→gateway y gateway→MCP en agentgateway (C3)

**Decisión**: En `gateway/agentgateway/config.yaml`:
- **Borde (agente→gateway)**, bloques `mcp` y `llm`: sustituir la política `apiKey` estática por una
  **política JWT** que verifique el token del agente contra el **JWKS del realm** (issuer + jwks_url +
  audiencia esperada). El agente presenta el token client-credentials de `agente-manubank`.
- **Backend (gateway→MCP)**: configurar **auth de backend** en cada `target` para que el gateway
  **presente** a los MCP un token de servicio (client-credentials de `gateway-manubank`, `aud=manubank-mcp`).
  Los MCP verifican ese token (D7).

**Razón**: cumple C3 cerrando la parte de authorization-server de SEC-002 en ambos tramos del gateway.

**Alternativas / Riesgo (SPIKE, como `[011]`)**: La **sintaxis exacta** de (a) la política JWT de borde
y (b) el auth de backend en **agentgateway v1.7.0** es una **incógnita** a validar al levantar el
entorno (quickstart T0). Complicación conocida: el SDK Anthropic (`ChatAnthropic`) controla las
cabeceras de la ruta del modelo (suele enviar `x-api-key`), por lo que presentar un **Bearer JWT** en
la ruta `llm` puede requerir `default_headers={"Authorization": "Bearer <token>"}` y un `api_key`
*dummy*, o que la política del gateway lea el JWT desde `x-api-key`. **Fallbacks** escalonados si la
versión no soporta lo anterior sin fricción:
1. ruta `mcp` con política JWT (prioritaria) + backend auth a MCP;
2. si el backend auth del gateway no permite client-credentials dinámico, usar un **token de servicio
   inyectado por entorno** que el gateway reenvía (el MCP igualmente lo **verifica** contra JWKS);
3. si la política JWT de la ruta `llm` resultara inviable en v1.7.0, **mantener** la `apiKey` de borde
   **solo** en la ruta del modelo y documentarlo como remanente acotado de SEC-002 (la ruta MCP, que
   es la que toca datos, sí queda con JWT). Se registra en WARNING.MD si se usa este fallback.

Se prioriza **no** romper el comportamiento observable (como exige la nota de versión de `[011]`).

---

## D7 — Verificación del token de aplicación entrante en el MCP (gateway→MCP)

**Decisión**: Añadir al servidor MCP (`streamable-http`) un **middleware ASGI** de verificación que
exija `Authorization: Bearer <JWT>` verificable contra el **JWKS del realm** con `aud=manubank-mcp`;
si falta o no verifica ⇒ **401** (rechazo en el borde del MCP, antes del handler). El JWT de **usuario**
sigue llegando como **argumento** `jwt_usuario` del `tools/call` (no en `Authorization`) ⇒ no se
confunden (FR-010). Reutiliza `VerificadorOIDC`/`PyJWKClient` (D1). Bajo `MANUBANK_AUTH_FAKE=true` el
middleware se desactiva (ruta de prueba, C4/D3).

**Razón**: cierra el tramo gateway→MCP de SEC-002 con el mismo verificador transversal; el middleware
es independiente del framework de tools (no toca descripciones ni schema → II/IV intactos).

**Alternativas / Riesgo (SPIKE)**: cómo envolver la app ASGI de `MCPServer` (`mcp` 2.x,
`mcp.server.mcpserver`) con middleware es una **incógnita** (¿expone la app ASGI? ¿hook de
`.run(transport="streamable-http")`?). Spike en quickstart. *Fallback*: si no se puede envolver
limpiamente, verificar la cabecera **dentro** de cada `@mcp.tool()` (helper compartido) como primer
paso — menos elegante pero cumple el control; se preferirá el middleware.

---

## D8 — Adquisición y presentación del token de servicio (agente, MCPs)

**Decisión**: `src/shared/seguridad/cliente_credenciales.py` con
`ProveedorTokenServicio(token_url, client_id, client_secret)`: hace **client-credentials** contra
`{issuer}/protocol/openid-connect/token`, **cachea** el `access_token` hasta poco antes de `exp` y lo
**renueva** (D1-style). Expone `token() -> str` (cacheado). **Fail-closed**: si Keycloak no responde y
no hay token vigente ⇒ lanza `TokenServicioNoDisponible` ⇒ el egress falla seguro (FR-011b), nunca
“sin token”.
- **Agente**: el `GatewayMcpBridge` recibe el **proveedor** (no un string estático) y pide `token()`
  al componer cabeceras (`_cabeceras`), de modo que un token caducado se renueva entre peticiones.
  Reemplaza `gateway_app_token` estático.
- **MCP→vault**: `TokenizacionHttp` recibe el proveedor y pide `token()` por llamada (con scopes del
  MCP). Reemplaza `tokenizacion_app_token` estático.
- **LLM (ChatAnthropic)**: `api_key`/`Authorization` se fija al construir; la renovación en vivo es
  limitada (ver D6). En prueba el token de servicio vive lo suficiente; se documenta como remanente.

**Razón**: implementa FR-006 (client-credentials real) con refresco, manteniendo el Protocolo
`ClienteMcp` y `ClienteTokenizacion` **sync** (el proveedor cachea; `token()` es barato).

**Alternativas**: token estático por entorno (no es “obtenido del authorization server”; solo como
*fallback* D6.2). Rechazada como diseño principal.

**Riesgo**: una llamada extra a Keycloak al renovar (poco frecuente por el cacheo). Idempotencia de
escritura de reclamos (`013`, token→folio) **no se ve afectada** por un reintento con token renovado.

---

## D9 — Topología de red (preservar Principio X)

**Decisión**: Keycloak se **multi-homea** en las redes **existentes** `manubank-borde`,
`manubank-interna` y `manubank-vault` (NO se crea una red compartida por todos). Así cada componente
alcanza Keycloak desde su red, pero **ningún** par agente↔MCP queda co-locado: el agente sigue solo en
`borde` (alcanza gateway + Keycloak) y **no** en `interna`/`vault` ⇒ **no** puede alcanzar los MCP ni
el vault. Keycloak **no** está en `observabilidad` y **no** es `target` del gateway (X / FR-016).

**Razón**: multi-homear un contenedor no enruta tráfico entre sus redes (Docker no hace forwarding
entre bridges por el solo hecho de compartir un contenedor), así que la exposición de Keycloak no
abre rutas laterales. Reusar redes existentes evita co-locar agente y MCP (lo que sí pasaría con una
red `identidad` común).

**Alternativas**: red `manubank-identidad` única para todos (co-locaría agente+MCP → rompe
aislamiento; rechazada).

**Riesgo**: Keycloak alcanzable desde el borde ⇒ su **consola de admin** queda expuesta en prueba
(SEC-012, análoga a SEC-006). Mitigación: no publicar el puerto admin al host salvo para inspección;
documentar.

---

## D10 — Gestión de brechas (WARNING.MD)

**Decisión**:
- **SEC-011** → **CERRADA** por `017` en el entorno compuesto: el JWT de usuario se verifica (firma,
  `exp`/`nbf`, `iss`, `aud`) vía JWKS; fail-closed de arranque fuera de prueba. El test objetivo pasa a
  afirmar el rechazo de `sub` forjado y JWT expirado con verificación activa.
- **SEC-002** → **cierre parcial**: cerrada la parte de “no hay authorization server” en los tramos
  agente→gateway y gateway→MCP (token JWT verificado). **Remanente**: mTLS entre servicios (no
  incluido) ⇒ la ficha baja de alcance pero **sigue abierta** por mTLS. Si se aplica el *fallback*
  D6.3 (ruta `llm` con apiKey), se anota explícitamente.
- **SEC-005** → **cierre parcial**: el vault **verifica** el token de aplicación (JWKS) y **exige
  scope** (fin del modo relajado); **remanente**: mTLS. Sigue abierta por mTLS.
- **SEC-012 (NUEVA, Media, Aceptada-temporal)**: consola de admin de Keycloak y credenciales del realm
  de prueba sin endurecer (solo entorno de prueba). Clase SEC-006.

**Razón**: cumple el sistema de registro del proyecto (WARNING.MD por ID) y refleja C3/C4 con
honestidad sobre lo que queda (mTLS, consola).

**Riesgo**: ninguno nuevo de diseño; es trazabilidad de seguridad.
