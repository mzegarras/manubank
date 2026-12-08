# keycloak-rar-extension `[026]`

Extensión Java de Keycloak para llevar **Rich Authorization Requests (RFC 9396)** al **Device Authorization
Grant** del step-up de pago: el token que Keycloak emite incluye el claim `authorization_details`
(`payment_initiation`: paymentId + importe + moneda + hash del beneficiario) que el MCP **reverifica**
(binding, SEC-015/`[020]`). Así Keycloak es el **único** AS del step-up y se retira el AS node.

## ⚠️ Estado: SCAFFOLD NO VALIDADO (riesgo alto)

**Keycloak NO soporta RAR en el device grant de serie** (research R1): el device authorization endpoint
**descarta** `authorization_details`. Esta extensión tiene dos piezas:

1. **`PaymentAuthorizationDetailsMapper`** — protocol mapper que **emite** el claim en el token. Pieza
   relativamente estándar.
2. **`DeviceRarCapture`** — **el problema no resuelto**: capturar el `authorization_details` del device
   request (que Keycloak descarta) y asociarlo al `device_code` para que el mapper lo lea. No hay un punto
   de extensión limpio para el endpoint estándar `/protocol/openid-connect/auth/device`; ver el javadoc de
   la clase para las vías candidatas (y sus límites). **Puede requerir forkear el endpoint de Keycloak.**

No se compila/valida en el entorno del asistente. Build y verificación son **en vivo** (ver
`specs/026-stepup-keycloak-rar/quickstart.md` B.2 — el primer punto de verdad).

## Build

```bash
mvn -q -f keycloak-rar-extension/pom.xml package
# produce target/keycloak-rar-extension-0.1.0.jar → se hornea en keycloak/docker/Dockerfile (kc.sh build)
```
