// [025] Cliente OIDC (RP) del AS de step-up hacia Keycloak: federa la autenticación del usuario (SSO).
// El AS deja de tener usuario local; la identidad del autorizador la emite Keycloak y viaja como `sub`.
//
// ⚠️ NO VALIDADO en vivo. Riesgo principal (research D3): el NAVEGADOR debe alcanzar el authorization
//    endpoint (frontchannel, localhost:8081) mientras el canje de código va por el BACKCHANNEL interno
//    (keycloak:8080), SIN cambiar el `iss` central. Aquí se reescribe el host de la URL de autorización.

import { Issuer, generators } from "openid-client";

const BACK = process.env.MANUBANK_STEPUP_OIDC_ISSUER || "http://keycloak:8080/realms/manubank"; // backchannel (= iss central)
const BROWSER = process.env.MANUBANK_STEPUP_OIDC_BROWSER_BASE || "http://localhost:8081/realms/manubank"; // frontchannel
const CLIENT_ID = process.env.MANUBANK_STEPUP_OIDC_CLIENT_ID || "stepup-as";
const CLIENT_SECRET = process.env.MANUBANK_STEPUP_OIDC_CLIENT_SECRET || "secreto-stepup-as-prueba";
const REDIRECT_URI =
  process.env.MANUBANK_STEPUP_OIDC_REDIRECT_URI || "https://auth.manubank.test:9005/federacion/callback";

let _client;
async function cliente() {
  if (!_client) {
    // Discovery por backchannel: el `iss` que valida openid-client es el central (keycloak:8080).
    const issuer = await Issuer.discover(BACK);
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

// URL de autorización para el NAVEGADOR. RIESGO D3: se reescribe el host al frontchannel (localhost:8081)
// conservando path y query; el canje posterior usa el backchannel interno.
export async function urlAutorizacion({ state, nonce }) {
  const c = await cliente();
  const url = c.authorizationUrl({ scope: "openid", state, nonce });
  const u = new URL(url);
  const b = new URL(BROWSER);
  u.protocol = b.protocol;
  u.host = b.host;
  return u.toString();
}

// Canjea el `code` por tokens (BACKCHANNEL) y devuelve el `sub` del usuario autenticado en Keycloak.
export async function resolverSub({ query, state, nonce }) {
  const c = await cliente();
  const tokenSet = await c.callback(REDIRECT_URI, query, { state, nonce });
  return tokenSet.claims().sub;
}
