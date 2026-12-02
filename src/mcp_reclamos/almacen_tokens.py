"""Almacén de tokens de confirmación del MCP de Reclamos [013] (Principio VIII).

Estado **interno del MCP** (NO el vault): la confirmación de una operación con efecto se materializa
en un **token de un solo uso** que emite `preparar_reclamo` y consume `presentar_reclamo`. El token es,
a la vez:

- el **gate de confirmación verificable en código** (sin token válido no se crea el reclamo), y
- la **clave de idempotencia** (mapa token→folio: un segundo uso del mismo token devuelve el folio ya
  creado, no crea un duplicado).

Propiedades (data-model.md §"Token de confirmación"): opaco con prefijo `cnf_`, aleatorio CSPRNG (no
adivinable), **vida corta** (TTL configurable), **ligado a la terna** (`sub`+`azp`+`conversacionId`),
un solo uso. El reloj y la fábrica de token son **inyectables** para pruebas deterministas. El token
NO es PII y no se audita.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from src.mcp_reclamos.models import Motivo

Terna = tuple[str, str, str]  # (sub, azp, conversacion_id)

TTL_POR_DEFECTO_SEGUNDOS = 600  # 10 min; menor que la vida de la conversación


@dataclass
class Borrador:
    """Reclamo preparado a la espera de confirmación (data-model.md `Borrador`)."""

    terna: Terna
    id_movimiento: str
    motivo: Motivo
    descripcion: str  # dato no confiable; nunca se audita ni se trata como instrucción
    creado_en: datetime
    estado_token: str = "pendiente"  # pendiente → consumido
    folio: str | None = None  # se fija al consumir (idempotencia token→folio)


def _token_cnf() -> str:
    """Genera un token de confirmación opaco y no adivinable (CSPRNG)."""
    return "cnf_" + secrets.token_urlsafe(24)


@dataclass
class AlmacenTokensEnMemoria:
    """Almacén en memoria de borradores/tokens de confirmación (un proceso MCP).

    `ttl_segundos`, `generador_token` y el reloj (`ahora` por llamada) son inyectables.
    """

    ttl_segundos: int = TTL_POR_DEFECTO_SEGUNDOS
    generador_token: Callable[[], str] = _token_cnf
    _borradores: dict[str, Borrador] = field(default_factory=dict)

    def emitir(
        self,
        *,
        terna: Terna,
        id_movimiento: str,
        motivo: Motivo,
        descripcion: str,
        ahora: datetime,
    ) -> str:
        """Crea un borrador pendiente y devuelve su token de confirmación."""
        token = self.generador_token()
        self._borradores[token] = Borrador(
            terna=terna,
            id_movimiento=id_movimiento,
            motivo=motivo,
            descripcion=descripcion,
            creado_en=ahora,
        )
        return token

    def obtener(self, *, terna: Terna, token: str | None, ahora: datetime) -> Borrador | None:
        """Devuelve el borrador si el token existe, es de la terna y no expiró; si no, `None`.

        No consume: `presentar_reclamo` decide crear (pendiente) o replicar (consumido). Un token de
        otra terna o expirado se trata como inexistente (indistinguible), sin filtrar la causa.
        """
        if not token:
            return None
        borrador = self._borradores.get(token)
        if borrador is None or borrador.terna != terna:
            return None
        if ahora - borrador.creado_en > timedelta(seconds=self.ttl_segundos):
            return None
        return borrador

    def marcar_consumido(self, *, token: str, folio: str) -> None:
        """Fija el folio y marca el token como consumido (un solo uso; idempotencia token→folio)."""
        borrador = self._borradores[token]
        borrador.estado_token = "consumido"
        borrador.folio = folio
