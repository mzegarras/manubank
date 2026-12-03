"""Cliente transversal del servicio de tokenización (`[008]`).

Lo usan los MCP (Cuentas, Tarjetas, y futuros) para tokenizar/resolver valores sensibles contra el
vault interno. El servicio NO pasa por el MCP Gateway (Principio X): es una llamada directa por red
privada. Simétrico al patrón core (`CoreCuentasHttp`/`CoreCuentasFake`):

- `ClienteTokenizacion`: Protocolo que consumen los handlers.
- `TokenizacionHttp`: implementación real (httpx) contra el servicio.
- `TokenizacionNoDisponible`: fallo de red/servicio ⇒ el MCP lo mapea a `error_origen` (NUNCA
  devuelve el valor en claro como alternativa, FR-026).

El `TokenizacionFake` (en memoria, para pruebas y modo fake) vive en `src/tokenizacion/cliente_fake.py`.
Los DTO son planos a propósito, para no acoplar `shared` a los modelos pydantic del servicio.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class TokenizacionNoDisponible(Exception):
    """El servicio de tokenización no respondió o devolvió error ⇒ `error_origen` en el MCP."""


class ReferenciaNoValida(Exception):
    """El `id_ref` no resuelve (inexistente/ajeno/otro tipo/expirado) ⇒ `no_pertenece` en el MCP.

    [009] Es **indistinguible** por diseño entre esos casos (anti-enumeración). Se separa de
    `TokenizacionNoDisponible` para que el handler mapee "referencia inválida" a `no_pertenece` y
    "servicio caído" a `error_origen`.
    """


@dataclass(frozen=True)
class Tokenizado:
    id_ref: str
    mostrar: str


class ClienteTokenizacion(Protocol):
    def emitir(self, *, jwt_usuario: str | None, tipo: str, valores: list[str]) -> list[Tokenizado]:
        """Tokeniza una lista de valores del mismo tipo; devuelve id_ref+mostrar en el mismo orden."""
        ...

    def resolver(self, *, jwt_usuario: str | None, tipo: str, id_refs: list[str]) -> list[str]:
        """Resuelve id_ref a su valor original (uso interno del MCP, nunca al agente)."""
        ...


class TokenizacionHttp:
    """Cliente real contra el servicio de tokenización por red privada (httpx)."""

    def __init__(
        self,
        base_url: str,
        *,
        app_token: str | None = None,
        timeout: float = 5.0,
        delegado=None,
        vault_audiencia: str | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._app_token = app_token
        self._timeout = timeout
        # [018] US3: canje encadenado MCP→vault. Si hay `delegado` (ProveedorTokenDelegado) y
        # `vault_audiencia`, antes de llamar al vault se canjea el token entrante por uno
        # `aud=manubank-vault` con el scope de tipo; va en `Authorization`. Sin ellos ⇒ app-token
        # estático (comportamiento previo, modo prueba).
        self._delegado = delegado
        self._vault_audiencia = vault_audiencia

    def _headers(
        self, jwt_usuario: str | None, *, tipo: str | None = None, accion: str | None = None
    ) -> dict[str, str]:
        headers = {"X-User-Token": jwt_usuario or ""}
        if self._delegado is not None and self._vault_audiencia and tipo and accion:
            # [018] token delegado para el vault (subject = token entrante del MCP). Fail-closed:
            # si el canje falla, se propaga como servicio no disponible (nunca número en claro).
            from src.shared.seguridad.token_exchange import TokenDelegadoNoDisponible

            try:
                delegado = self._delegado.token(
                    subject_token=jwt_usuario or "",
                    audience=self._vault_audiencia,
                    scope=f"tokens:{tipo}:{accion}",
                )
            except TokenDelegadoNoDisponible as exc:
                raise TokenizacionNoDisponible(str(exc)) from exc
            headers["Authorization"] = f"Bearer {delegado}"
        elif self._app_token:
            headers["Authorization"] = f"Bearer {self._app_token}"
        return headers

    def emitir(self, *, jwt_usuario: str | None, tipo: str, valores: list[str]) -> list[Tokenizado]:
        import httpx

        cuerpo = {
            "items": [{"ref": str(i), "type": tipo, "value": v} for i, v in enumerate(valores)]
        }
        try:
            resp = httpx.post(
                f"{self._base_url}/v1/tokens",
                headers=self._headers(jwt_usuario, tipo=tipo, accion="emitir"),
                json=cuerpo,
                timeout=self._timeout,
            )
            resp.raise_for_status()
            datos = resp.json()
        except Exception as exc:
            raise TokenizacionNoDisponible(str(exc)) from exc
        por_ref = {item["ref"]: item for item in datos["items"]}
        return [
            Tokenizado(id_ref=por_ref[str(i)]["id_ref"], mostrar=por_ref[str(i)]["masked"])
            for i in range(len(valores))
        ]

    def resolver(self, *, jwt_usuario: str | None, tipo: str, id_refs: list[str]) -> list[str]:
        import httpx

        try:
            resp = httpx.post(
                f"{self._base_url}/v1/tokens/resolve",
                headers=self._headers(jwt_usuario, tipo=tipo, accion="resolver"),
                json={"type": tipo, "tokens": id_refs},
                timeout=self._timeout,
            )
        except Exception as exc:  # fallo de transporte/red ⇒ servicio no disponible
            raise TokenizacionNoDisponible(str(exc)) from exc
        # [009] 404 TOKEN_NO_VALIDO = referencia no resoluble (indistinguible) ≠ caída del servicio.
        if resp.status_code == 404:
            raise ReferenciaNoValida("la referencia no es válida")
        try:
            resp.raise_for_status()
            datos = resp.json()
        except Exception as exc:
            raise TokenizacionNoDisponible(str(exc)) from exc
        por_token = {item["token"]: item["value"] for item in datos["items"]}
        return [por_token[t] for t in id_refs]
