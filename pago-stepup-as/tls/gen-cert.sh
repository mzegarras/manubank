#!/usr/bin/env bash
# [024] Genera el cert TLS self-signed del AS de step-up (SEC-018). NO se versiona (ver .gitignore).
# El validador del cliente es https-only + allowlist, por eso la URL de verificación debe ser
# https://auth.manubank.test. Uso:
#   ./pago-stepup-as/tls/gen-cert.sh            # genera si no existen
#   ./pago-stepup-as/tls/gen-cert.sh --force    # regenera aunque existan
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KEY="$DIR/server.key"
CRT="$DIR/server.crt"
CN="auth.manubank.test"

if [[ "${1:-}" != "--force" && -f "$KEY" && -f "$CRT" ]]; then
  echo "[gen-cert] Ya existen $KEY y $CRT (usa --force para regenerar)."
  exit 0
fi

command -v openssl >/dev/null 2>&1 || { echo "[gen-cert] ERROR: falta openssl." >&2; exit 1; }

openssl req -x509 -newkey rsa:2048 -nodes \
  -keyout "$KEY" -out "$CRT" \
  -days 365 -subj "/CN=$CN" \
  -addext "subjectAltName=DNS:$CN"

echo "[gen-cert] OK → $KEY , $CRT (CN/SAN=$CN)"
echo "[gen-cert] Recuerda: en el host añade a /etc/hosts  ->  127.0.0.1  $CN"
