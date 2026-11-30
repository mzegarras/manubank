"""System prompt base del agente [006].

El texto vive en `system_prompt.md` (artefacto versionado, no un string dentro del código) y
aquí solo se carga. Es **mínimo y transversal** (Principio I): identidad, tono, alcance y
políticas transversales. NO nombra herramientas, ni sus parámetros, ni sus códigos de estado;
por eso incorporar una capacidad nueva no obliga a tocarlo. El detalle por-capacidad vive en la
descripción y el resultado autodescriptivo de cada herramienta (Principios II y III).
"""

from __future__ import annotations

from pathlib import Path

_RUTA_PROMPT = Path(__file__).with_name("system_prompt.md")

SYSTEM_PROMPT = _RUTA_PROMPT.read_text(encoding="utf-8").strip()
