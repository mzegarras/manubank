# Core de Tarjetas [031] — microservicio bancario interno (se construye desde la raíz del repo).
# Contexto de build: raíz del proyecto (comparte src/ y pyproject.toml).
# Servicio INTERNO: solo en la red privada manubank-core; NUNCA es target del MCP Gateway (Principio X).
# De SOLO LECTURA: a diferencia del core de cuentas ([021]/[030]) NO es cliente OAuth ⇒ sin httpx.
FROM python:3.11-slim

WORKDIR /app

# Dependencias del servicio (HTTP FastAPI + verificación OIDC RS256). SQLite es stdlib (sin dep).
# pyjwt[crypto]: la verificación OIDC del token delegado usa RS256 ([017]/[018]) y requiere cryptography.
RUN pip install --no-cache-dir \
    "pydantic>=2" \
    "pyjwt[crypto]>=2.8" \
    "fastapi>=0.110" \
    "uvicorn>=0.29"

# Código fuente (src/shared es compartido).
COPY src ./src

ENV PYTHONPATH=/app \
    MANUBANK_CORE_HOST=0.0.0.0 \
    MANUBANK_CORE_PORT=9001 \
    MANUBANK_CORE_DB_PATH=/data/core_tarjetas.db \
    MANUBANK_CORE_SEED=true

# Volumen durable para la BD SQLite (FR-010): sobrevive a reinicios del contenedor.
VOLUME ["/data"]

EXPOSE 9001

# Arranca el core HTTP (FastAPI/uvicorn) en :9001.
CMD ["python", "-m", "src.core_tarjetas.server"]
