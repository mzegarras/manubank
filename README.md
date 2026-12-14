# ManuBank: agente bancario con IA y MCP, seguro por diseño

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![OWASP](https://img.shields.io/badge/OWASP-LLM%20Top%2010%202025-orange)
![OAuth](https://img.shields.io/badge/OAuth-RFC%208693%20token%20exchange-green)
![Entorno](https://img.shields.io/badge/entorno-solo%20demo-red)
![Licencia](https://img.shields.io/badge/licencia-Apache%202.0-blue)

> **In English:** ManuBank is a demo banking AI agent (LangChain + Claude + MCP) that shows how to
> let an LLM check accounts and move money without trusting the LLM: an MCP gateway, PII
> tokenization, OAuth 2.0 token exchange and out-of-band payment approval. Docs are in Spanish.
> Test environment only.

## ¿Dejarías que un LLM mueva tu dinero?

Yo tampoco. En ManuBank el agente **prepara** la transferencia, pero **no puede aprobarla**: el
enlace te llega por WhatsApp y autorizas tú, con contraseña y reconocimiento facial. El modelo
nunca ve tu cuenta ni ese enlace.

ManuBank es un banco ficticio para aprender a construir agentes de IA para banca con LangChain,
Claude y MCP (Model Context Protocol). Muestra cómo usar un MCP gateway como frontera de confianza,
tokenizar datos personales (PII), delegar identidad con OAuth 2.0 token exchange y frenar un prompt
injection antes de que mueva dinero.

![Transferencia con autorización fuerte: el agente prepara el pago con datos enmascarados, el enlace llega al cliente, que aprueba en el banco desde su celular, y el banco captura](assets/manubank-transferencia.gif)

> **Qué es diseño y qué corre hoy.** WhatsApp y biometría son el diseño al que apunto. Hoy el
> repo aprueba con login en el banco y el enlace sale por consola.
>
> **Entorno de prueba, datos ficticios.** Los patrones son recomendaciones, no una garantía.
> Evalúa el riesgo con tu equipo.

## Qué controla al modelo

Ningún control depende de que el LLM "se porte bien". Todos están en código, fuera del modelo.

| El riesgo | El control |
|-----------|------------|
| El LLM ve números de cuenta o tarjeta. | Los MCP **tokenizan** antes de responder: el modelo solo recibe una referencia opaca y un valor enmascarado (`*** 1234`). |
| El agente usa una credencial todopoderosa. | **Un token por salto**, atado a un destino y a un permiso mínimo. La identidad sale del token, nunca del mensaje. |
| Un texto malicioso en un movimiento le da órdenes al agente. | El texto del origen se **sanea en el MCP** y se trata siempre como dato. |
| El agente ejecuta algo que no pediste. | **Dos pasos** con un token de confirmación que se verifica en código. |
| Un prompt injection vacía una cuenta. | **Autorización fuera de banda**: apruebas tú en el banco, y el enlace nunca pasa por el LLM. |

## Cómo se mueve el dinero

```mermaid
sequenceDiagram
    actor C as Cliente
    participant A as Modelo (LLM)
    participant X as Código del agente
    participant G as Gateway
    participant M as MCP
    participant B as Banco (core)

    C->>A: "Transfiere 50 soles a Ana"
    A->>G: preparar_pago
    G->>M: token delegado, permiso mínimo
    M->>B: reserva el pago (valida fondos)
    M-->>A: importe y cuentas enmascaradas
    A-->>C: "S/ 50.00 de *** 1234 a *** 0111. ¿Confirmas?"
    C->>A: "Sí"
    A->>G: confirmar_pago
    G->>M: token delegado, permiso mínimo
    M-->>X: enlace de aprobación
    Note over A,X: El modelo nunca ve el enlace
    X-->>C: entrega el enlace (hoy por consola, diseño por WhatsApp)
    C->>B: abre el enlace, inicia sesión y aprueba
    B->>B: verifica y captura
    M-->>A: pago realizado, con folio
    A-->>C: "Listo, folio PAG-4B81D9"
```

Todo pasa por un único camino: **Agente → Gateway → MCP → Core bancario**. El gateway es la única
salida del agente, y el core es el único que puede capturar el pago. El cliente aprueba en una página
del banco, por un camino separado del chat.

## Pruébalo

Necesitas Python 3.11+, Docker con Docker Compose y una `ANTHROPIC_API_KEY`.

```bash
python3 -m venv .venv && .venv/bin/python -m pip install -e ".[dev]"
cp .env.example .env        # edita .env y pon tu ANTHROPIC_API_KEY

./src/pagos_borde/nginx/tls/gen-cert.sh
docker compose up -d --build keycloak core-cuentas core-tarjetas mcp-cuentas mcp-tarjetas mcp-reclamos \
  tokenizacion redis agentgateway jaeger pagos-borde-app pagos-borde

export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
docker compose run --rm --build -e MANUBANK_DEMO_JWT agent "¿me muestras mis cuentas?"
```

Para hacer la transferencia completa, sigue [Pago por enlace](docs/TECNICO.md#pago-por-enlace).
Si algo falla al arrancar, mira el [Quickstart detallado](docs/TECNICO.md#3-quickstart).

## Lo que todavía no está resuelto

Este repo documenta sus controles y también sus huecos. Las
[brechas vigentes](docs/TECNICO.md#5-brechas-vigentes) están listadas con severidad y estado, y
los atajos de la demo están en [Demo vs. producción](docs/TECNICO.md#6-demo-vs-producción).
No copies la configuración de la demo tal cual.

## Sigue leyendo

| Si quieres… | Ve a |
|-------------|------|
| Entender la arquitectura, las redes y el flujo de tokens | [Arquitectura](docs/TECNICO.md#2-arquitectura) |
| Ver cada capacidad con su patrón de defensa | [Capacidades](docs/TECNICO.md#4-capacidades-y-patrones-de-defensa) |
| Elegir el patrón mínimo para tu propio agente | [¿Qué patrón necesito?](docs/TECNICO.md#qué-patrón-necesito) |
| Operar la demo y correr las pruebas | [Guía de operación](docs/TECNICO.md#7-guía-de-operación) |
| Aportar cerrando una brecha | [Contribuir](docs/TECNICO.md#10-contribuir) |

Toda la parte técnica está en [`docs/TECNICO.md`](docs/TECNICO.md).

## Tu opinión

¿Aprobarías un pago desde un enlace de WhatsApp, o solo dentro de la app del banco? Abre un
[issue](https://github.com/mzegarras/manubank/issues) y cuéntame cómo lo resolverías.

Este repo nació de [este post en LinkedIn](https://lnkd.in/p/e85HHAhY). La conversación sigue ahí.

Si el repo te sirvió, una ⭐ ayuda a que llegue a más equipos.

## Licencia

Copyright 2026 Manuel Zegarra.

Este proyecto se publica bajo la [licencia Apache 2.0](LICENSE). Puedes usarlo, modificarlo y
redistribuirlo, también con fines comerciales, conservando los avisos de copyright y de licencia.
Se entrega tal cual, sin garantías.
