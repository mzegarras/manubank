# Agente ManuBank — imagen del módulo (se construye desde la raíz del repo).
# Contexto de build: raíz del proyecto (comparte src/ y pyproject.toml).
FROM python:3.11-slim

WORKDIR /app

# Dependencias (reflejan pyproject.toml [project.dependencies]).
RUN pip install --no-cache-dir \
    "langchain>=0.3" \
    "langchain-anthropic>=0.3" \
    "mcp>=2" \
    "httpx>=0.27" \
    "pyjwt>=2.8" \
    "pydantic>=2"

COPY src ./src

ENV PYTHONPATH=/app

# Entrypoint de demo: invoca al agente con un mensaje (override con `command` en compose).
ENTRYPOINT ["python", "-m", "src.agent.main"]
CMD ["Hola, ¿me muestras mis cuentas?"]
