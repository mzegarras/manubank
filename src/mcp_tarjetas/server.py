"""Servidor MCP de Tarjetas (T014).

Publica la operación `consultar_tarjetas` en el MCP Gateway como SEGUNDO target (junto al
MCP de Cuentas). Exige JWT de usuario; el contexto de seguridad viaja en tokens firmados,
nunca en el body.

En esta iteración el JWT de usuario se recibe como argumento de la tool desde el Gateway
(que lo propaga desde el contexto firmado de la conversación). La resolución de datos
sensibles ocurre aquí dentro; el agente solo recibe el ResumenTarjeta (en claro — SEC-003).
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

from mcp.server.mcpserver import MCPServer

from src.mcp_tarjetas.clients.core_tarjetas import CoreTarjetasFake, CoreTarjetasHttp
from src.mcp_tarjetas.handlers.consultar_movimientos import consultar_movimientos_tarjeta
from src.mcp_tarjetas.handlers.consultar_tarjetas import consultar_tarjetas
from src.mcp_tarjetas.models import TipoTarjeta
from src.shared.config import cargar_config
from src.shared.tokenizacion_cliente import TokenizacionHttp

_config = cargar_config()
_core = CoreTarjetasFake() if _config.core_fake else CoreTarjetasHttp(_config.core_tarjetas_url)


def _construir_tokenizador():
    # [008] Vault en memoria en prueba; servicio HTTP interno en real.
    if _config.tokenizacion_fake:
        from src.tokenizacion.cliente_fake import TokenizacionFake

        return TokenizacionFake(
            token_ttl=_config.token_ttl_segundos,
            conv_ttl=_config.conversacion_ttl_segundos,
            conv_ttl_abs=_config.conversacion_ttl_abs_segundos,
        )
    return TokenizacionHttp(_config.tokenizacion_url, app_token=_config.tokenizacion_app_token)


_tokenizador = _construir_tokenizador()

mcp = MCPServer("mcp-tarjetas")


class OrigenNoDisponibleError(Exception):
    """[011] D-ERR: fallo de origen (vault/core) señalado a nivel de protocolo MCP.

    Al propagarse como `isError`, el gateway marca el span de la herramienta con estado de error
    (FR-011/SC-007) y el agente lo mapea a `error_origen` (INV-A9). Mensaje genérico, sin PII.
    """


def _señalar_error_origen(resultado: str) -> None:
    """Convierte el estado `error_origen` en un error de protocolo (span en error). El resto de
    estados —incluidos los de negocio como `sin_tarjetas`/`no_pertenece`— se devuelven normalmente.
    """
    if resultado == "error_origen":
        raise OrigenNoDisponibleError("origen no disponible")


@mcp.tool()
def consultar_tarjetas_tool(jwt_usuario: str, tipo: str | None = None) -> dict:
    """Devuelve las tarjetas del cliente autenticado (resumen con id_ref + PAN enmascarado, [008]).

    Incluye, por tarjeta, el estado de los flags de compras por internet y en el extranjero
    (tri-estado: true/false/null).

    `jwt_usuario`: JWT firmado propagado por el Gateway (sub/azp/conversacionId).
    `tipo`: filtro opcional 'credito' | 'debito'.
    """
    tipo_enum = TipoTarjeta(tipo) if tipo else None
    respuesta = consultar_tarjetas(
        jwt_usuario=jwt_usuario,
        tipo=tipo_enum,
        core=_core,
        tokenizador=_tokenizador,
        jwt_secret=_config.jwt_secret,
        jwt_algoritmo=_config.jwt_algoritmo,
        timestamp=datetime.now(UTC).isoformat(),
    )
    salida = {
        "resultado": respuesta.resultado,
        "tarjetas": [t.model_dump(mode="json") for t in respuesta.tarjetas],
    }
    _señalar_error_origen(respuesta.resultado)  # [011] D-ERR
    return salida


@mcp.tool()
def consultar_movimientos_tarjeta_tool(
    jwt_usuario: str,
    anio: int | None = None,
    mes: int | None = None,
    tipo: str | None = None,
    id_ref: str | None = None,
    desde: int = 0,
) -> dict:
    """Devuelve los movimientos de las tarjetas del cliente en un mes (en claro por SEC-004).

    Por cada movimiento: fecha, hora, glosa, moneda, importe (cargo/abono con signo) y saldo
    resultante. Por defecto el mes actual; `anio`/`mes` seleccionan un mes previo.

    `jwt_usuario`: JWT firmado propagado por el Gateway (sub/azp/conversacionId).
    `tipo`: filtro opcional 'credito' | 'debito'.
    `id_ref`: referencia opaca de una tarjeta ([009]); si se indica, el MCP la resuelve contra el
    servicio de tokenización, valida la pertenencia y acota a esa tarjeta (no resoluble/ajena ⇒
    `no_pertenece`). Es un selector, no identidad.
    `desde`: desplazamiento de paginación ([007]); se devuelven hasta 10 (los más recientes) desde
    esa posición. `total`/`hay_mas` indican el nº del periodo y si quedan más; `periodo_asumido`
    indica que se asumió el mes actual (no se indicó periodo).
    """
    tipo_enum = TipoTarjeta(tipo) if tipo else None
    respuesta = consultar_movimientos_tarjeta(
        jwt_usuario=jwt_usuario,
        anio=anio,
        mes=mes,
        tipo=tipo_enum,
        core=_core,
        tokenizador=_tokenizador,
        jwt_secret=_config.jwt_secret,
        jwt_algoritmo=_config.jwt_algoritmo,
        ahora=datetime.now(UTC),
        id_ref=id_ref,
        desde=desde,
    )
    salida = {
        "resultado": respuesta.resultado,
        "periodo": (
            {"anio": respuesta.periodo.anio, "mes": respuesta.periodo.mes}
            if respuesta.periodo
            else None
        ),
        "movimientos": [m.model_dump(mode="json") for m in respuesta.movimientos],
        "total": respuesta.total,
        "hay_mas": respuesta.hay_mas,
        "periodo_asumido": respuesta.periodo_asumido,
    }
    _señalar_error_origen(respuesta.resultado)  # [011] D-ERR
    return salida


if __name__ == "__main__":
    # Transporte configurable: 'stdio' para local/Gateway por stdio; 'streamable-http'
    # para correr como servicio en Docker. Host 0.0.0.0 para ser alcanzable entre contenedores.
    transporte = os.getenv("MANUBANK_MCP_TRANSPORT", "stdio")
    if transporte == "streamable-http":
        mcp.run(
            transport="streamable-http",
            host=os.getenv("MANUBANK_MCP_HOST", "0.0.0.0"),
            port=int(os.getenv("MANUBANK_MCP_PORT", "8000")),
        )
    else:
        mcp.run()
