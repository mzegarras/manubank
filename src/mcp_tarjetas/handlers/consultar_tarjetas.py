"""Handler de la operación `consultar_tarjetas` del MCP de Tarjetas (T013).

Orden de procesamiento según contracts/mcp-tarjetas.consultar_tarjetas.md (actualizado [008]):
  1. validar JWT (contexto de seguridad)
  2. consultar el core CON el JWT del usuario (solo tarjetas del sub)
  3. TOKENIZAR el PAN de cada tarjeta contra el vault (id_ref + mostrar) — [008]
  4. construir ResumenTarjeta[] con id_ref + mostrar (ya NO el PAN en claro), con ambos flags
  5. auditar (sin PII; operacion=consultar_tarjetas, num_items)
  6. devolver resultado

Resultado ∈ {ok, sin_tarjetas, no_autenticado, error_origen}. Si el vault falla ⇒ error_origen,
NUNCA se devuelve el PAN en claro como alternativa (FR-026 / INV-M5).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.mcp_tarjetas.clients.core_tarjetas import CoreNoDisponible, CoreTarjetasClient
from src.mcp_tarjetas.models import ResumenTarjeta, TipoTarjeta
from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import VerificadorJwt, VerificadorSinFirma
from src.shared.tokenizacion_cliente import ClienteTokenizacion, TokenizacionNoDisponible


@dataclass(frozen=True)
class RespuestaConsulta:
    resultado: auditoria.Resultado
    tarjetas: list[ResumenTarjeta] = field(default_factory=list)


def consultar_tarjetas(
    *,
    jwt_usuario: str | None,
    tipo: TipoTarjeta | None,
    core: CoreTarjetasClient,
    tokenizador: ClienteTokenizacion,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    # [017] Verificador de identidad inyectable; si no se provee, ruta de prueba (sin firma/HS).
    verificador: VerificadorJwt | None = None,
    timestamp: str,
) -> RespuestaConsulta:
    # 1. Validar contexto de seguridad (FR-006 / INV-T3).
    try:
        contexto = (
            verificador or VerificadorSinFirma(secret=jwt_secret, algoritmo=jwt_algoritmo)
        ).validar(jwt_usuario)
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

    # 3. Tokenizar el PAN de cada tarjeta (lote atómico). Fallo ⇒ error_origen, nunca el PAN en
    #    claro (INV-M5 / FR-026). Sin tarjetas no se tokeniza nada.
    if tarjetas:
        try:
            tokenizados = tokenizador.emitir(
                jwt_usuario=jwt_usuario,
                tipo="tarjeta",
                valores=[t.numero_tarjeta for t in tarjetas],
            )
        except TokenizacionNoDisponible:
            auditoria.registrar(
                contexto=contexto,
                operacion="consultar_tarjetas",
                resultado="error_origen",
                num_items=0,
                timestamp=timestamp,
            )
            return RespuestaConsulta(resultado="error_origen")
    else:
        tokenizados = []

    # 4. Construir la vista expuesta con id_ref + masked (SEC-003 cerrada; flags tri-estado).
    resumenes = [
        ResumenTarjeta.desde_tarjeta(t, id_ref=tok.id_ref, masked=tok.mostrar)
        for t, tok in zip(tarjetas, tokenizados)
    ]
    resultado: auditoria.Resultado = "ok" if resumenes else "sin_tarjetas"

    # 5. Auditar en todos los caminos, sin PII (INV-MT5).
    auditoria.registrar(
        contexto=contexto,
        operacion="consultar_tarjetas",
        resultado=resultado,
        num_items=len(resumenes),
        timestamp=timestamp,
    )

    # 6. Devolver.
    return RespuestaConsulta(resultado=resultado, tarjetas=resumenes)
