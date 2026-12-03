# MCP de Reclamos [013] — imagen del módulo (se construye desde la raíz del repo).
# Contexto de build: raíz del proyecto (comparte src/ y pyproject.toml).
FROM python:3.11-slim

WORKDIR /app

# Dependencias (reflejan pyproject.toml [project.dependencies]).
RUN pip install --no-cache-dir \
    "langchain>=0.3" \
    "langchain-anthropic>=0.3" \
    "mcp>=2" \
    "httpx>=0.27" \
    "pyjwt[crypto]>=2.8" \
    "pydantic>=2"

# Código fuente (solo lo necesario; src/shared es compartido).
COPY src ./src

ENV PYTHONPATH=/app \
    MANUBANK_MCP_TRANSPORT=streamable-http \
    MANUBANK_MCP_HOST=0.0.0.0 \
    MANUBANK_MCP_PORT=8000 \
    MANUBANK_CORE_FAKE=true

EXPOSE 8000

# Publica preparar_reclamo / presentar_reclamo / consultar_reclamos por streamable-http en :8000/mcp.
# [013] No usa el vault: el id de movimiento no es sensible y el número de producto no se expone.
CMD ["python", "-m", "src.mcp_reclamos.server"]
