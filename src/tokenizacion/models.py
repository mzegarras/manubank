"""Modelos del servicio de tokenización (`[008]`, `data-model.md` §1).

Esquemas de request/response del servicio HTTP interno (genérico). El tipo de recurso viaja como
dato y determina el prefijo del `id_ref` y el scope requerido.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class ItemEmitir(BaseModel):
    """Un valor a tokenizar. `ref` correlaciona pedido↔respuesta; único dentro del lote."""

    ref: str = Field(max_length=32)
    tipo: str
    valor: str = Field(min_length=1, max_length=64)


class SolicitudEmitir(BaseModel):
    items: list[ItemEmitir] = Field(min_length=1, max_length=50)


class ItemEmitido(BaseModel):
    ref: str
    id_ref: str  # opaco; patrón ^{prefijo}_[A-Za-z0-9_-]{22,}$
    mostrar: str  # enmascarado; revela ≤ últimos 4; no se persiste


class RespuestaEmitir(BaseModel):
    conversacion_expira_en: int  # segundos hasta expirar la conversación
    items: list[ItemEmitido]


class SolicitudResolver(BaseModel):
    tipo: str
    tokens: list[str] = Field(min_length=1, max_length=50)


class ItemResuelto(BaseModel):
    token: str
    valor: str  # valor real; uso interno del MCP, NUNCA se devuelve al agente


class RespuestaResolver(BaseModel):
    conversacion_expira_en: int
    items: list[ItemResuelto]


class CodigoError(str, Enum):
    solicitud_invalida = "SOLICITUD_INVALIDA"
    no_autenticado = "NO_AUTENTICADO"
    scope_insuficiente = "SCOPE_INSUFICIENTE"
    token_no_valido = "TOKEN_NO_VALIDO"
    limite_excedido = "LIMITE_EXCEDIDO"


class Error(BaseModel):
    codigo: CodigoError
    mensaje: str  # genérico; sin valores ni causa detallada (FR-022)
    traza: str | None = None
