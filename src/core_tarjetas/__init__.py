"""Core de Tarjetas [031] — microservicio bancario interno de solo lectura.

Espejo estructural recortado de `src/core_cuentas/` ([021]): FastAPI + SQLite durable, dueño de la
lógica de negocio de tarjetas (pertenencia por `sub`, filtros, periodo de movimientos). Sin operaciones
con efecto (no hay reservas/pagos), por lo que NO incluye `servicio.py` ni `cliente_oidc.py`.

Servicio INTERNO (Principio X): sin puerto de host, NO target del Gateway; solo alcanzable por el MCP de
tarjetas en la red privada `manubank-core`.
"""
