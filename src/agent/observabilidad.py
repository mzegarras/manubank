"""[011] Observabilidad del agente: SOLO propagación de contexto de traza.

El agente NO exporta spans ni se conecta a Jaeger (FR-007a / INV-A3). Configura un `TracerProvider`
**sin exportador** y la instrumentación de `httpx`, de modo que cada petición saliente del agente
—al modelo (SDK de Anthropic sobre httpx) y a los MCP (cliente streamable-http)— lleve la cabecera
`traceparent` bajo el span del turno. El gateway **continúa** esa traza y es el único que emite spans
a Jaeger.

Todo es best-effort y está gateado por `MANUBANK_TRACING_ENABLED`: desactivado (por defecto en
tests/CLI) es un **no-op** y NUNCA importa OpenTelemetry, de modo que la suite corre sin la
dependencia y sin red (FR-015/FR-016 / INV-A8/A10).
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator

from src.shared.config import Config

_inicializado = False
_instrumentor = None  # instancia de HTTPXClientInstrumentor cuando el tracing está activo


def init_observabilidad(config: Config) -> None:
    """Activa la propagación de contexto (idempotente). No-op si el tracing está desactivado."""
    global _inicializado, _instrumentor
    if _inicializado or not config.tracing_enabled:
        return
    # Import perezoso: con el tracing desactivado NUNCA se importa OpenTelemetry explícitamente
    # desde aquí (el agente Docker solo instala OTel cuando se usa; FR-016).
    try:
        from opentelemetry import trace
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.sampling import ALWAYS_ON
    except ImportError:
        # Sin las dependencias instaladas, el agente sigue funcionando sin trazas (FR-015).
        return
    # TracerProvider SIN SpanProcessor/exportador: crea el contexto de traza (y su traceparent),
    # pero no exporta nada → el agente no se conecta a Jaeger (FR-007a). Muestreo completo (FR-020).
    trace.set_tracer_provider(TracerProvider(sampler=ALWAYS_ON))
    _instrumentor = HTTPXClientInstrumentor()
    _instrumentor.instrument()
    _inicializado = True


@contextlib.contextmanager
def span_turno(nombre: str = "turno") -> Iterator[None]:
    """Envuelve un turno en un span raíz que define el `trace_id` del turno (FR-008 / INV-A4).

    No-op si el tracing está desactivado (el turno se resuelve igual).
    """
    if not _inicializado:
        yield
        return
    from opentelemetry import trace

    tracer = trace.get_tracer("manubank.agent")
    with tracer.start_as_current_span(nombre):
        yield


def _reset_para_tests() -> None:
    """Restablece el estado global y deshace la instrumentación httpx (solo para pruebas)."""
    global _inicializado, _instrumentor
    if _instrumentor is not None:
        try:
            _instrumentor.uninstrument()
        except Exception:  # noqa: BLE001, S110 — limpieza best-effort en tests
            pass
        _instrumentor = None
    _inicializado = False
