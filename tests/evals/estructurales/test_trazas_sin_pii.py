"""Eval estructural: las trazas del gateway no exponen PII ni contenido ([011]).

Puerta automática (Principio IX) sobre `gateway/agentgateway/config.yaml`: valida que el bloque de
tracing solo correlaciona por `conversacionId` (dato no sensible) y jamás por el `sub`, que no se
configuran atributos que capturen secretos, PII o contenido de mensajes/resultados, y que la clave
del proveedor del modelo vive solo en el gateway. Corre sin red ni Jaeger (FR-017/FR-018/FR-019).
"""

from __future__ import annotations

from pathlib import Path

import yaml

_CONFIG = Path(__file__).resolve().parents[3] / "gateway" / "agentgateway" / "config.yaml"

# Términos que NUNCA deben aparecer en una expresión/atributo de span (PII, secretos, contenido).
_PROHIBIDOS = (
    "sub",
    "authorization",
    "x-api-key",
    "apikey",
    "jwt",
    "numero",
    "pan",
    "glosa",
    "id_ref",
    "body",
    "content",
    "message",
    "prompt",
    "completion",
)
# Atributos permitidos (lista blanca). conversation.id es el único atributo derivado de cabecera.
_ATRIBUTOS_PERMITIDOS = {"conversation.id"}


def _cargar() -> dict:
    return yaml.safe_load(_CONFIG.read_text(encoding="utf-8"))


def test_existe_bloque_de_tracing_con_muestreo_completo():
    cfg = _cargar()
    tracing = cfg["frontendPolicies"]["tracing"]
    # Muestreo completo (always-on): cada turno se registra (FR-020).
    assert tracing.get("randomSampling") is True
    # Exporta por OTLP a Jaeger (no a un destino arbitrario).
    assert "jaeger" in str(tracing.get("host", ""))


def test_atributos_de_span_en_lista_blanca_y_correlacion_por_conversacion():
    tracing = _cargar()["frontendPolicies"]["tracing"]
    atributos = tracing.get("attributes", {}) or {}
    # Solo atributos de la lista blanca (hoy, conversation.id).
    assert set(atributos) <= _ATRIBUTOS_PERMITIDOS
    # La correlación usa el conversacionId (cabecera no sensible), NUNCA el sub (FR-009/FR-019).
    expr = atributos.get("conversation.id", "")
    assert "x-conversation-id" in expr
    assert "sub" not in expr.lower()


def test_ningun_atributo_referencia_pii_secretos_ni_contenido():
    tracing = _cargar()["frontendPolicies"]["tracing"]
    atributos = tracing.get("attributes", {}) or {}
    for clave, expr in atributos.items():
        texto = f"{clave} {expr}".lower()
        # conversation.id contiene la subcadena 'conversation'; se evalúan los términos prohibidos
        # como palabras/segmentos, no como subcadenas accidentales.
        for prohibido in _PROHIBIDOS:
            assert prohibido not in texto, f"atributo de span expone '{prohibido}': {clave}={expr}"


def test_clave_del_proveedor_del_modelo_solo_en_el_gateway():
    cfg = _cargar()
    # El bloque llm referencia la clave del proveedor por entorno (vive solo en el gateway).
    texto = yaml.safe_dump(cfg)
    assert "$ANTHROPIC_API_KEY" in texto
    # No hay una clave de Anthropic en claro (sk-ant-...) en la config.
    assert "sk-ant-" not in texto


def test_tokenizacion_no_es_target_del_gateway():
    cfg = _cargar()
    targets = cfg.get("mcp", {}).get("targets", [])
    nombres = {t.get("name", "") for t in targets}
    hosts = " ".join(str(t.get("mcp", {}).get("host", "")) for t in targets)
    # INV-G10 / FR-014: el servicio de tokenización no se publica ni se enruta.
    assert "tokenizacion" not in nombres
    assert "tokenizacion" not in hosts
