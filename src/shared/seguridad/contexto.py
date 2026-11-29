"""Contexto de seguridad de la conversación (T005).

La identidad viaja en el JWT de usuario firmado: claims sub, azp y conversacionId.
Nunca se construye desde el texto del mensaje. Cumple FR-004 (exigir autenticación) y
el Principio III (pertenencia/identidad por JWT, no por parámetros).
"""

from __future__ import annotations

from dataclasses import dataclass

import jwt


class ContextoInvalido(Exception):
    """El JWT es inexistente, mal formado, expirado o le faltan claims obligatorios."""


@dataclass(frozen=True)
class ContextoDeSeguridad:
    sub: str  # identificador del cliente — SENSIBLE, no exponer en claro
    azp: str  # app agéntica autorizada
    conversacion_id: str  # acota vigencia de tokens y auditoría

    @property
    def particion(self) -> tuple[str, str, str]:
        """Clave de aislamiento estructural (sub, azp, conversacionId)."""
        return (self.sub, self.azp, self.conversacion_id)


def validar_jwt(token: str | None, *, secret: str | None, algoritmo: str) -> ContextoDeSeguridad:
    """Valida el JWT y extrae la terna. Lanza ContextoInvalido si no es utilizable.

    Si hay `secret`, se verifica la firma (producción). Si no, se decodifica sin verificar
    firma — SOLO para entorno de prueba, acorde al alcance de este módulo.
    """
    if not token:
        raise ContextoInvalido("Falta el JWT de usuario")

    try:
        if secret:
            claims = jwt.decode(token, secret, algorithms=[algoritmo])
        else:
            # Modo de prueba: sin secreto no se puede verificar la firma.
            claims = jwt.decode(token, options={"verify_signature": False})
    except jwt.ExpiredSignatureError as exc:  # sesión expirada
        raise ContextoInvalido("JWT expirado") from exc
    except jwt.PyJWTError as exc:
        raise ContextoInvalido("JWT inválido") from exc

    sub = claims.get("sub")
    azp = claims.get("azp")
    conversacion_id = claims.get("conversacionId")
    if not (sub and azp and conversacion_id):
        raise ContextoInvalido("JWT sin la terna (sub, azp, conversacionId)")

    return ContextoDeSeguridad(sub=str(sub), azp=str(azp), conversacion_id=str(conversacion_id))
