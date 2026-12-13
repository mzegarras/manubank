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
from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from src.mcp_tarjetas.clients.core_tarjetas import CoreTarjetasHttp
from src.mcp_tarjetas.handlers.consultar_movimientos import consultar_movimientos_tarjeta
from src.mcp_tarjetas.handlers.consultar_tarjetas import consultar_tarjetas
from src.mcp_tarjetas.models import TipoTarjeta
from src.shared import auditoria
from src.shared.config import cargar_config
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.credencial_entrante import bearer_entrante
from src.shared.seguridad.verificacion import validar_credencial, verificador_desde_config
from src.shared.tokenizacion_cliente import TokenizacionHttp

_config = cargar_config()


def _construir_core():
    # [031] Core de tarjetas REAL por HTTP SIEMPRE: el doble en memoria (`CoreTarjetasFake`) quedó
    # confinado a pruebas y NO se instancia en el camino del producto (FR-018 / research D6); por eso
    # aquí no hay rama `if _config.core_fake`. En modo real el MCP eleva el transporte a OBO: canjea el
    # token entrante por uno `aud=manubank-core-tarjetas` con el scope de la capacidad (act=gateway→mcp),
    # igual que el canje MCP→vault de [018]. Gated por `MANUBANK_CORE_OBO` (default off): en el demo el
    # tramo corre relajado (reenvía el JWT de usuario, que el core verifica por firma) salvo que se active.
    delegado = None
    _core_obo = os.getenv("MANUBANK_CORE_OBO", "false").lower() in ("1", "true", "yes")
    if _core_obo and _config.token_exchange_url_efectiva and _config.oidc_client_id:
        from src.shared.seguridad.token_exchange import TokenExchangeHttp

        delegado = TokenExchangeHttp(
            token_exchange_url=_config.token_exchange_url_efectiva,
            client_id=_config.oidc_client_id,
            client_secret=_config.oidc_client_secret,
        )
    return CoreTarjetasHttp(
        _config.core_tarjetas_url, delegado=delegado, core_audiencia="manubank-core-tarjetas"
    )


_core = _construir_core()


def _construir_tokenizador():
    # [008] Vault en memoria en prueba; servicio HTTP interno en real.
    if _config.tokenizacion_fake:
        from src.tokenizacion.cliente_fake import TokenizacionFake

        return TokenizacionFake(
            token_ttl=_config.token_ttl_segundos,
            conv_ttl=_config.conversacion_ttl_segundos,
            conv_ttl_abs=_config.conversacion_ttl_abs_segundos,
        )
    # [018] US3: canje encadenado MCP→vault (act=gateway→mcp). Gated por config (modo real); en
    # prueba, delegado None ⇒ app-token estático (sin cambio).
    delegado = None
    if _config.token_exchange_url_efectiva and _config.oidc_client_id:
        from src.shared.seguridad.token_exchange import TokenExchangeHttp

        delegado = TokenExchangeHttp(
            token_exchange_url=_config.token_exchange_url_efectiva,
            client_id=_config.oidc_client_id,
            client_secret=_config.oidc_client_secret,
        )
    return TokenizacionHttp(
        _config.tokenizacion_url,
        app_token=_config.tokenizacion_app_token,
        delegado=delegado,
        vault_audiencia="manubank-vault",
    )


_tokenizador = _construir_tokenizador()


# [017] Verificador de identidad (JWKS/OIDC o ruta de prueba). Construcción PEREZOSA: no se crea en
# la importación del módulo para no disparar el guardia fail-closed durante la introspección de
# `tools/list` en evals; se materializa en la primera invocación real y en el arranque (__main__).
_verificador_cache = None


def _obtener_verificador():
    global _verificador_cache
    if _verificador_cache is None:
        _verificador_cache = verificador_desde_config(_config)
    return _verificador_cache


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


def _verificar_acceso(
    jwt_usuario: str, *, operacion: str, scope: str, ctx: Context | None = None
) -> str | None:
    """[018] US1: verificación resource-server (`aud`=este MCP + `scope`) del token delegado ANTES
    de la lógica (INV-M1..M3). Gated por config: sin `app_token_audience` (modo prueba sin OBO) no
    se exige. La credencial es el token delegado del gateway en `Authorization` (canje OBO), leído
    del `Context` (`ctx.headers`), NO el `jwt_usuario`; sin `ctx`/cabecera cae al `jwt_usuario`.
    Devuelve `"no_autenticado"` si rechaza (y audita sin PII), o `None` si procede.
    """
    aud = _config.app_token_audience
    if aud is None:
        return None
    credencial = bearer_entrante(ctx.headers if ctx else None) or jwt_usuario
    try:
        validar_credencial(
            credencial, verificador=_obtener_verificador(), audiencia=aud, scope=scope
        )
        return None
    except ContextoInvalido:
        auditoria.registrar(
            contexto=None,
            operacion=operacion,
            resultado="no_autenticado",
            num_items=0,
            timestamp=datetime.now(UTC).isoformat(),
            capacidad=scope,
        )
        return "no_autenticado"


def _credencial_core(jwt_usuario: str, ctx: Context | None) -> str:
    """[031/OBO] Token a reenviar/canjear hacia el core: el token DELEGADO entrante (el que el
    gateway adjuntó en `Authorization` tras el canje agente→MCP), NO el `jwt_usuario` crudo. Motivo:
    el canje encadenado MCP→core (`TokenExchangeHttp`) exige que el cliente `mcp-tarjetas` esté en el
    `aud` del subject token; el JWT de usuario crudo tiene `aud=manubank-gateway` (sin este cliente)
    ⇒ Keycloak responde 403 "Client is not within the token audience". El token delegado SÍ lo
    incluye y preserva `sub`/`conversacionId`. Sin OBO (offline/prueba, sin cabecera) cae al
    `jwt_usuario`, sin cambio de comportamiento."""
    return bearer_entrante(ctx.headers if ctx else None) or jwt_usuario


# [012] jwt_usuario: JWT firmado propagado por el Gateway; no se documenta en el docstring y el agente
# lo excluye del schema visible (Principio IV).
@mcp.tool()
def consultar_tarjetas_tool(
    jwt_usuario: str,
    tipo: Annotated[
        str | None, Field(description="Filtro opcional por tipo de tarjeta: 'credito' o 'debito'.")
    ] = None,
    ctx: Context = None,  # [018] inyectado por el SDK; excluido del schema (no lo ve el LLM)
) -> dict:
    """Consulta las tarjetas del cliente autenticado (del contexto seguro de la conversación, nunca de
    un identificador escrito por el usuario). Úsala cuando el cliente pida ver sus tarjetas o pregunte
    por esos permisos; no la uses para cuentas ni movimientos.

    Devuelve `{estado, mensaje, datos}`: `datos.tarjetas` lista, por tarjeta, tipo, marca, moneda, estado,
    una referencia opaca (`id_ref`), el número enmascarado (`masked`, p. ej. '**** ***** ***** 1234') y,
    para las compras por internet y en el extranjero, su estado ya resuelto como 'habilitada',
    'deshabilitada' o 'no disponible' (no informado). Para referirte a una tarjeta ante el cliente usa el
    número enmascarado. `estado` puede ser: `ok`, `sin_tarjetas`, `no_autenticado` o `error_origen`. Es
    solo lectura: no activa ni desactiva nada.
    """
    if _verificar_acceso(
        jwt_usuario, operacion="consultar_tarjetas", scope="tarjetas:leer", ctx=ctx
    ):
        return {"resultado": "no_autenticado", "tarjetas": []}
    tipo_enum = TipoTarjeta(tipo) if tipo else None
    respuesta = consultar_tarjetas(
        jwt_usuario=_credencial_core(jwt_usuario, ctx),
        tipo=tipo_enum,
        core=_core,
        tokenizador=_tokenizador,
        jwt_secret=_config.jwt_secret,
        jwt_algoritmo=_config.jwt_algoritmo,
        verificador=_obtener_verificador(),
        timestamp=datetime.now(UTC).isoformat(),
    )
    salida = {
        "resultado": respuesta.resultado,
        "tarjetas": [t.model_dump(mode="json") for t in respuesta.tarjetas],
    }
    _señalar_error_origen(respuesta.resultado)  # [011] D-ERR
    return salida


# [012] jwt_usuario: JWT firmado propagado por el Gateway; no se documenta en el docstring y el agente
# lo excluye del schema visible (Principio IV).  SEC-004: la salida de movimientos sigue en claro.
@mcp.tool()
def consultar_movimientos_tarjeta_tool(
    jwt_usuario: str,
    id_ref: Annotated[
        str,
        Field(
            description=(
                "Referencia de la tarjeta a consultar: el `id_ref` que devolvió una consulta previa de "
                "tarjetas (p. ej. 'card_...'). OBLIGATORIO: no se consultan movimientos sin señalar una "
                "tarjeta concreta que ya listaste. Para preguntas sobre varias tarjetas (p. ej. "
                "duplicados o un resumen), consulta cada tarjeta por separado con su `id_ref`. No "
                "inventes ni construyas referencias: usa tal cual el `id_ref` que recibiste."
            )
        ),
    ],
    anio: Annotated[
        int | None,
        Field(description="Año del periodo (p. ej. 2026). Si se indica, indica también 'mes'."),
    ] = None,
    mes: Annotated[
        int | None,
        Field(
            description="Mes del periodo, 1-12. Si se omite junto con 'anio', se usa el mes actual."
        ),
    ] = None,
    tipo: Annotated[
        str | None, Field(description="Filtro opcional por tipo de tarjeta: 'credito' o 'debito'.")
    ] = None,
    desde: Annotated[
        int,
        Field(
            description=(
                "Desplazamiento de paginación: nº de movimientos ya mostrados de este mismo periodo. "
                "Déjalo en 0 en la primera consulta. Para ver el resto cuando `datos.hay_mas` es "
                "verdadero, vuelve a llamar con 'desde' igual a cuántos llevas mostrados (p. ej. 10, "
                "luego 20). No es identidad ni prueba de propiedad; no lo inventes."
            )
        ),
    ] = 0,
    ctx: Context = None,  # [018] inyectado por el SDK; excluido del schema (no lo ve el LLM)
) -> dict:
    """Consulta los movimientos de UNA tarjeta del cliente autenticado en un mes. Requiere el `id_ref`
    de la tarjeta (de una consulta previa de tarjetas); no devuelve todas las tarjetas a la vez. Para
    preguntas sobre varias tarjetas (duplicados, resumen de gastos), consúltalas una a una con su
    `id_ref`. Por defecto el mes actual; para un mes previo indica 'anio' (p. ej. 2026) y 'mes' (1-12)
    juntos; no consultes meses futuros. Úsala para movimientos/consumos/actividad de tarjeta; para
    cuentas usa la herramienta de movimientos de cuenta.

    Devuelve `{estado, mensaje, datos}`: `datos.movimientos` lista, por movimiento, `id_movimiento`
    (referencia no sensible del movimiento; úsala si el cliente quiere reclamar ese movimiento), fecha,
    hora, glosa, moneda, importe (negativo = cargo, positivo = abono) y saldo resultante, y
    `datos.periodo` el mes consultado. `estado` puede ser: `ok`, `sin_movimientos`, `periodo_invalido` (mes futuro o inválido),
    `no_pertenece` (la tarjeta referida no es del cliente o la referencia ya no es válida),
    `no_autenticado` o `error_origen`. Si el estado es `no_pertenece`, la referencia pudo caducar: vuelve
    a consultar las tarjetas para obtener una fresca. Devuelve como máximo los 10 movimientos más recientes
    del periodo; `datos.total` es el total y `datos.hay_mas` indica si quedan más. Si `datos.hay_mas` es
    verdadero, ofrece al cliente ver el resto y, cuando lo acepte, vuelve a llamar con 'desde' igual a
    cuántos ya mostraste; no reordenes ni descartes movimientos por tu cuenta. Si `datos.periodo_asumido`
    es verdadero (el cliente no indicó mes), confirma en tu respuesta el mes y año de `datos.periodo`. Es
    solo lectura.
    """
    if _verificar_acceso(
        jwt_usuario,
        operacion="consultar_movimientos_tarjeta",
        scope="tarjetas:movimientos:leer",
        ctx=ctx,
    ):
        return {
            "resultado": "no_autenticado",
            "periodo": None,
            "movimientos": [],
            "total": 0,
            "hay_mas": False,
            "periodo_asumido": False,
        }
    tipo_enum = TipoTarjeta(tipo) if tipo else None
    respuesta = consultar_movimientos_tarjeta(
        jwt_usuario=_credencial_core(jwt_usuario, ctx),
        anio=anio,
        mes=mes,
        tipo=tipo_enum,
        core=_core,
        tokenizador=_tokenizador,
        jwt_secret=_config.jwt_secret,
        jwt_algoritmo=_config.jwt_algoritmo,
        verificador=_obtener_verificador(),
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
    # [017] Fail-closed de arranque (D3/FR-011a): si no hay verificación configurada fuera de modo
    # prueba, _obtener_verificador() lanza ConfiguracionInsegura y el servicio NO arranca.
    _obtener_verificador()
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
