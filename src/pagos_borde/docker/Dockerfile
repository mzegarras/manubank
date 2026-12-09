# [030] Imagen del borde de pagos (FastAPI fino). Build context = raíz del repo (comparte pyproject/src).
FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" httpx
COPY src/pagos_borde/ ./src/pagos_borde/
ENV PYTHONPATH=/app
EXPOSE 9006
CMD ["uvicorn", "src.pagos_borde.server:app", "--host", "0.0.0.0", "--port", "9006"]
