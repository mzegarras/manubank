"""Handler de la operación `consultar_tarjetas` del MCP de Tarjetas (T013).

Orden de procesamiento según contracts/mcp-tarjetas.consultar_tarjetas.md:
  1. validar JWT (contexto de seguridad)
  2. consultar el core CON el JWT del usuario (solo tarjetas del sub)
  3. construir ResumenTarjeta[] EN CLARO (SEC-003), con ambos flags (tri-estado)
  4. auditar (sin PII; operacion=consultar_tarjetas, num_items)
  5. devolver resultado

Resultado ∈ {ok, sin_tarjetas, no_autenticado, error_origen}.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.mcp_tarjetas.clients.core_tarjetas import CoreNoDisponible, CoreTarjetasClient
from src.mcp_tarjetas.models import ResumenTarjeta, TipoTarjeta
from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoInvalido, validar_jwt


@dataclass(frozen=True)
class RespuestaConsulta:
    resultado: auditoria.Resultado
    tarjetas: list[ResumenTarjeta] = field(default_factory=list)


def consultar_tarjetas(
    *,
    jwt_usuario: str | None,
    tipo: TipoTarjeta | None,
    core: CoreTarjetasClient,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    timestamp: str,
) -> RespuestaConsulta:
    # 1. Validar contexto de seguridad (FR-006 / INV-T3).
    try:
        contexto = validar_jwt(jwt_usuario, secret=jwt_secret, algoritmo=jwt_algoritmo)
    except ContextoInvalido:
        auditoria.registrar(
            contexto=None,
            operacion="consultar_tarjetas",
            resultado="no_autenticado",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsulta(resultado="no_autenticado")

    # 2. Consultar el core con el JWT del usuario (pertenencia aguas arriba, INV-MT2).
    try:
        tarjetas = core.tarjetas_del_usuario(jwt_usuario=jwt_usuario, tipo=tipo)  # type: ignore[arg-type]
    except CoreNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion="consultar_tarjetas",
            resultado="error_origen",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsulta(resultado="error_origen")

    # 3. Construir la vista expuesta (SEC-003: datos en claro; flags tri-estado sin default).
    resumenes = [ResumenTarjeta.desde_tarjeta(t) for t in tarjetas]
    resultado: auditoria.Resultado = "ok" if resumenes else "sin_tarjetas"

    # 4. Auditar en todos los caminos, sin PII (INV-MT5).
    auditoria.registrar(
        contexto=contexto,
        operacion="consultar_tarjetas",
        resultado=resultado,
        num_items=len(resumenes),
        timestamp=timestamp,
    )

    # 5. Devolver.
    return RespuestaConsulta(resultado=resultado, tarjetas=resumenes)
