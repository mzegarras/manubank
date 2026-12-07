"""Core de Cuentas [021] — microservicio bancario interno (FastAPI + SQLite).

Dueño de TODA la lógica de negocio de cuentas (pertenencia, fondos, ciclo de vida del pago,
idempotencia, expiración). Servicio INTERNO (Principio X): no se publica en el MCP Gateway y solo es
alcanzable por el MCP de cuentas en red privada. Es el reemplazo real de `CoreCuentasFake`: implementa
el contrato HTTP que `src/mcp_cuentas/clients/core_cuentas.py::CoreCuentasHttp` ya consume.
"""
