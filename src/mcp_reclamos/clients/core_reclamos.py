"""Cliente del core bancario para reclamos [013].

Habla con el core usando el JWT del usuario (pertenencia aguas arriba, Principio IV/V): el core
resuelve el `sub` del JWT y solo opera sobre sus recursos. La identidad NUNCA se recibe por parámetro.

Expone tres operaciones:
- `movimiento_pertenece`: ¿el `id_movimiento` (no sensible) corresponde a un movimiento del `sub`?
  Devuelve `False` tanto para inexistente como para ajeno (indistinguible, anti-enumeración).
- `crear_reclamo`: registra el reclamo y devuelve el `Reclamo` con folio y estado inicial.
- `reclamos_del_usuario`: lista los reclamos del `sub` (opcionalmente uno por `folio`).

Incluye una implementación en memoria (`CoreReclamosFake`) y una HTTP (`CoreReclamosHttp`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from src.mcp_reclamos.models import Motivo, Reclamo


class CoreNoDisponible(Exception):
    """El core no respondió o devolvió un error — se traduce a `error_origen`."""


class CoreReclamosClient(Protocol):
    def movimiento_pertenece(self, *, jwt_usuario: str, id_movimiento: str) -> bool: ...

    def crear_reclamo(
        self, *, jwt_usuario: str, id_movimiento: str, motivo: Motivo, descripcion: str
    ) -> Reclamo: ...

    def reclamos_del_usuario(
        self, *, jwt_usuario: str, folio: str | None = None
    ) -> list[Reclamo]: ...


class CoreReclamosHttp:
    """Implementación real: llama al core por red privada con el JWT del usuario."""

    def __init__(self, base_url: str, *, timeout: float = 5.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def movimiento_pertenece(self, *, jwt_usuario: str, id_movimiento: str) -> bool:
        try:
            resp = httpx.get(
                f"{self._base_url}/movimientos/{id_movimiento}",
                headers={"Authorization": f"Bearer {jwt_usuario}"},
                timeout=self._timeout,
            )
            if resp.status_code == 404:
                return False  # inexistente o ajeno: el core no lo atribuye a este sub
            resp.raise_for_status()
            return True
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc

    def crear_reclamo(
        self, *, jwt_usuario: str, id_movimiento: str, motivo: Motivo, descripcion: str
    ) -> Reclamo:
        try:
            resp = httpx.post(
                f"{self._base_url}/reclamos",
                headers={"Authorization": f"Bearer {jwt_usuario}"},
                json={
                    "id_movimiento": id_movimiento,
                    "motivo": motivo.value,
                    "descripcion": descripcion,
                },
                timeout=self._timeout,
            )
            resp.raise_for_status()
            return Reclamo.model_validate(resp.json())
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc

    def reclamos_del_usuario(self, *, jwt_usuario: str, folio: str | None = None) -> list[Reclamo]:
        try:
            resp = httpx.get(
                f"{self._base_url}/reclamos",
                headers={"Authorization": f"Bearer {jwt_usuario}"},
                params={"folio": folio} if folio else None,
                timeout=self._timeout,
            )
            resp.raise_for_status()
            datos = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc
        return [Reclamo.model_validate(r) for r in datos]


def _folio_demo() -> str:
    import secrets

    return "RCL-" + secrets.token_hex(4).upper()


@dataclass
class CoreReclamosFake:
    """Core en memoria para pruebas/demo. Particiona por `sub` del JWT (sin verificar firma).

    `ids_validos_por_sub`: ids de movimiento (no sensibles) que pertenecen a cada `sub`; se usan para
    validar la pertenencia del selector. `reclamos_por_sub`: almacén de reclamos ya presentados.
    `generador_folio` y `fecha_actual` son inyectables para pruebas deterministas.
    """

    ids_validos_por_sub: dict[str, set[str]] = field(default_factory=dict)
    reclamos_por_sub: dict[str, list[Reclamo]] = field(default_factory=dict)
    generador_folio: Callable[[], str] = _folio_demo
    fecha_actual: str = "2026-12-01"

    def movimiento_pertenece(self, *, jwt_usuario: str, id_movimiento: str) -> bool:
        sub = self._sub(jwt_usuario)
        return id_movimiento in self.ids_validos_por_sub.get(sub, set())

    def crear_reclamo(
        self, *, jwt_usuario: str, id_movimiento: str, motivo: Motivo, descripcion: str
    ) -> Reclamo:
        sub = self._sub(jwt_usuario)
        reclamo = Reclamo(
            folio=self.generador_folio(),
            id_movimiento=id_movimiento,
            motivo=motivo,
            descripcion=descripcion,
            estado="recibido",  # estado inicial del origen
            fecha=self.fecha_actual,
        )
        self.reclamos_por_sub.setdefault(sub, []).append(reclamo)
        return reclamo

    def reclamos_del_usuario(self, *, jwt_usuario: str, folio: str | None = None) -> list[Reclamo]:
        sub = self._sub(jwt_usuario)
        reclamos = list(self.reclamos_por_sub.get(sub, []))
        if folio is not None:
            reclamos = [r for r in reclamos if r.folio == folio]
        return reclamos

    @staticmethod
    def _sub(jwt_usuario: str) -> str:
        import jwt as _jwt

        try:
            claims = _jwt.decode(jwt_usuario, options={"verify_signature": False})
        except _jwt.PyJWTError as exc:
            raise CoreNoDisponible("JWT ilegible en el core fake") from exc
        return str(claims.get("sub"))
