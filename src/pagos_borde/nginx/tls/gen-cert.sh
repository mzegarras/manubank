#!/usr/bin/env bash
# [030] Genera un certificado TLS self-signed para el borde de pagos (SOLO demo, SEC-020).
# Uso: ./pagos-borde/nginx/tls/gen-cert.sh
set -euo pipefail
dir="$(cd "$(dirname "$0")" && pwd)"
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -keyout "$dir/pagos.key" -out "$dir/pagos.crt" \
  -subj "/CN=pagos.manubank.test" \
  -addext "subjectAltName=DNS:pagos.manubank.test"
echo "Cert self-signed generado en $dir (pagos.crt / pagos.key)."
