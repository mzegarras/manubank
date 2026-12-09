# Contrato — Borde de pagos (2 endpoints públicos tras nginx)

El borde es **fino**: no tiene secretos ni hace crypto; **relaya** al core. **nginx** termina TLS
(`pagos.manubank.test`, self-signed demo) y expone **exactamente** estas 2 rutas públicas — ninguna más.

## `GET /pagar/{payment_id}` — inicio de la aprobación

1. El borde llama al core `POST /cuentas/pagos/reservas/{payment_id}/autorizacion` (con su identidad de
   servicio; el core verifica `aud`+scope).
2. El core comprueba que la reserva exista, esté `registrada` y no haya vencido; si no ⇒ el borde muestra un
   mensaje de **"enlace expirado / no válido"** (sin detalles técnicos).
3. El core inicia la autorización (PAR + PKCE + `state`) y responde con: la **URL `/authorize` de Keycloak**
   (con `request_uri`) y el **detalle enmascarado** (importe, moneda, beneficiario enmascarado) del pago.
4. El borde **muestra la página del banco** con importe + beneficiario enmascarado (consentimiento informado,
   FR-005) y, al continuar, **redirige** el navegador a la URL de Keycloak para el login fuerte.

Respuesta: HTML (página del banco) o redirección 302 a Keycloak. **Nunca** el número de origen ni el
beneficiario en claro; **nunca** `state`/`code_verifier`/token.

## `GET /callback?code&state&iss` — vuelta de la aprobación

1. El borde reenvía `code`, `state`, `iss` al core `POST /cuentas/pagos/autorizacion/vuelta`.
2. El core verifica y (si todo coincide) **autoriza + captura** atómico; responde al borde **solo** el
   resultado (aprobado / rechazado / expirado), **sin** folio ni datos del pago.
3. El borde muestra **"Pago aprobado, vuelve a la consola"** o un mensaje de rechazo/expiración genérico.

## Invariantes

- **INV-030-7**: nginx expone **exactamente 2** rutas públicas (`/pagar/{id}`, `/callback`); cualquier otra ⇒
  404/denegada. 0 endpoints públicos adicionales (SC-009).
- **INV-030-8**: el borde **no** almacena secretos, **no** verifica tokens, **no** decide el cobro — solo
  relaya; un borde comprometido no puede capturar por sí mismo (el core verifica todo).
- **INV-030-9**: el borde **no** es target del Gateway de agentes y solo alcanza al core (red privada); el MCP
  sigue sin puerto de host.
