// [024] AS de step-up de pago de ManuBank — Device Authorization Grant (RFC 8628) + Rich
// Authorization Requests (RFC 9396) con node-oidc-provider.
//
// Objetivo: el usuario autoriza DE VERDAD un pago concreto en el navegador; el access token resultante
// (JWT) porta `authorization_details` (payment_initiation: paymentId + importe + moneda + hash del
// beneficiario) que el MCP reverifica a la vuelta (binding, SEC-015/[020]) SIN confiar en datos
// reenviados. NO reemplaza a Keycloak (identidad/OBO siguen ahí). NO es target del gateway (Principio X).
//
// ⚠️ NO VALIDADO en el entorno de implementación (sin stack Node vivo). Puntos de riesgo marcados con
//    «RIESGO»: muy probablemente requieran un ajuste contra la versión real de `oidc-provider`.

import fs from "node:fs";
import https from "node:https";
import path from "node:path";
import { fileURLToPath } from "node:url";

import express from "express";
import Provider, { errors } from "oidc-provider";

// [025] Federación a Keycloak (SSO): la interacción de login delega en Keycloak (RP OIDC).
import { nonceState, resolverSub, urlAutorizacion } from "./federacion.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// La URL que ve el navegador Y la base que sondea el MCP deben ser LA MISMA (research D3): una sola URL
// elimina el desajuste de host. `auth.manubank.test` resuelve: en el host por /etc/hosts; en la red del
// MCP por alias de red del compose.
const ISSUER = process.env.MANUBANK_STEPUP_ISSUER || "https://auth.manubank.test";
// client_id que envía `AutorizacionStepUpHttp` (= MANUBANK_OIDC_CLIENT_ID del MCP).
const CLIENT_ID = process.env.MANUBANK_STEPUP_CLIENT_ID || "mcp-cuentas";
const PORT = Number(process.env.MANUBANK_STEPUP_PORT || 9005);

// [025] SIN usuario local: la autenticación se FEDERA a Keycloak (SSO). La identidad del autorizador
// (sub) la emite Keycloak y el MCP exige que coincida con el dueño del pago.

const configuration = {
  // Rutas estilo Keycloak: así `AutorizacionStepUpHttp` (rutas hardcodeadas) y `binding.py` NO cambian.
  routes: {
    device_authorization: "/protocol/openid-connect/auth/device",
    token: "/protocol/openid-connect/token",
    code_verification: "/device", // donde el usuario introduce/confirma el user_code
  },

  clients: [
    {
      client_id: CLIENT_ID,
      // Cliente público device-grant: el MCP solo envía client_id (sin secreto) al device-auth/token.
      token_endpoint_auth_method: "none",
      grant_types: ["urn:ietf:params:oauth:grant-type:device_code"],
      response_types: [],
      redirect_uris: [],
    },
  ],

  features: {
    deviceFlow: { enabled: true },
    // RFC 9396: tipo `payment_initiation`. `validate` rechaza formas inesperadas (defensa); los campos
    // se CONSERVAN tal cual para que el MCP los reverifique.
    richAuthorizationRequests: {
      enabled: true,
      types: {
        payment_initiation: {
          validate(ctx, detail /*, client */) {
            const amt = detail?.instructedAmount;
            if (
              detail?.type !== "payment_initiation" ||
              typeof detail?.paymentId !== "string" ||
              typeof detail?.creditorAccountHash !== "string" ||
              !amt ||
              typeof amt.amount !== "string" ||
              typeof amt.currency !== "string"
            ) {
              throw new errors.InvalidRequest("authorization_details payment_initiation inválido");
            }
          },
        },
      },
    },
    // JWT access token: node-oidc-provider devuelve JWT AT configurando un resource server.
    resourceIndicators: {
      enabled: true,
      defaultResource() {
        return ISSUER;
      },
      getResourceServerInfo() {
        // RIESGO: el formato/claves exactas del JWT AT varían por versión de oidc-provider. Lo clave para
        // el MCP es que el AT sea JWT y lleve el claim `authorization_details` (ver extraTokenClaims).
        return {
          scope: "openid",
          accessTokenFormat: "jwt",
          jwt: { sign: { alg: "RS256" } },
        };
      },
      useGrantedResource() {
        return true;
      },
    },
  },

  // RIESGO (el más importante): asegurar que el `authorization_details` concedido quede como CLAIM del
  // JWT access token, que es de donde `binding.py` lo lee. Se copia defensivamente desde el token/grant.
  extraTokenClaims(ctx, token) {
    const rar = token.rar || token.authorizationDetails || token.claims?.authorization_details;
    return rar ? { authorization_details: rar } : undefined;
  },

  // Dónde se resuelve la interacción (login + consentimiento).
  interactions: {
    url(ctx, interaction) {
      return `/interaction/${interaction.uid}`;
    },
  },

  // [025] La cuenta la define Keycloak: `id` = `sub` recibido por la federación. `sub` del token = id.
  async findAccount(ctx, id) {
    return { accountId: id, async claims() { return { sub: id }; } };
  },

  // Dev: issuer http/https self-signed; cookies no estrictas (SEC-018, solo demo).
  cookies: { keys: [process.env.MANUBANK_STEPUP_COOKIE_KEY || "demo-cookie-key"] },
  // RIESGO: en producción, jwks reales y persistentes; aquí se deja que la lib genere claves efímeras.
};

const provider = new Provider(ISSUER, configuration);
provider.proxy = true; // detrás de TLS/propxy del compose

const app = express();
app.use(express.urlencoded({ extended: false }));

// [025] Correlación federación↔interacción (en memoria, demo). `pendientes[state] = {uid, nonce}` liga
// el callback de Keycloak con la interacción; `resueltos[uid] = sub` guarda la identidad autenticada.
// RIESGO: el callback (/federacion/callback) y la interacción (/interaction/:uid) comparten navegador;
// la correlación por `state`→`uid` evita depender de la cookie de interacción en el callback.
const pendientes = new Map();
const resueltos = new Map();

// --- Interacción: login FEDERADO a Keycloak + consentimiento (SEC-018 reducida: sin usuario local) ---
app.get("/interaction/:uid", async (req, res, next) => {
  try {
    const details = await provider.interactionDetails(req, res);
    const { prompt, uid } = details;
    const rar = details.params?.authorization_details;
    const pago = Array.isArray(rar) ? rar.find((d) => d.type === "payment_initiation") : undefined;
    const resumen = pago
      ? `Importe ${pago.instructedAmount.amount} ${pago.instructedAmount.currency} · Beneficiario ${pago.creditorAccount?.masked ?? "***"}`
      : "(sin detalle de pago)";

    if (prompt.name === "login") {
      const sub = resueltos.get(uid);
      if (sub) {
        // [025] Vuelta de Keycloak: la identidad real autenticó ⇒ finaliza el login con ese `sub`.
        resueltos.delete(uid);
        return provider.interactionFinished(
          req,
          res,
          { login: { accountId: sub } },
          { mergeWithLastSubmission: false }
        );
      }
      // Primera visita: redirige a Keycloak (SSO). No hay form local.
      const { state, nonce } = nonceState();
      pendientes.set(state, { uid, nonce });
      const url = await urlAutorizacion({ state, nonce });
      return res.redirect(url);
    }

    // consent (la identidad ya está en la sesión = sub de Keycloak)
    return res.send(
      _html(`
      <h2>Confirmar autorización</h2>
      <p><strong>${resumen}</strong></p>
      <form method="post" action="/interaction/${uid}/confirm"><button>Aprobar</button></form>
      <form method="post" action="/interaction/${uid}/abort"><button>Rechazar</button></form>`)
    );
  } catch (err) {
    next(err);
  }
});

// [025] Callback del brokering: Keycloak devuelve el `code`; el AS lo canja (backchannel) → `sub`.
app.get("/federacion/callback", async (req, res, next) => {
  try {
    const { state } = req.query;
    const p = pendientes.get(state);
    if (!p) return res.status(400).send(_html("<p>Estado de autorización no válido.</p>"));
    pendientes.delete(state);
    const sub = await resolverSub({ query: req.query, state, nonce: p.nonce });
    resueltos.set(p.uid, sub);
    return res.redirect(`/interaction/${p.uid}`); // vuelve a la interacción (cookie presente) a finalizar
  } catch (err) {
    next(err);
  }
});

app.post("/interaction/:uid/confirm", async (req, res, next) => {
  try {
    const details = await provider.interactionDetails(req, res);
    const accountId = details.session?.accountId; // = sub autenticado en Keycloak
    const grant = new provider.Grant({ accountId, clientId: CLIENT_ID });
    grant.addOIDCScope("openid");
    // RIESGO: asociar el authorization_details concedido al grant puede requerir API específica de la
    // versión (p. ej. grant.addRar / details.params.authorization_details). Validar en vivo.
    const grantId = await grant.save();
    await provider.interactionFinished(req, res, { consent: { grantId } }, { mergeWithLastSubmission: true });
  } catch (err) {
    next(err);
  }
});

app.post("/interaction/:uid/abort", async (req, res, next) => {
  try {
    await provider.interactionFinished(
      req,
      res,
      { error: "access_denied", error_description: "Autorización rechazada por el usuario" },
      { mergeWithLastSubmission: false }
    );
  } catch (err) {
    next(err);
  }
});

app.use(provider.callback());

function _html(body) {
  return `<!doctype html><meta charset="utf-8"><title>ManuBank step-up</title><body style="font-family:sans-serif;max-width:40rem;margin:2rem auto">${body}</body>`;
}

// TLS self-signed (SEC-018): requerido porque el validador del cliente es https-only (ver tls/README).
const key = fs.readFileSync(path.join(__dirname, "tls", "server.key"));
const cert = fs.readFileSync(path.join(__dirname, "tls", "server.crt"));
https.createServer({ key, cert }, app).listen(PORT, () => {
  console.log(`[pago-stepup-as] escuchando en https://0.0.0.0:${PORT} (issuer ${ISSUER})`);
});
