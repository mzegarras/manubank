# Research — 026 Step-up con RAR nativo en Keycloak

> **Conclusión principal (leer primero):** la investigación muestra que **Keycloak NO soporta RAR en el
> Device Authorization Grant** —ni siquiera en 26.8— y que lograrlo requiere **Java custom no trivial y no
> probado para device flow**. Esto cambia la viabilidad de la feature tal como se especificó y exige una
> decisión antes de invertir en el diseño detallado. Ver **R1** y la sección **Decisión pendiente**.

---

## R1 — Feasibility: ¿Keycloak lleva `authorization_details` (RAR) en el device grant? (incógnita central)

**Hallazgo**: **No, de serie.**
- Keycloak **no tiene RAR completo** nativo (issues/discussions abiertos: #29340, #32488).
- El **device authorization endpoint descarta** `authorization_details` y el **token endpoint del device
  code lo rechazaba** → un device grant **no puede portar** authorization_details sin intervención.
- El **`AuthorizationDetailsProcessorSpi`** existe en 26.x pero es un punto de extensión que hay que
  **implementar en Java**; **no** trae implementación por defecto y **no** resuelve el caso device-grant.
- El **workaround conocido** (mapper custom + **PAR**) funciona porque PAR guarda params como *client
  session notes* legibles por un mapper — pero **PAR es del authorization-code flow, no del device flow**.
  El soporte RAR que sí aterrizó (26.1.0, PR #34142) fue para **client-credentials**, no device.

**Implicación**: es **el mismo muro** que con node-oidc-provider (el param reservado se descarta en el
device endpoint), ahora en Keycloak. La "solución nativa limpia" que buscábamos **no existe** en Keycloak
26.8 para device grant. Lograrla exige **Java custom** que (a) capture el `authorization_details` en la
petición device (que Keycloak descarta) y (b) lo emita como claim del token — un trabajo **sustancial,
poco trillado y no validable** en este entorno (igual riesgo que el scaffold Node, en Java).

**Fuentes**: Keycloak discussion #29340, issue #32488 (cerrado por #34142 = RAR solo para
client-credentials, 26.1.0); javadoc `AuthorizationDetailsProcessorSpi` (26.8.2). RFC 9396 §3 (device auth
request es un lugar válido para authorization_details, pero Keycloak no lo implementa en ese flujo).

---

## R2 — ¿Por qué no cambiar a authorization-code + PAR (donde RAR sí tiene workaround)?

**Descartado por arquitectura.** El workaround RAR de Keycloak (mapper + PAR) vive en el **authorization
code flow**, que requiere un **redirect_uri / callback entrante** al que vuelve el navegador. El MCP eligió
**device grant** precisamente para **no** exponer puerto de host (Principio X: el MCP sondea de salida, sin
callback). Cambiar a auth-code reabriría esa exposición y rompería `AutorizacionStepUpHttp`. No es viable
sin violar el diseño.

---

## R3 — Carrier alternativo del binding (si se acepta algo menos que RAR puro)

Si el objetivo es "que el banco verifique el binding" sin RAR nativo en device grant, hay un punto medio:
el MCP envía el **detalle del pago** en un **param/scope custom** que Keycloak **sí** preserva y un
**protocol mapper** (Java simple) lo emite como claim. Riesgos:
- Un **scope estático** no puede llevar importe/hash dinámicos por pago; haría falta **parameterized-scopes**
  (**preview**, reabre SEC-013 — justo lo que FR-007 quería evitar), o
- un **param custom** que el device endpoint de Keycloak **preserve** hasta el token (no garantizado; es la
  misma duda del descarte).

Es decir, incluso el punto medio depende de un comportamiento de Keycloak **no garantizado** o de **preview**.

---

## R4 — Decisión ya fijada (Clarifications): TLS/allowlist

La URL del device de Keycloak irá por **HTTPS en `*.manubank.test`** (TLS self-signed demo), allowlist
**estricta**, `iss` interno `keycloak:8080` intacto (split front/backchannel). Esto **no** cambia con R1;
es ortogonal.

---

## Decisión pendiente (bloquea el diseño detallado)

La feature, **tal como se especificó** ("RAR nativo en Keycloak, sin preview, device grant, sin relajar
SEC-015"), **no es alcanzable con Keycloak 26.8 de forma limpia**. Las rutas reales son:

| Ruta | Qué implica | Riesgo / coste |
|---|---|---|
| **Y — Extensión Java device-grant RAR** | Implementar en Java la captura del `authorization_details` en el device endpoint + su emisión en el token (fork/SPI profundo), imagen custom de Keycloak | **Muy alto**; poco trillado; **no validable aquí**; podría no ser factible sin forkear Keycloak |
| **X — Binding parcial por mapper** | El token lleva solo el `paymentId` (no importe/hash) vía param/scope + mapper Java simple | Medio; **binding parcial** (liga a la instancia, no a importe/beneficiario) → **relaja SEC-015 en parte**; puede requerir preview (reabre SEC-013) |
| **Z — Volver a Opción 1** | Keycloak device grant **sin** RAR; binding importe/beneficiario **no** verificado en el token; se conserva identidad (`sub`) + uso único | Bajo; **funciona ya**; **relaja SEC-015** (brecha aceptada documentada) |

**Recomendación honesta**: la meta "RAR nativo real en Keycloak para device grant" (ruta Y) tiene el mismo
perfil de "código que no puedo validar" que el scaffold Node —pero peor, porque device+RAR en Keycloak es
terreno no soportado—. Si el objetivo es **tener el demo funcionando con Keycloak**, **Z** es lo pragmático
(con la brecha SEC-015 documentada, coherente con el objetivo del proyecto de *registrar* brechas). Si el
objetivo es **no relajar SEC-015 cueste lo que cueste**, hay que asumir **Y** como trabajo de desarrollo
Java real fuera de este entorno.
