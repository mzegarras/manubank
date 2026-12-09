"""Forma única de resultado autodescriptivo `{estado, mensaje, datos}` (Principio III, [006]).

Transversal y reutilizable por cualquier tool del agente. Convierte el dict interno del MCP
(`{resultado, <carga>}`) en la forma que ve el LLM:

- `estado`: el código de situación (el mismo `resultado` del MCP).
- `mensaje`: frase en español que DESCRIBE el hecho; no dicta la respuesta al cliente y NUNCA
  contiene detalles técnicos del origen (para `error_origen` es genérico).
- `datos`: los campos mostrables al cliente (todo lo que no es el código de estado).

La transformación vive en el **límite de la tool del agente** (la tool que invoca el LLM), no en
el MCP: el MCP es un servicio interno y conserva su formato de cable. [006]

Principio VII: la normalización determinista de los flags de tarjeta (`bool | None` →
`habilitada | deshabilitada | no disponible`) se resuelve aquí, no en el modelo.
"""

from __future__ import annotations

from typing import Any

# Mensajes fijos por capacidad y estado (deterministas; describen el hecho, no dictan la respuesta).
_GENERICO_NO_AUTENTICADO = "No hay una sesión válida del cliente."
_GENERICO_ERROR = "No fue posible obtener la información en este momento."

MENSAJES: dict[str, dict[str, str]] = {
    "cuentas": {
        "ok": "Se encontraron las cuentas del cliente.",
        "sin_cuentas": "El cliente no tiene cuentas registradas.",
        "no_autenticado": _GENERICO_NO_AUTENTICADO,
        "error_origen": _GENERICO_ERROR,
    },
    "tarjetas": {
        "ok": "Se encontraron las tarjetas del cliente.",
        "sin_tarjetas": "El cliente no tiene tarjetas registradas.",
        "no_autenticado": _GENERICO_NO_AUTENTICADO,
        "error_origen": _GENERICO_ERROR,
    },
    "movimientos": {
        "ok": "Se encontraron los movimientos del periodo.",
        "sin_movimientos": "No hay movimientos en el periodo indicado.",
        "periodo_invalido": "El periodo indicado no es válido o es un mes futuro.",
        # no_pertenece es indistinguible de un producto ajeno/inexistente y, desde [009], también de
        # una referencia (id_ref) que no resuelve o expiró (anti-enumeración). Invita a re-consultar.
        "no_pertenece": (
            "No se encontró ese producto asociado al cliente; vuelve a consultar tus cuentas o "
            "tarjetas y reinténtalo."
        ),
        "no_autenticado": _GENERICO_NO_AUTENTICADO,
        "error_origen": _GENERICO_ERROR,
    },
    # [013] Capacidad de reclamos (preparar/presentar/consultar). `no_pertenece` es indistinguible
    # entre un movimiento/folio inexistente y uno ajeno (anti-enumeración); invita a reintentar.
    "reclamos": {
        "ok": "Se encontraron los reclamos del cliente.",
        "reclamo_creado": "Se registró el reclamo del cliente.",
        "sin_reclamos": "El cliente no tiene reclamos registrados.",
        # [013] La confirmación no es válida/expiró/es ajena: hay que volver a preparar el reclamo.
        "token_invalido": (
            "La confirmación del reclamo no es válida o expiró; vuelve a prepararlo y confírmalo."
        ),
        "no_pertenece": (
            "No se encontró ese movimiento o reclamo asociado al cliente; vuelve a consultar y "
            "reinténtalo."
        ),
        "no_autenticado": _GENERICO_NO_AUTENTICADO,
        "error_origen": _GENERICO_ERROR,
    },
    # [019] Capacidad de pagos (preparar/confirmar). [030] Re-introducida la autorización fuerte por enlace:
    # `requiere_autorizacion` lleva la URL (la consume el cliente, no el LLM); `pago_pendiente` mientras el
    # cliente aprueba. `no_pertenece` es indistinguible (origen/`payment_id` ajeno o inexistente).
    "pagos": {
        "pago_preparado": "Se preparó el pago; falta la confirmación del cliente.",
        "requiere_autorizacion": (
            "El pago requiere autorización del cliente en el navegador antes de ejecutarse."
        ),
        "pago_pendiente": "El pago está a la espera de la autorización del cliente.",
        "pago_realizado": "Se ejecutó el pago.",
        "pago_rechazado": "La autorización no se completó; no se ejecutó. Vuelve a prepararlo.",
        "pago_expirado": "El pago preparado expiró; vuelve a prepararlo.",
        "datos_invalidos": "Los datos del pago no son válidos; revísalos y vuelve a intentarlo.",
        "fondos_insuficientes": "La cuenta no tiene saldo suficiente para este pago.",
        "no_pertenece": (
            "No se encontró ese producto o pago asociado al cliente; vuelve a consultar y reinténtalo."
        ),
        "no_autenticado": _GENERICO_NO_AUTENTICADO,
        "error_origen": _GENERICO_ERROR,
    },
}

# Etiquetas de los flags de tarjeta (Principio VII). None = no informado por el origen.
FLAG_NO_DISPONIBLE = "no disponible"


def normalizar_flag(valor: bool | None) -> str:
    """`True → "habilitada"`, `False → "deshabilitada"`, `None → "no disponible"` (Principio VII)."""
    if valor is True:
        return "habilitada"
    if valor is False:
        return "deshabilitada"
    return FLAG_NO_DISPONIBLE


def _mensaje(capacidad: str, estado: str) -> str:
    tabla = MENSAJES.get(capacidad, {})
    return tabla.get(estado) or _GENERICO_ERROR


def a_resultado(capacidad: str, dict_mcp: dict[str, Any]) -> dict[str, Any]:
    """Envuelve el dict interno del MCP en `{estado, mensaje, datos}`.

    `datos` recoge todas las claves de carga (todo salvo el código `resultado`). Para la capacidad
    `tarjetas`, los flags tri-estado se presentan ya normalizados (Principio VII).
    """
    estado = dict_mcp.get("resultado", "error_origen")
    datos = {k: v for k, v in dict_mcp.items() if k != "resultado"}

    if capacidad == "tarjetas":
        datos["tarjetas"] = [_normalizar_tarjeta(t) for t in datos.get("tarjetas", [])]

    return {"estado": estado, "mensaje": _mensaje(capacidad, estado), "datos": datos}


def _normalizar_tarjeta(tarjeta: dict[str, Any]) -> dict[str, Any]:
    """Copia la tarjeta con los flags ya resueltos a texto (Principio VII)."""
    normalizada = dict(tarjeta)
    if "compras_internet" in normalizada:
        normalizada["compras_internet"] = normalizar_flag(normalizada["compras_internet"])
    if "compras_extranjero" in normalizada:
        normalizada["compras_extranjero"] = normalizar_flag(normalizada["compras_extranjero"])
    return normalizada
