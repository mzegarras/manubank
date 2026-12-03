"""Handler de la operación `consultar_movimientos_cuenta` del MCP de Cuentas (T011, [004]).

Orden de procesamiento según contracts/mcp.movimientos.md y contracts/mcp.movimientos-pertenencia.md:
  1. validar JWT (contexto de seguridad)
  2. resolver el periodo (por defecto el mes de `ahora`) y validarlo (1..12, no futuro)
  3. [015] EXIGIR `id_ref` (obligatorio): ausente/vacío ⇒ no_pertenece indistinguible, sin tocar el core
  3b. [009] RESOLVER el `id_ref` contra el vault (en el MCP, Principio X) → número real, y validar
     PERTENENCIA aguas arriba (cuentas del sub con el JWT). No resoluble/ajeno ⇒ no_pertenece
     (indistinguible) sin consultar movimientos; caída del vault ⇒ error_origen
  4. consultar el core CON el JWT del usuario, acotado al número resuelto (nunca `numero=None`)
  5. construir ResumenMovimientoCuenta[] EN CLARO (SEC-004)
  6. auditar (sin PII; operacion, num_items, periodo=YYYY-MM; nunca el id_ref ni el número)
  7. devolver resultado

Resultado ∈ {ok, sin_movimientos, no_pertenece, no_autenticado, error_origen, periodo_invalido}.

[015] `id_ref` es OBLIGATORIO: no existe consulta de movimientos sin selector (supersede la opcionalidad
de `009` y el camino "todos los productos" de `005`/`007`). Un `id_ref` ausente/vacío se trata como una
referencia que no resuelve ⇒ `no_pertenece` indistinguible (anti-enumeración, Principio III), sin
estados nuevos.
[009] `id_ref` es un SELECTOR opaco (referencia de una consulta previa), nunca identidad ni prueba de
propiedad: se resuelve en el MCP y la pertenencia se decide por membresía en las cuentas del `sub`
(Principio III). El número resuelto es de uso interno.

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
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import VerificadorJwt, VerificadorSinFirma
from src.shared.tokenizacion_cliente import (
    ClienteTokenizacion,
    ReferenciaNoValida,
    TokenizacionNoDisponible,
)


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
    tokenizador: ClienteTokenizacion,
    jwt_secret: str | None,
    jwt_algoritmo: str,
    # [017] Verificador de identidad inyectable; si no se provee, ruta de prueba (sin firma/HS).
    verificador: VerificadorJwt | None = None,
    ahora: datetime,
    id_ref: str,
    desde: int = 0,
) -> RespuestaConsulta:
    timestamp = ahora.isoformat()

    # 1. Validar contexto de seguridad (FR-008 / INV-AMV3).
    try:
        contexto = (
            verificador or VerificadorSinFirma(secret=jwt_secret, algoritmo=jwt_algoritmo)
        ).validar(jwt_usuario)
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

    # 3. [015] El `id_ref` es OBLIGATORIO: sin selector no hay consulta de movimientos (supersede el
    #    camino "todos" de 005/007/009). Ausente/vacío ⇒ no_pertenece indistinguible, SIN tocar el core
    #    (anti-enumeración; mismo resultado que un id_ref no resoluble, INV-M2).
    if not id_ref:
        auditoria.registrar(
            contexto=contexto,
            operacion="consultar_movimientos_cuenta",
            resultado="no_pertenece",
            num_items=0,
            timestamp=timestamp,
            periodo=periodo.etiqueta(),
        )
        return RespuestaConsulta(resultado="no_pertenece", periodo=periodo)

    # 3b. [009] RESOLVER el id_ref en el MCP contra el vault (Principio X) → número real (uso interno),
    #    y validar PERTENENCIA aguas arriba. No resoluble (inexistente/ajeno/otro tipo/expirado) ⇒
    #    no_pertenece indistinguible (INV-M5); caída del vault ⇒ error_origen (INV-M6).
    try:
        numero = tokenizador.resolver(jwt_usuario=jwt_usuario, tipo="cuenta", id_refs=[id_ref])[0]
    except ReferenciaNoValida:
        # No se filtra el id_ref en el log (INV-M9): solo resultado/num_items/periodo.
        auditoria.registrar(
            contexto=contexto,
            operacion="consultar_movimientos_cuenta",
            resultado="no_pertenece",
            num_items=0,
            timestamp=timestamp,
            periodo=periodo.etiqueta(),
        )
        return RespuestaConsulta(resultado="no_pertenece", periodo=periodo)
    except TokenizacionNoDisponible:
        auditoria.registrar(
            contexto=contexto,
            operacion="consultar_movimientos_cuenta",
            resultado="error_origen",
            num_items=0,
            timestamp=timestamp,
            periodo=periodo.etiqueta(),
        )
        return RespuestaConsulta(resultado="error_origen", periodo=periodo)

    # 3c. Pertenencia defensiva (INV-M7): el número resuelto debe estar entre las cuentas del sub.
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
        auditoria.registrar(
            contexto=contexto,
            operacion="consultar_movimientos_cuenta",
            resultado="no_pertenece",
            num_items=0,
            timestamp=timestamp,
            periodo=periodo.etiqueta(),
        )
        return RespuestaConsulta(resultado="no_pertenece", periodo=periodo)

    # 4. Consultar el core con el JWT del usuario (pertenencia aguas arriba, INV-MMV2), acotado al
    #    número resuelto ya validado como propio.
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
