"""Servicio interno de tokenización de PII (`[008]`).

Emite referencias opacas y temporales (`id_ref`) + un valor enmascarado (`mostrar`) para cualquier
valor sensible, y las resuelve de vuelta al valor real SOLO para uso interno de los MCP. Es un
servicio interno: NUNCA se publica en el MCP Gateway (Principio X). Ver spec 008.
"""
