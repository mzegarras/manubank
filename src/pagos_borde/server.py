"""[030] Borde de pagos — servicio fino que recibe el navegador y **relaya** al core (banco).

NO tiene secretos ni hace crypto: el core es el cliente OAuth y la fuente de verdad. Expone, tras el reverse
proxy (nginx), **exactamente dos** rutas públicas:

  GET /pagar/{payment_id}  → pide al core iniciar la autorización, muestra el importe + beneficiario
                             enmascarado (página del banco) y redirige el navegador a Keycloak.
  GET /callback            → reenvía code/state/iss al core (que verifica y captura) y muestra el resultado.

Servicio de BORDE (Principio X): alcanza SOLO al core por red privada; NO es target del Gateway de agentes;
el MCP sigue sin puerto de host. ⚠️ Scaffold no validado en vivo (ver quickstart / SEC-020).
"""

from __future__ import annotations

import os

import httpx
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse

app = FastAPI(title="ManuBank · Borde de pagos", version="0.1.0")

_CORE = os.getenv("MANUBANK_CORE_CUENTAS_URL", "http://core-cuentas:9004").rstrip("/")
_TOKEN = os.getenv(
    "MANUBANK_PAGO_BORDE_CORE_TOKEN", ""
)  # token de servicio al core (demo relajado)
_TIMEOUT = float(os.getenv("MANUBANK_PAGO_BORDE_TIMEOUT", "8"))


def _headers() -> dict:
    return {"Authorization": f"Bearer {_TOKEN}"} if _TOKEN else {}


def _pagina(titulo: str, cuerpo: str) -> HTMLResponse:
    return HTMLResponse(
        f"<!doctype html><meta charset=utf-8><title>{titulo}</title>"
        f"<body style='font-family:sans-serif;max-width:32rem;margin:3rem auto'>{cuerpo}</body>"
    )


@app.get("/pagar/{payment_id}")
def pagar(payment_id: str):
    """Inicia la autorización en el core y redirige a Keycloak; muestra el detalle del banco si falla."""
    try:
        resp = httpx.post(
            f"{_CORE}/cuentas/pagos/reservas/{payment_id}/autorizacion",
            headers=_headers(),
            timeout=_TIMEOUT,
        )
    except httpx.HTTPError:
        return _pagina("Pago", "<h1>No disponible</h1><p>Inténtalo de nuevo más tarde.</p>")
    if resp.status_code != 200:
        return _pagina("Pago", "<h1>Enlace no válido o expirado</h1><p>Vuelve a prepararlo.</p>")
    d = resp.json()
    # Consentimiento informado: el banco muestra importe + beneficiario enmascarado (FR-005).
    cuerpo = (
        f"<h1>Autoriza tu pago</h1><p>Importe: <b>{d['moneda']} {d['importe']}</b></p>"
        f"<p>Beneficiario: <b>{d['beneficiario_masked']}</b></p>"
        f"<p><a href='{d['authorize_url']}'>Continuar e iniciar sesión para aprobar</a></p>"
    )
    # En el demo mostramos la página con el enlace; en producción se podría redirigir directo:
    return _pagina("Autoriza tu pago", cuerpo)


@app.get("/callback")
def callback(code: str = "", state: str = "", iss: str = ""):
    """Reenvía la vuelta al core (que verifica y captura) y muestra el resultado genérico."""
    try:
        resp = httpx.post(
            f"{_CORE}/cuentas/pagos/autorizacion/vuelta",
            json={"code": code, "state": state, "iss": iss},
            headers=_headers(),
            timeout=_TIMEOUT,
        )
        resultado = resp.json().get("resultado") if resp.status_code == 200 else "error"
    except httpx.HTTPError:
        resultado = "error"
    if resultado == "aprobado":
        return _pagina("Pago aprobado", "<h1>Pago aprobado ✅</h1><p>Vuelve a la consola.</p>")
    return _pagina(
        "Pago", "<h1>No se completó el pago</h1><p>Vuelve a la consola e inténtalo de nuevo.</p>"
    )


# Sin bloque __main__ con lógica sensible: el contenedor lo arranca con uvicorn (ver Dockerfile).
def _redirect(
    url: str,
) -> RedirectResponse:  # utilidad para una variante de redirección directa (demo)
    return RedirectResponse(url)
