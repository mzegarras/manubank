# ManuBank — Agente bancario

Agente conversacional bancario construido **módulo a módulo**, cuyo objetivo rector es
**identificar brechas de seguridad**. Flujo actual: consulta de cuentas mediante una única tool
del agente (LangChain + Claude) → **MCP Gateway (agentgateway)** → MCP de Cuentas → core.

El agente **solo** alcanza el MCP a través del gateway (frontera de confianza, Principio IV): el
gateway exige una credencial de aplicación y el MCP queda aislado en una red interna sin puerto
de host. Ver la feature [`specs/002-gateway-agentgateway`](specs/002-gateway-agentgateway/spec.md).

> ⚠️ **Brechas vigentes** (ver [`WARNING.MD`](WARNING.MD)). **Usar solo con datos y entorno de prueba.**
> - **SEC-001**: los datos de cuenta viajan **en claro** (sin tokenización).
> - **SEC-002**: el tramo gateway→MCP no lleva token de aplicación (se apoya en aislamiento de red).

Arquitectura, convenciones y disciplina de versiones: ver [`CLAUDE.md`](CLAUDE.md).

## Requisitos

- Python 3.11+ (para las pruebas y el modo local)
- Docker + Docker Compose (para el flujo completo a través del gateway)
- Una `ANTHROPIC_API_KEY` para conversar con Claude (créala en https://console.anthropic.com).
  No es necesaria para correr las pruebas ni para validar la frontera (ver más abajo).

## Instalación

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
```

Configura el entorno copiando la plantilla y rellenando tu key:

```bash
cp .env.example .env
# edita .env y pon ANTHROPIC_API_KEY=sk-ant-...
```

`.env` está en `.gitignore`. Sin `MANUBANK_JWT_SECRET` el agente corre en **modo prueba**
(JWT sin verificar firma) y con `MANUBANK_CORE_FAKE=true` (core en memoria con clientes de
prueba: `cli-001` tiene cuentas, `cli-002` no).

La credencial de aplicación agente→gateway viene de `.env`: `MANUBANK_GATEWAY_APP_TOKEN` (la que
envía el agente) debe coincidir con `MANUBANK_GATEWAY_API_KEY` (la que exige el gateway). En
`.env.example` ambas traen un valor ficticio de prueba ya coincidente.

## Ejecutar y probar (Docker Compose, a través del gateway)

Este es el flujo real de la arquitectura: el agente pasa por **agentgateway**.

```bash
# 1) Levanta la frontera + el MCP (sin el agente todavía):
docker compose up -d --build mcp-cuentas agentgateway

# 2) Conversa con el agente (va agente → gateway → MCP → core). Requiere ANTHROPIC_API_KEY en .env:
docker compose run --rm agent "¿me muestras mis cuentas?"
```

El compose ya conecta el agente al gateway (`MANUBANK_MCP_GATEWAY_URL=http://agentgateway:3000/mcp`),
le pasa la credencial de aplicación y lee `ANTHROPIC_API_KEY` de `.env`. Usa un JWT de prueba de
`cli-001` por defecto; para otro cliente, `docker compose run --rm -e MANUBANK_DEMO_JWT=<jwt> agent "..."`.

**Consola de admin de agentgateway** (⚠️ sin autenticación; solo inspección local):
<http://localhost:15000/ui>. Readiness: `curl -sf http://localhost:15021/healthz/ready`.

Para parar y limpiar: `docker compose down -v`.

### Validar la frontera sin Claude (opcional)

Comprueba el aislamiento y la credencial **sin** gastar API de Claude, usando el cliente real del
agente contra el gateway ya levantado (paso 1 de arriba):

```bash
set -a; source .env; set +a
.venv/bin/python - <<'PY'
import jwt, warnings; warnings.filterwarnings("ignore")
from src.agent.clients.mcp_cuentas_http import McpCuentasHttp
j = jwt.encode({"sub":"cli-001","azp":"app","conversacionId":"c1"}, "clave-de-prueba", algorithm="HS256")
url, tok = "http://localhost:3000/mcp", "token-de-prueba-agente"
print("E1 con credencial :", McpCuentasHttp(url, app_token=tok).consultar_cuentas(jwt_usuario=j, tipo=None)["resultado"])   # ok
print("E3 sin credencial :", McpCuentasHttp(url, app_token=None).consultar_cuentas(jwt_usuario=j, tipo=None)["resultado"])  # error_origen
PY

# E2: con el gateway detenido, no hay ruta directa al MCP → falla de forma controlada:
docker compose stop agentgateway
# (repite el bloque Python: ahora E1 también devuelve 'error_origen')
```

### Modo local sin gateway (solo depurar el MCP)

> ⚠️ Este modo **omite la frontera**: el agente habla directo con el MCP. Úsalo solo para
> depurar el MCP de forma aislada, no para validar la arquitectura.

```bash
# Terminal 1 — MCP por HTTP (escucha en :8000/mcp):
MANUBANK_MCP_TRANSPORT=streamable-http .venv/bin/python -m src.mcp_cuentas.server
# Terminal 2 — agente apuntando directo al MCP (el MCP no exige credencial; la frontera se omite):
set -a; source .env; set +a
MANUBANK_MCP_GATEWAY_URL=http://localhost:8000 \
  .venv/bin/python -m src.agent.main "¿me muestras mis cuentas?"
```

## Ejecutar las pruebas

No requieren Claude ni red (usan dobles en memoria):

```bash
.venv/bin/python -m pytest -q
# un archivo / un caso:
.venv/bin/python -m pytest tests/integration/test_consulta_cuentas.py
.venv/bin/python -m pytest tests/unit/test_shared.py::test_validar_jwt_extrae_terna
```

Se espera **35 passed, 1 xfailed**. El `xfailed` es intencional: la prueba que valida la
no exposición de PII fallará hasta que se remedie **SEC-001** (integrar tokenización).

## Lint / formato

```bash
.venv/bin/ruff check src tests      # --fix para autocorregir
.venv/bin/black src tests
```
