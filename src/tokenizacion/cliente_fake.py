"""`TokenizacionFake`: cliente en memoria que ejecuta el vault sin HTTP (`[008]`, research.md D6).

Lo usan las pruebas (vía conftest) y los MCP cuando `MANUBANK_TOKENIZACION_FAKE=true` (entorno de
prueba/demo). Implementa el Protocolo `ClienteTokenizacion` corriendo `VaultTokenizacion` sobre
`AlmacenEnMemoria`, con un reloj inyectable para probar la vigencia de forma determinista.
"""

from __future__ import annotations

from datetime import UTC, datetime

from src.shared.seguridad.contexto import ContextoInvalido, validar_jwt
from src.shared.tokenizacion_cliente import (
    ReferenciaNoValida,
    TokenizacionNoDisponible,
    Tokenizado,
)
from src.tokenizacion.almacen import AlmacenEnMemoria
from src.tokenizacion.vault import EntradaTok, TokenInvalido, VaultTokenizacion


class TokenizacionFake:
    """Cliente de tokenización en memoria (sin red). Comparte un único vault por instancia."""

    def __init__(
        self,
        *,
        ahora: datetime | None = None,
        token_ttl: int = 900,
        conv_ttl: int = 3600,
        conv_ttl_abs: int = 28800,
    ) -> None:
        self._vault = VaultTokenizacion(
            AlmacenEnMemoria(),
            token_ttl=token_ttl,
            conv_ttl=conv_ttl,
            conv_ttl_abs=conv_ttl_abs,
        )
        # Reloj fijo inyectable (las pruebas pueden sustituirlo). Por defecto, ahora.
        self._ahora = ahora or datetime.now(UTC)

    def _contexto(self, jwt_usuario: str | None):
        try:
            return validar_jwt(jwt_usuario, secret=None, algoritmo="HS256")
        except ContextoInvalido as exc:
            raise TokenizacionNoDisponible("JWT inválido al tokenizar") from exc

    def emitir(self, *, jwt_usuario: str | None, tipo: str, valores: list[str]) -> list[Tokenizado]:
        contexto = self._contexto(jwt_usuario)
        items = [EntradaTok(ref=str(i), tipo=tipo, valor=v) for i, v in enumerate(valores)]
        resultado = self._vault.emitir(contexto=contexto, items=items, ahora=self._ahora)
        return [Tokenizado(id_ref=s.id_ref, mostrar=s.mostrar) for s in resultado.items]

    def resolver(self, *, jwt_usuario: str | None, tipo: str, id_refs: list[str]) -> list[str]:
        contexto = self._contexto(jwt_usuario)
        try:
            resultado = self._vault.resolver(contexto=contexto, id_refs=id_refs, ahora=self._ahora)
        except TokenInvalido as exc:
            # [009] mismo contrato de excepciones que el cliente Http: referencia no resoluble.
            raise ReferenciaNoValida("la referencia no es válida") from exc
        return resultado.valores
