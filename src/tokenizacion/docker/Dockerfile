# Servicio de tokenización [008] — vault interno (se construye desde la raíz del repo).
# Contexto de build: raíz del proyecto (comparte src/ y pyproject.toml).
# Servicio INTERNO: solo en la red privada manubank-vault; NUNCA es target del MCP Gateway (Principio X).
FROM python:3.11-slim

WORKDIR /app

# Dependencias del servicio (vault HTTP + almacén Redis + reglas de enmascarado en YAML [010]).
# pyjwt[crypto]: la verificación OIDC del JWT de usuario usa RS256 ([017]) y requiere `cryptography`;
# la imagen del vault es minimalista y no lo recibe de forma transitiva (a diferencia de los MCP).
RUN pip install --no-cache-dir \
    "pydantic>=2" \
    "pyjwt[crypto]>=2.8" \
    "redis>=5" \
    "fastapi>=0.110" \
    "uvicorn>=0.29" \
    "pyyaml>=6"

# Código fuente (src/shared es compartido).
COPY src ./src

ENV PYTHONPATH=/app \
    MANUBANK_TOKENIZACION_HOST=0.0.0.0 \
    MANUBANK_TOKENIZACION_PORT=9002 \
    MANUBANK_REDIS_URL=redis://redis:6379/0

EXPOSE 9002

# Arranca el servicio HTTP de tokenización (FastAPI/uvicorn) en :9002.
CMD ["python", "-m", "src.tokenizacion.server"]
