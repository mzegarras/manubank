"""Handler de la operación `consultar_cuentas` del MCP de Cuentas (T015).

Orden de procesamiento según contracts/mcp-cuentas.consultar_cuentas.md (actualizado [008]):
  1. validar JWT (contexto de seguridad)
  2. consultar el core CON el JWT del usuario (solo cuentas del sub)
  3. TOKENIZAR el número de cada cuenta contra el vault (id_ref + mostrar) — [008]
  4. construir ResumenCuenta[] con id_ref + mostrar (ya NO en claro, SEC-001 cerrada)
  5. auditar (sin PII)
  6. devolver resultado

Resultado ∈ {ok, sin_cuentas, no_autenticado, error_origen}. Si el vault falla ⇒ error_origen,
NUNCA se devuelve el número en claro como alternativa (FR-026 / INV-M4).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasClient, CoreNoDisponible
from src.mcp_cuentas.models import ResumenCuenta, TipoCuenta
from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import VerificadorJwt, VerificadorSinFirma
from src.shared.tokenizacion_cliente import ClienteTokenizacion, TokenizacionNoDisponible


@dataclass(frozen=True)
class RespuestaConsulta:
    resultado: auditoria.Resultado
    cuentas: list[ResumenCuenta] = field(default_factory=list)


def consultar_cuentas(
    *,
    jwt_usuario: str | None,
    tipo: TipoCuenta | None,
    core: CoreCuentasClient,
    tokenizador: ClienteTokenizacion,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    # [017] Verificador de identidad inyectable; si no se provee, ruta de prueba (sin firma/HS).
    verificador: VerificadorJwt | None = None,
    timestamp: str,
) -> RespuestaConsulta:
    # 1. Validar contexto de seguridad (FR-004 / INV-3).
    try:
        contexto = (
            verificador or VerificadorSinFirma(secret=jwt_secret, algoritmo=jwt_algoritmo)
        ).validar(jwt_usuario)
    except ContextoInvalido:
        auditoria.registrar(
            contexto=None,
            operacion="consultar_cuentas",
            resultado="no_autenticado",
            num_items=0,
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
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsulta(resultado="error_origen")

    # 3. Tokenizar el número de cada cuenta contra el vault (lote atómico). Fallo ⇒ error_origen,
    #    nunca el número en claro (INV-M4 / FR-026). Sin cuentas no se tokeniza nada.
    if cuentas:
        try:
            tokenizados = tokenizador.emitir(
                jwt_usuario=jwt_usuario, tipo="cuenta", valores=[c.numero_cuenta for c in cuentas]
            )
        except TokenizacionNoDisponible:
            auditoria.registrar(
                contexto=contexto,
                operacion="consultar_cuentas",
                resultado="error_origen",
                num_items=0,
                timestamp=timestamp,
            )
            return RespuestaConsulta(resultado="error_origen")
    else:
        tokenizados = []

    # 4. Construir la vista expuesta con id_ref + masked (SEC-001 cerrada).
    resumenes = [
        ResumenCuenta.desde_cuenta(c, id_ref=t.id_ref, masked=t.mostrar)
        for c, t in zip(cuentas, tokenizados)
    ]
    resultado: auditoria.Resultado = "ok" if resumenes else "sin_cuentas"

    # 5. Auditar en todos los caminos, sin PII (INV-M5).
    auditoria.registrar(
        contexto=contexto,
        operacion="consultar_cuentas",
        resultado=resultado,
        num_items=len(resumenes),
        timestamp=timestamp,
    )

    # 6. Devolver.
    return RespuestaConsulta(resultado=resultado, cuentas=resumenes)
