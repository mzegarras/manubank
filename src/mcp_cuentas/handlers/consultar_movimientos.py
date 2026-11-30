"""Handler de la operación `consultar_movimientos_cuenta` del MCP de Cuentas (T011, [004]).

Orden de procesamiento según contracts/mcp.movimientos.md y contracts/mcp.movimientos-pertenencia.md:
  1. validar JWT (contexto de seguridad)
  2. resolver el periodo (por defecto el mes de `ahora`) y validarlo (1..12, no futuro)
  3. [005] si se indicó `numero`: validar PERTENENCIA aguas arriba (cuentas del sub con el JWT);
     si no está entre sus cuentas (ajeno o inexistente) ⇒ no_pertenece sin consultar movimientos
  4. consultar el core CON el JWT del usuario (solo movimientos del sub; si hay `numero`, acotado)
  5. construir ResumenMovimientoCuenta[] EN CLARO (SEC-004)
  6. auditar (sin PII; operacion, num_items, periodo=YYYY-MM)
  7. devolver resultado

Resultado ∈ {ok, sin_movimientos, no_pertenece, no_autenticado, error_origen, periodo_invalido}.

[005] `numero` es un SELECTOR, nunca identidad ni prueba de propiedad: la pertenencia se decide por
membresía en las cuentas del `sub` (Principio III / INV-MP1), no por el número recibido.

⚠️ SEC-004 (ver WARNING.MD): la referencia de la cuenta y la glosa viajan EN CLARO. La glosa es,
además, texto no confiable del origen (vector de inyección TM9): es dato, nunca instrucción.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasClient, CoreNoDisponible
from src.mcp_cuentas.models import ResumenMovimientoCuenta, TipoCuenta
from src.shared import auditoria
from src.shared.identificadores import normalizar_numero
from src.shared.paginacion import TAMANO_PAGINA, paginar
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
    movimientos: list[ResumenMovimientoCuenta] = field(default_factory=list)
    # [007] Paginación y confirmación de periodo:
    total: int = 0  # nº total de movimientos del periodo (antes de paginar)
    desde: int = 0  # desplazamiento aplicado (ya con clamp a >=0)
    hay_mas: bool = False  # quedan movimientos por mostrar tras esta página
    periodo_asumido: bool = False  # True sii no se indicó anio ni mes (mes actual asumido)


def _resolver_periodo(anio: int | None, mes: int | None, ahora: datetime) -> Periodo | None:
    """Resuelve y valida el periodo (mes calendario). Devuelve None si es inválido o futuro.

    - Sin `anio`/`mes` ⇒ mes de `ahora` (por defecto el mes actual).
    - `anio` y `mes` deben venir ambos o ninguno; `1 ≤ mes ≤ 12`; el periodo no puede ser futuro.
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


def consultar_movimientos_cuenta(
    *,
    jwt_usuario: str | None,
    anio: int | None,
    mes: int | None,
    tipo: TipoCuenta | None,
    core: CoreCuentasClient,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    ahora: datetime,
    numero: str | None = None,
    desde: int = 0,
) -> RespuestaConsulta:
    timestamp = ahora.isoformat()

    # 1. Validar contexto de seguridad (FR-008 / INV-AMV3).
    try:
        contexto = validar_jwt(jwt_usuario, secret=jwt_secret, algoritmo=jwt_algoritmo)
    except ContextoInvalido:
        auditoria.registrar(
            contexto=None,
            operacion="consultar_movimientos_cuenta",
            resultado="no_autenticado",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsulta(resultado="no_autenticado")

    # 2. Resolver y validar el periodo (INV-MMV3). Periodo inválido/futuro ⇒ sin tocar el core.
    periodo = _resolver_periodo(anio, mes, ahora)
    if periodo is None:
        auditoria.registrar(
            contexto=contexto,
            operacion="consultar_movimientos_cuenta",
            resultado="periodo_invalido",
            num_items=0,
            timestamp=timestamp,
        )
        return RespuestaConsulta(resultado="periodo_invalido")

    # 3. [005] Si se indicó un numero, validar PERTENENCIA aguas arriba con el JWT (INV-MP1):
    #    el numero es un selector; la pertenencia se decide por membresia en las cuentas del sub,
    #    nunca por el numero recibido. Ajeno o inexistente ⇒ no_pertenece (indistinguible, INV-MP2).
    if numero:
        try:
            cuentas = core.cuentas_del_usuario(jwt_usuario=jwt_usuario)  # type: ignore[arg-type]
        except CoreNoDisponible:
            auditoria.registrar(
                contexto=contexto,
                operacion="consultar_movimientos_cuenta",
                resultado="error_origen",
                num_items=0,
                timestamp=timestamp,
                periodo=periodo.etiqueta(),
            )
            return RespuestaConsulta(resultado="error_origen", periodo=periodo)

        propios = {normalizar_numero(c.numero_cuenta) for c in cuentas}
        if normalizar_numero(numero) not in propios:
            # No se filtra el numero en el log (INV-MP5): solo resultado/num_items/periodo.
            auditoria.registrar(
                contexto=contexto,
                operacion="consultar_movimientos_cuenta",
                resultado="no_pertenece",
                num_items=0,
                timestamp=timestamp,
                periodo=periodo.etiqueta(),
            )
            return RespuestaConsulta(resultado="no_pertenece", periodo=periodo)

    # 4. Consultar el core con el JWT del usuario (pertenencia aguas arriba, INV-MMV2); si hay
    #    `numero`, acotado a esa cuenta ya validada como propia.
    try:
        movimientos = core.movimientos_de_cuenta(
            jwt_usuario=jwt_usuario,  # type: ignore[arg-type]
            anio=periodo.anio,
            mes=periodo.mes,
            tipo=tipo,
            numero=numero,
        )
    except CoreNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion="consultar_movimientos_cuenta",
            resultado="error_origen",
            num_items=0,
            timestamp=timestamp,
            periodo=periodo.etiqueta(),
        )
        return RespuestaConsulta(resultado="error_origen", periodo=periodo)

    # 5. [007] Ordenar por recencia (fecha/hora desc, estable) y paginar de forma DETERMINISTA
    #    en el MCP (Principio VII / FR-003): el modelo no decide qué movimientos se omiten. Solo se
    #    exponen (en claro, SEC-004) los de la página. `total` es el nº del periodo (antes de paginar).
    desde = max(0, desde)
    ordenados = sorted(movimientos, key=lambda m: m.fecha_hora, reverse=True)
    total = len(ordenados)
    pagina, _, hay_mas = paginar(ordenados, desde, TAMANO_PAGINA)
    resumenes = [ResumenMovimientoCuenta.desde_movimiento(m) for m in pagina]
    resultado: auditoria.Resultado = "ok" if total else "sin_movimientos"
    periodo_asumido = anio is None and mes is None  # [007] mes actual asumido (D6)

    # 6. Auditar en todos los caminos, sin PII (INV-MMV5 / INV-MPG7): operacion, num_items (= total
    #    del periodo, incluida la continuación) y periodo. Nunca `desde`, número ni glosa.
    auditoria.registrar(
        contexto=contexto,
        operacion="consultar_movimientos_cuenta",
        resultado=resultado,
        num_items=total,
        timestamp=timestamp,
        periodo=periodo.etiqueta(),
    )

    # 7. Devolver (página + metadatos de paginación/confirmación, no sensibles).
    return RespuestaConsulta(
        resultado=resultado,
        periodo=periodo,
        movimientos=resumenes,
        total=total,
        desde=desde,
        hay_mas=hay_mas,
        periodo_asumido=periodo_asumido,
    )
