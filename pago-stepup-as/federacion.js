// [025] Cliente OIDC (RP) del AS de step-up hacia Keycloak: federa la autenticación del usuario (SSO).
// El AS deja de tener usuario local; la identidad del autorizador la emite Keycloak y viaja como `sub`.
//
// ⚠️ NO VALIDADO en vivo. Riesgo principal (research D3): el NAVEGADOR debe alcanzar el authorization
//    endpoint (frontchannel, localhost:8081) mientras el canje de código va por el BACKCHANNEL interno
//    (keycloak:8080), SIN cambiar el `iss` central. Aquí se reescribe el host de la URL de autorización.

import { Issuer, generators } from "openid-client";

// [025] Una sola URL para navegador Y backchannel: `KC_HOSTNAME` de Keycloak (keycloak:8080). El
// navegador la resuelve vía /etc/hosts (127.0.0.1 keycloak) + puerto 8080 publicado; los contenedores por
// red. Así TODO el flujo (authorize + login-actions + callback) es consistente y el `iss` no cambia (D3).
const ISS = process.env.MANUBANK_STEPUP_OIDC_ISSUER || "http://keycloak:8080/realms/manubank";
const CLIENT_ID = process.env.MANUBANK_STEPUP_OIDC_CLIENT_ID || "stepup-as";
const CLIENT_SECRET = process.env.MANUBANK_STEPUP_OIDC_CLIENT_SECRET || "secreto-stepup-as-prueba";
const REDIRECT_URI =
  process.env.MANUBANK_STEPUP_OIDC_REDIRECT_URI || "https://auth.manubank.test:9005/federacion/callback";

let _client;
async function cliente() {
  if (!_client) {
    const issuer = await Issuer.discover(ISS);
    _client = new issuer.Client({
      client_id: CLIENT_ID,
      client_secret: CLIENT_SECRET,
      redirect_uris: [REDIRECT_URI],
      response_types: ["code"],
    });
  }
  return _client;
}

export function nonceState() {
  return { state: generators.state(), nonce: generators.nonce() };
}

// URL de autorización: tal cual la emite el discovery (keycloak:8080). El navegador la resuelve por
// /etc/hosts (127.0.0.1 keycloak) + puerto 8080 publicado; así TODO el flujo usa el mismo host.
export async function urlAutorizacion({ state, nonce }) {
  const c = await cliente();
  return c.authorizationUrl({ scope: "openid", state, nonce });
}

// Canjea el `code` por tokens (BACKCHANNEL) y devuelve el `sub` del usuario autenticado en Keycloak.
export async function resolverSub({ query, state, nonce }) {
  const c = await cliente();
  const tokenSet = await c.callback(REDIRECT_URI, query, { state, nonce });
  return tokenSet.claims().sub;
}
