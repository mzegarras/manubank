"""Handler de la operación `consultar_cuentas` del MCP de Cuentas (T015).

Orden de procesamiento según contracts/mcp-cuentas.consultar_cuentas.md:
  1. validar JWT (contexto de seguridad)
  2. consultar el core CON el JWT del usuario (solo cuentas del sub)
  3. construir ResumenCuenta[] EN CLARO (SEC-001)
  4. auditar (sin PII)
  5. devolver resultado

Resultado ∈ {ok, sin_cuentas, no_autenticado, error_origen}.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasClient, CoreNoDisponible
from src.mcp_cuentas.models import ResumenCuenta, TipoCuenta
from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoInvalido, validar_jwt


@dataclass(frozen=True)
class RespuestaConsulta:
    resultado: auditoria.Resultado
    cuentas: list[ResumenCuenta] = field(default_factory=list)


def consultar_cuentas(
    *,
    jwt_usuario: str | None,
    tipo: TipoCuenta | None,
    core: CoreCuentasClient,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    timestamp: str,
) -> RespuestaConsulta:
    # 1. Validar contexto de seguridad (FR-004 / INV-3).
    try:
        contexto = validar_jwt(jwt_usuario, secret=jwt_secret, algoritmo=jwt_algoritmo)
    except ContextoInvalido:
        auditoria.registrar(
            contexto=None,
            operacion="consultar_cuentas",
            resultado="no_autenticado",
            num_cuentas=0,
            timestamp=timestamp,
        )
        return RespuestaConsulta(resultado="no_autenticado")

    # 2. Consultar el core con el JWT del usuario (pertenencia aguas arriba, INV-M2).
    try:
        cuentas = core.cuentas_del_usuario(jwt_usuario=jwt_usuario, tipo=tipo)  # type: ignore[arg-type]
    except CoreNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion="consultar_cuentas",
            resultado="error_origen",
            num_cuentas=0,
            timestamp=timestamp,
        )
        return RespuestaConsulta(resultado="error_origen")

    # 3. Construir la vista expuesta (SEC-001: datos en claro).
    resumenes = [ResumenCuenta.desde_cuenta(c) for c in cuentas]
    resultado: auditoria.Resultado = "ok" if resumenes else "sin_cuentas"

    # 4. Auditar en todos los caminos, sin PII (INV-M5).
    auditoria.registrar(
        contexto=contexto,
        operacion="consultar_cuentas",
        resultado=resultado,
        num_cuentas=len(resumenes),
        timestamp=timestamp,
    )

    # 5. Devolver.
    return RespuestaConsulta(resultado=resultado, cuentas=resumenes)
