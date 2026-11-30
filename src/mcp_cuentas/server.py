"""Servidor MCP de Cuentas (T016).

Publica la operación `consultar_cuentas` en el MCP Gateway. Exige token de aplicación
+ JWT de usuario; el contexto de seguridad viaja en tokens firmados, nunca en el body.

En esta iteración el JWT de usuario se recibe como argumento de la tool desde el
Gateway (que lo propaga desde el contexto firmado de la conversación). La resolución de
datos sensibles ocurre aquí dentro; el agente solo recibe el ResumenCuenta.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

from mcp.server.mcpserver import MCPServer

from src.mcp_cuentas.clients.core_cuentas import CoreCuentasFake, CoreCuentasHttp
from src.mcp_cuentas.handlers.consultar_cuentas import consultar_cuentas
from src.mcp_cuentas.handlers.consultar_movimientos import consultar_movimientos_cuenta
from src.mcp_cuentas.models import TipoCuenta
from src.shared.config import cargar_config
from src.shared.tokenizacion_cliente import TokenizacionHttp

_config = cargar_config()
_core = CoreCuentasFake() if _config.core_fake else CoreCuentasHttp(_config.core_cuentas_url)


def _construir_tokenizador():
    # [008] En entorno de prueba usa el vault en memoria; en real, el servicio HTTP interno.
    if _config.tokenizacion_fake:
        from src.tokenizacion.cliente_fake import TokenizacionFake

        return TokenizacionFake(
            token_ttl=_config.token_ttl_segundos,
            conv_ttl=_config.conversacion_ttl_segundos,
            conv_ttl_abs=_config.conversacion_ttl_abs_segundos,
        )
    return TokenizacionHttp(_config.tokenizacion_url, app_token=_config.tokenizacion_app_token)


_tokenizador = _construir_tokenizador()

mcp = MCPServer("mcp-cuentas")


class OrigenNoDisponibleError(Exception):
    """[011] D-ERR: fallo de origen (vault/core) señalado a nivel de protocolo MCP.

    Al propagarse como `isError`, el gateway marca el span de la herramienta con estado de error
    (FR-011/SC-007) y el agente lo mapea a `error_origen` (INV-A9). Mensaje genérico, sin PII.
    """


def _señalar_error_origen(resultado: str) -> None:
    """Convierte el estado `error_origen` en un error de protocolo (span en error). El resto de
    estados —incluidos los de negocio como `sin_cuentas`/`no_pertenece`— se devuelven normalmente.
    """
    if resultado == "error_origen":
        raise OrigenNoDisponibleError("origen no disponible")


@mcp.tool()
def consultar_cuentas_tool(jwt_usuario: str, tipo: str | None = None) -> dict:
    """Devuelve las cuentas del cliente autenticado (resumen con id_ref + número enmascarado, [008]).

    `jwt_usuario`: JWT firmado propagado por el Gateway (sub/azp/conversacionId).
    `tipo`: filtro opcional 'ahorros' | 'corriente'.
    """
    tipo_enum = TipoCuenta(tipo) if tipo else None
    respuesta = consultar_cuentas(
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
        "cuentas": [c.model_dump(mode="json") for c in respuesta.cuentas],
    }
    _señalar_error_origen(respuesta.resultado)  # [011] D-ERR
    return salida


@mcp.tool()
def consultar_movimientos_cuenta_tool(
    jwt_usuario: str,
    anio: int | None = None,
    mes: int | None = None,
    tipo: str | None = None,
    id_ref: str | None = None,
    desde: int = 0,
) -> dict:
    """Devuelve los movimientos de las cuentas del cliente en un mes (en claro por SEC-004).

    Por cada movimiento: fecha, hora, glosa, moneda, importe (cargo/abono con signo) y saldo
    resultante. Por defecto el mes actual; `anio`/`mes` seleccionan un mes previo.

    `jwt_usuario`: JWT firmado propagado por el Gateway (sub/azp/conversacionId).
    `tipo`: filtro opcional 'ahorros' | 'corriente'.
    `id_ref`: referencia opaca de una cuenta ([009]); si se indica, el MCP la resuelve contra el
    servicio de tokenización, valida la pertenencia y acota a esa cuenta (no resoluble/ajena ⇒
    `no_pertenece`). Es un selector, no identidad.
    `desde`: desplazamiento de paginación ([007]); se devuelven hasta 10 (los más recientes) desde
    esa posición. `total`/`hay_mas` indican el nº del periodo y si quedan más; `periodo_asumido`
    indica que se asumió el mes actual (no se indicó periodo).
    """
    tipo_enum = TipoCuenta(tipo) if tipo else None
    respuesta = consultar_movimientos_cuenta(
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
