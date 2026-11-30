"""Unit de la observabilidad del agente ([011]).

Verifica INV-A3/A8/A10: el setup de trazas es **solo-propagación** y está desactivado por defecto;
con el tracing apagado NO importa OpenTelemetry (la suite corre sin la dependencia ni red) y
`span_turno()` es un no-op que no rompe el turno.
"""

from __future__ import annotations

import dataclasses

from src.agent import observabilidad
from src.shared.config import cargar_config


def _config(**overrides):
    return dataclasses.replace(cargar_config(), **overrides)


def test_desactivado_por_defecto_es_no_op():
    observabilidad._reset_para_tests()
    config = _config(tracing_enabled=False)

    observabilidad.init_observabilidad(config)

    # No-op: no se marca inicializado, no se instrumenta httpx y span_turno cede sin error.
    assert observabilidad._inicializado is False
    assert observabilidad._instrumentor is None
    with observabilidad.span_turno():
        pass


def test_span_turno_sin_init_es_contexto_vacio():
    observabilidad._reset_para_tests()
    # Sin inicializar, span_turno debe comportarse como un context manager vacío.
    with observabilidad.span_turno():
        resultado = 1 + 1
    assert resultado == 2


def test_init_activo_es_solo_propagacion_y_se_limpia():
    """Con el tracing activo, init es idempotente y no abre exportador/red (solo propagación)."""
    observabilidad._reset_para_tests()
    config = _config(tracing_enabled=True)
    try:
        observabilidad.init_observabilidad(config)
        # Si OpenTelemetry está disponible, queda inicializado; si no, degrada a no-op (FR-015).
        if observabilidad._inicializado:
            # No-op idempotente: una segunda llamada no vuelve a instrumentar.
            observabilidad.init_observabilidad(config)
        # span_turno no debe fallar en ninguno de los dos casos.
        with observabilidad.span_turno():
            pass
    finally:
        # Deshace la instrumentación global para no filtrar estado a otras pruebas.
        observabilidad._reset_para_tests()
    assert observabilidad._inicializado is False
    assert observabilidad._instrumentor is None
