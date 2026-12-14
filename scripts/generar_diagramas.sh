#!/usr/bin/env bash
# Regenera los SVG de assets/diagramas/ a partir de sus fuentes Mermaid (.mmd).
#
# Cada fuente produce dos imágenes: <nombre>-claro.svg y <nombre>-oscuro.svg.
# La fuente de verdad es el .mmd: edítalo y vuelve a correr este script; no edites los SVG a mano.
#
# Requiere Node.js (usa npx para descargar mermaid-cli la primera vez).
# Uso: ./scripts/generar_diagramas.sh
set -euo pipefail

cd "$(dirname "$0")/../assets/diagramas"

MERMAID_CLI="@mermaid-js/mermaid-cli@11"

for fuente in *.mmd; do
  nombre="${fuente%.mmd}"
  echo "Generando $nombre"
  npx -y "$MERMAID_CLI" -c mermaid.config.json -i "$fuente" -o "$nombre-claro.svg" -t default -b transparent
  npx -y "$MERMAID_CLI" -c mermaid.config.json -i "$fuente" -o "$nombre-oscuro.svg" -t dark -b transparent
done
