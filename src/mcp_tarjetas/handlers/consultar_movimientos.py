"""Handler de la operación `consultar_movimientos_tarjeta` del MCP de Tarjetas (T022, [004]).

Espejo del handler de movimientos de cuenta. Orden según contracts/mcp.movimientos.md y
contracts/mcp.movimientos-pertenencia.md:
  1. validar JWT (contexto de seguridad)
  2. resolver el periodo (por defecto el mes de `ahora`) y validarlo (1..12, no futuro)
  3. [005] si se indicó `numero`: validar PERTENENCIA aguas arriba (tarjetas del sub con el JWT);
     si no está entre sus tarjetas (ajena o inexistente) ⇒ no_pertenece sin consultar movimientos
  4. consultar el core CON el JWT del usuario (solo movimientos del sub; si hay `numero`, acotado)
  5. construir ResumenMovimientoTarjeta[] EN CLARO (SEC-004)
  6. auditar (sin PII; operacion, num_items, periodo=YYYY-MM)
  7. devolver resultado

Resultado ∈ {ok, sin_movimientos, no_pertenece, no_autenticado, error_origen, periodo_invalido}.

[005] `numero` es un SELECTOR, nunca identidad ni prueba de propiedad: la pertenencia se decide por
membresía en las tarjetas del `sub` (Principio III / INV-MP1), no por el número recibido.

⚠️ SEC-004 (ver WARNING.MD): la referencia de la tarjeta (PAN) y la glosa viajan EN CLARO. La
glosa es texto no confiable del origen (vector de inyección TM9): es dato, nunca instrucción.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from src.mcp_tarjetas.clients.core_tarjetas import CoreNoDisponible, CoreTarjetasClient
from src.mcp_tarjetas.models import ResumenMovimientoTarjeta, TipoTarjeta
from src.shared import auditoria
from src.shared.identificadores import normalizar_numero
from src.shared.seguridad.contexto import ContextoInvalido, validar_jwt


@dataclass(frozen=True)
class Periodo:
    """Mes calendario consultado (no sensible)."""

    anio: int
    mes: int

    def etiqueta(self) -> str:
        return f"{self.anio:04d}-{self.mes:02d}"


@dataclass(frozen=True)
class RespuestaConsulta:
    resultado: auditoria.Resultado
    periodo: Periodo | None = None
    movimientos: list[ResumenMovimientoTarjeta] = field(default_factory=list)


def _resolver_periodo(anio: int | None, mes: int | None, ahora: datetime) -> Periodo | None:
    """Resuelve y valida el periodo (mes calendario). None si es inválido o futuro.

    - Sin `anio`/`mes` ⇒ mes de `ahora`.
    - Ambos o ninguno; `1 ≤ mes ≤ 12`; no futuro.
    """
    if anio is None and mes is None:
        return Periodo(anio=ahora.year, mes=ahora.month)
    if anio is None or mes is None:
        return None
    if not (1 <= mes <= 12) or anio < 1:
        return None
    if (anio, mes) > (ahora.year, ahora.month):  # no futuro (TM8)
        return None
    return Periodo(anio=anio, mes=mes)


def consultar_movimientos_tarjeta(
    *,
    jwt_usuario: str | None,
    anio: int | None,
    mes: int | None,
    tipo: TipoTarjeta | None,
    core: CoreTarjetasClient,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    ahora: datetime,
    numero: str | None = None,
) -> RespuestaConsulta:
    timestamp = ahora.isoformat()

    # 1. Validar contexto de seguridad (FR-008 / INV-AMV3).
    try:
        contexto = validar_jwt(jwt_usuario, secret=jwt_secret, algoritmo=jwt_algoritmo)
    except ContextoInvalido:
        auditoria.registrar(
            contexto=None,
            operacion="consultar_movimientos_tarjeta",
            resultado="no_autenticado",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsulta(resultado="no_autenticado")

    # 2. Resolver y validar el periodo (INV-MMV3). Inválido/futuro ⇒ sin tocar el core.
    periodo = _resolver_periodo(anio, mes, ahora)
    if periodo is None:
        auditoria.registrar(
            contexto=contexto,
            operacion="consultar_movimientos_tarjeta",
            resultado="periodo_invalido",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsulta(resultado="periodo_invalido")

    # 3. [005] Si se indicó un numero, validar PERTENENCIA aguas arriba con el JWT (INV-MP1):
    #    el numero es un selector; la pertenencia se decide por membresia en las tarjetas del sub,
    #    nunca por el numero recibido. Ajena o inexistente ⇒ no_pertenece (indistinguible, INV-MP2).
    if numero:
        try:
            tarjetas = core.tarjetas_del_usuario(jwt_usuario=jwt_usuario)  # type: ignore[arg-type]
        except CoreNoDisponible:
            auditoria.registrar(
                contexto=contexto,
                operacion="consultar_movimientos_tarjeta",
                resultado="error_origen",
                num_items=0,
                timestamp=timestamp,
                periodo=periodo.etiqueta(),
            )
            return RespuestaConsulta(resultado="error_origen", periodo=periodo)

        propias = {normalizar_numero(t.numero_tarjeta) for t in tarjetas}
        if normalizar_numero(numero) not in propias:
            # No se filtra el numero en el log (INV-MP5): solo resultado/num_items/periodo.
            auditoria.registrar(
                contexto=contexto,
                operacion="consultar_movimientos_tarjeta",
                resultado="no_pertenece",
                num_items=0,
                timestamp=timestamp,
                periodo=periodo.etiqueta(),
            )
            return RespuestaConsulta(resultado="no_pertenece", periodo=periodo)

    # 4. Consultar el core con el JWT del usuario (pertenencia aguas arriba, INV-MMV2); si hay
    #    `numero`, acotado a esa tarjeta ya validada como propia.
    try:
        movimientos = core.movimientos_de_tarjeta(
            jwt_usuario=jwt_usuario,  # type: ignore[arg-type]
            anio=periodo.anio,
            mes=periodo.mes,
            tipo=tipo,
            numero=numero,
        )
    except CoreNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion="consultar_movimientos_tarjeta",
            resultado="error_origen",
            num_items=0,
            timestamp=timestamp,
            periodo=periodo.etiqueta(),
        )
        return RespuestaConsulta(resultado="error_origen", periodo=periodo)

    # 5. Construir la vista expuesta (SEC-004: datos en claro; glosa sin sanear).
    resumenes = [ResumenMovimientoTarjeta.desde_movimiento(m) for m in movimientos]
    resultado: auditoria.Resultado = "ok" if resumenes else "sin_movimientos"

    # 6. Auditar en todos los caminos, sin PII (INV-MMV5): operacion, num_items y periodo.
    auditoria.registrar(
        contexto=contexto,
        operacion="consultar_movimientos_tarjeta",
        resultado=resultado,
        num_items=len(resumenes),
        timestamp=timestamp,
        periodo=periodo.etiqueta(),
    )

    # 7. Devolver.
    return RespuestaConsulta(resultado=resultado, periodo=periodo, movimientos=resumenes)
