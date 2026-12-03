"""Helper de PRUEBA: mina un JWT de usuario vía direct-grant contra Keycloak (`[017]`, C1/D5).

El usuario (o el borde que lo representa) obtiene su JWT **fuera del agente** y lo entrega al borde
del agente fuera de banda (p. ej. exportándolo a `MANUBANK_DEMO_JWT`). El agente **nunca** maneja
credenciales del usuario ni este helper es invocable por el LLM (Principio IV). No construye UI.

Uso:
    python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1
    export MANUBANK_DEMO_JWT="$(python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"

Variables (con defaults de prueba del realm `manubank-realm.json`):
    MANUBANK_OIDC_TOKEN_URL (o MANUBANK_OIDC_ISSUER), MANUBANK_KC_CLIENT (app-agente),
    MANUBANK_KC_USER_PASSWORD (prueba).
"""

from __future__ import annotations

import argparse
import os
import sys


def _token_url() -> str:
    url = os.getenv("MANUBANK_OIDC_TOKEN_URL")
    if url:
        return url
    issuer = os.getenv("MANUBANK_OIDC_ISSUER", "http://localhost:8080/realms/manubank")
    return f"{issuer.rstrip('/')}/protocol/openid-connect/token"


def main() -> None:
    parser = argparse.ArgumentParser(description="Mina un JWT de usuario de prueba (direct-grant).")
    parser.add_argument("--sub", default="cli-001", help="usuario (username) de prueba")
    parser.add_argument("--conv", default="conv-demo-1", help="conversacionId deseado")
    parser.add_argument("--password", default=os.getenv("MANUBANK_KC_USER_PASSWORD", "prueba"))
    parser.add_argument("--client", default=os.getenv("MANUBANK_KC_CLIENT", "app-agente"))
    args = parser.parse_args()

    import httpx

    # El conversacionId se porta por atributo del usuario (fallback D5) o por el mapper por-parámetro
    # (SPIKE T010). En el entorno de prueba se asume el atributo configurado en el realm export.
    datos = {
        "grant_type": "password",
        "client_id": args.client,
        "username": args.sub,
        "password": args.password,
        "scope": "openid",
    }
    try:
        resp = httpx.post(_token_url(), data=datos, timeout=10.0)
        resp.raise_for_status()
        print(resp.json()["access_token"])
    except Exception as exc:  # noqa: BLE001
        print(f"error obteniendo el token de usuario: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
