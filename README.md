# ManuBank — Agente bancario

Agente conversacional bancario construido **módulo a módulo**, cuyo objetivo rector es
**identificar brechas de seguridad**. Módulo 1 (actual): consulta de cuentas mediante una
única tool del agente (LangChain + Claude) → MCP Gateway → MCP de Cuentas.

> ⚠️ **SEC-001 vigente** (ver [`WARNING.MD`](WARNING.MD)): en esta iteración los datos de
> cuenta viajan **en claro** (sin tokenización). **Usar solo con datos y entorno de prueba.**

Arquitectura, convenciones y disciplina de versiones: ver [`CLAUDE.md`](CLAUDE.md).

## Requisitos

- Python 3.11+
- (Opcional) Docker + Docker Compose
- Una `ANTHROPIC_API_KEY` para conversar con Claude (créala en https://console.anthropic.com).
  No es necesaria para correr las pruebas.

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

## Probar el agente

### Opción A — Local (dos terminales)

**Terminal 1** — levanta el MCP de Cuentas por HTTP (escucha en `:8000/mcp`):

```bash
MANUBANK_MCP_TRANSPORT=streamable-http .venv/bin/python -m src.mcp_cuentas.server
```

**Terminal 2** — carga el entorno y lanza el agente con un mensaje:

```bash
set -a; source .env; set +a
MANUBANK_MCP_GATEWAY_URL=http://localhost:8000 \
  .venv/bin/python -m src.agent.main "¿me muestras mis cuentas?"
```

Usa un JWT de prueba del cliente `cli-001` por defecto. Para otro cliente, pásalo con
`MANUBANK_DEMO_JWT=<jwt>`.

### Opción B — Docker Compose

```bash
docker compose build
docker compose up -d mcp-cuentas
docker compose run --rm agent "¿me muestras mis cuentas?"
```

El compose ya conecta el agente al MCP (`MANUBANK_MCP_GATEWAY_URL=http://mcp-cuentas:8000`)
y lee `ANTHROPIC_API_KEY` de `.env`.

## Ejecutar las pruebas

No requieren Claude ni red (usan dobles en memoria):

```bash
.venv/bin/python -m pytest -q
# un archivo / un caso:
.venv/bin/python -m pytest tests/integration/test_consulta_cuentas.py
.venv/bin/python -m pytest tests/unit/test_shared.py::test_validar_jwt_extrae_terna
```

Se espera **21 passed, 1 xfailed**. El `xfailed` es intencional: la prueba que valida la
no exposición de PII fallará hasta que se remedie **SEC-001** (integrar tokenización).

## Lint / formato

```bash
.venv/bin/ruff check src tests      # --fix para autocorregir
.venv/bin/black src tests
```
