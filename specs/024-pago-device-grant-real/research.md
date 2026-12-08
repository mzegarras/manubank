# Research — 024 Device Grant + RAR reales para el step-up de pago

El cliente (`AutorizacionStepUpHttp`) y el binding (`binding.py`) ya existen y **no se tocan**; las
decisiones son de **qué AS** autoriza y **cómo cablearlo** para que lo existente funcione sin cambios.

---

## D1 — Tecnología del AS de step-up: node-oidc-provider

**Decisión**: implementar el AS de step-up como un miniservicio Node con **node-oidc-provider**, que soporta
**Device Authorization Grant (RFC 8628)** y **Rich Authorization Requests (RFC 9396)** de forma nativa, con
**access token en formato JWT**.

**Rationale**: la feasibility está verificada — **Keycloak no soporta RAR** nativo (ni 26.x; la comunidad lo
emula con protocol mappers custom). `binding.py` **exige** un claim `authorization_details` en el token;
node-oidc-provider lo emite nativamente. Es ligero (un contenedor Node) frente a WSO2 IS/Janssen (Java
pesados) para lo que aquí es solo el step-up.

**Alternativas descartadas**: (a) **AS fake** — no autoriza de verdad (estado actual, no cumple FR-001).
(b) **Plugin/SPI Java en Keycloak** — imagen custom + desarrollo Java no verificable aquí; mayor
mantenimiento. (c) **WSO2 IS / Janssen** — soportan RAR pero son Java pesados; sobredimensionados para el
step-up.

---

## D2 — Topología y redes

**Decisión**: `pago-stepup-as` es un servicio del **borde**: (1) en la red `manubank-interna` para que
**`mcp-cuentas` lo sondee** (el MCP está en `interna`/`vault`/`core`), y (2) con **puerto de host** para que
el **navegador del cliente** abra la URL de verificación. **NO** es target del gateway; el MCP sigue **sin**
puerto de host. Keycloak **no** cambia. `mcp-cuentas` gana `MANUBANK_PAGO_AS_URL` apuntando al AS (eso ya
hace que `server.py` use `AutorizacionStepUpHttp` en vez del fake).

**Rationale**: espejo de la topología de Keycloak (AS de borde expuesto + multi-homed), respetando el
Principio X: el AS no es target del gateway ni enruta al agente hacia servicios internos. El polling es
**saliente** del MCP (sin callback entrante), así que el MCP no abre puerto.

**Alternativas descartadas**: AS solo-interno (el navegador no lo alcanzaría); AS como target del gateway
(violaría Principio X: no es una capacidad del agente).

---

## D3 — Issuer/host dual (navegador vs. polling del MCP) — **riesgo de integración principal**

**Problema**: el navegador abre la **URL de verificación** (debe resolver desde el host) y el MCP **sondea**
el token endpoint (desde dentro de la red). node-oidc-provider deriva la `verification_uri` del **issuer**.
Si el issuer es el host-facing (`https://auth.manubank.test`), el polling del MCP debe llegar al mismo AS.

**Decisión**: fijar el **issuer** a la URL **host-facing** (`https://auth.manubank.test`) y hacer que el
**MCP sondee esa misma base** (`MANUBANK_PAGO_AS_URL=https://auth.manubank.test`), resolviendo
`auth.manubank.test` dentro de la red del MCP al contenedor del AS (alias de red / `extra_hosts`). Así
issuer == base de polling == lo que ve el navegador, y se evita el desajuste de host. node-oidc-provider no
impone same-host estricto en los endpoints, pero mantener una sola URL elimina ambigüedad.

**Rationale**: una **única** URL para navegador y MCP es lo más robusto y es análogo a cómo Keycloak usa
`KC_HOSTNAME` + `KC_HOSTNAME_STRICT=false`. **Riesgo**: requiere que `auth.manubank.test` resuelva tanto en
el **host** (para el navegador: `/etc/hosts` → `127.0.0.1`) como en la **red del MCP** (alias del servicio).
Es el punto más probable de ajuste en la primera corrida.

**Alternativas descartadas**: issuer interno + reescritura de la verification_uri (frágil); dos URLs
distintas (desajuste de host en node-oidc-provider).

---

## D4 — HTTPS + allowlist (el validador del cliente es https-only)

**Decisión**: la URL de verificación es **`https://auth.manubank.test/...`**. El AS sirve **TLS con cert
self-signed** para `manubank.test`; el host resuelve `auth.manubank.test` a `127.0.0.1`. `manubank.test` ya
está en `MANUBANK_PAGO_DOMINIOS_PERMITIDOS` (allowlist del cliente).

**Rationale**: `validar_url_autorizacion` **exige `https` + host en allowlist** (fail-closed, defensa anti
open-redirect de `[019]`). No se relaja: debilitarlo tocaría SEC-004. Por tanto el AS debe hablar HTTPS en un
subdominio de `manubank.test`.

**Gap (SEC-018)**: el cert es **self-signed** y el login/consentimiento del AS es **mínimo**; el navegador
mostrará advertencia de certificado (demo). Clase SEC-006/SEC-012. Aceptado para entorno de prueba.

**Alternativas descartadas**: http/localhost (lo rechaza el validador); relajar el validador a http
(debilita el control, descartado).

---

## D5 — Rutas estilo Keycloak + RAR en JWT ⇒ cero cambios en el cliente/binding

**Decisión**: configurar las **routes** de node-oidc-provider para exponer
`device_authorization = /protocol/openid-connect/auth/device` y `token = /protocol/openid-connect/token`
(las que `AutorizacionStepUpHttp` ya consume), access token en **JWT**, y un tipo RAR **`payment_initiation`**
que el provider **refleje en el token** con los campos que `binding.py` lee: `paymentId`, `instructedAmount`
{amount, currency}, `creditorAccountHash` (y `creditorAccount.masked` para mostrar).

**Rationale**: así `AutorizacionStepUpHttp` (rutas hardcodeadas) y `binding.py` (lee `authorization_details`)
funcionan **sin cambios**. El token no necesita verificación de firma (el binding solo decodifica, `[020]`),
así que no hace falta cablear JWKS para este token.

**Alternativas descartadas**: parametrizar las rutas en el cliente (cambio innecesario si el provider puede
imitar las rutas); verificar la firma del token de step-up (fuera de alcance; el diseño `[020]` ya decidió
"verificación por contenido, no por firma").

---

## D6 — Autenticación y consentimiento del usuario en el AS

**Decisión**: para el demo, el AS tiene un **usuario local mínimo** y una **pantalla de consentimiento** que
muestra el **detalle de la operación** (importe + beneficiario **enmascarado**, tomados del
`authorization_details`) antes de aprobar (FR-003). Aprobar/denegar transiciona el device_code.

**Rationale**: el consentimiento informado es parte del valor (US1/FR-003) y el AS recibe solo hash+masked
(FR-006), nunca el número en claro. Federar el login al proveedor de identidad (SSO con Keycloak) es una
mejora futura: no aporta al núcleo de seguridad del binding y añade complejidad de brokering.

**Alternativas descartadas**: auto-aprobación (viola FR-001); federación a Keycloak ahora (fuera de alcance).

---

## D7 — AS fake para pruebas; alcance de cierre de SEC-013

**Decisión**: `AutorizacionStepUpFake` se conserva como doble para la suite **offline** (sin red). El AS real
es para el sistema en ejecución y la verificación viva (quickstart). **SEC-013** se cierra en su parte
**Device-Grant+RAR**; la parte **OBO-preview** (`[018]`) queda abierta y fuera de alcance.

**Rationale**: preserva la disciplina de pruebas deterministas; acota honestamente qué parte de SEC-013 se
remedia.

---

## Riesgos de integración (no verificables en este entorno)

1. **D3 host dual**: resolver `auth.manubank.test` en host **y** red del MCP; ajuste probable en la 1ª corrida.
2. **TLS self-signed**: el navegador avisa; el polling del MCP (httpx) puede requerir `verify=False` o montar
   el cert — a decidir en implement (el cliente `AutorizacionStepUpHttp` usa httpx; hoy no desactiva verify).
   ⚠️ Posible ajuste menor en el cliente **solo** para TLS self-signed (confiar en el CA del demo), sin tocar
   su lógica.
3. **Formato exacto del `authorization_details` en el JWT** de node-oidc-provider vs. lo que `binding.py`
   espera: validar que los campos salen tal cual (no anidados/renombrados por el provider).
