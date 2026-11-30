"""Almacén del vault (`[008]`, research.md D2/D6).

Dos implementaciones simétricas (patrón core fake/http del proyecto):

- `AlmacenEnMemoria`: dict en memoria, enforcement de expiración por epoch (reloj inyectado por el
  vault). Para pruebas y para el modo `MANUBANK_TOKENIZACION_FAKE=true`. No requiere Redis.
- `AlmacenRedis`: Redis con TTL nativo. Para el servicio real. `redis` se importa de forma perezosa
  para que el resto del módulo (y las pruebas offline) no dependan del paquete.

La POLÍTICA de vigencia ("15 min fijo por referencia", "TTL de conversación", "gana el menor") vive
en el vault; el almacén solo guarda entradas con su epoch de expiración y las purga perezosamente al
leer. Las claves nunca contienen PII en claro: la partición `p` ya viene hasheada (`data-model.md`
§1.4, Principio XI).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class Almacen(Protocol):
    """Contrato de almacén que usa el vault."""

    def guardar_token(
        self, *, p: str, id_ref: str, payload: str, expira_epoch: float, conv_id: str
    ) -> None: ...
    def leer_token(self, *, p: str, id_ref: str, ahora_epoch: float) -> str | None: ...
    def guardar_idem(self, *, p: str, clave: str, id_ref: str, expira_epoch: float) -> None: ...
    def leer_idem(self, *, p: str, clave: str, ahora_epoch: float) -> str | None: ...
    def guardar_conversacion(
        self, *, conv_id: str, creado_epoch: float, expira_epoch: float
    ) -> None: ...
    def leer_conversacion(self, *, conv_id: str, ahora_epoch: float) -> float | None: ...
    def cerrar_conversacion(self, *, conv_id: str) -> None: ...


# ───────────────────────────── En memoria (fake) ─────────────────────────────


@dataclass
class _Entrada:
    payload: str
    expira_epoch: float


@dataclass
class _Conv:
    creado_epoch: float
    expira_epoch: float


@dataclass
class AlmacenEnMemoria:
    """Almacén en memoria con expiración por epoch. Aislado por partición `p`."""

    _tokens: dict[str, dict[str, _Entrada]] = field(default_factory=dict)
    _idem: dict[str, dict[str, _Entrada]] = field(default_factory=dict)
    _conv: dict[str, _Conv] = field(default_factory=dict)
    _conv_particiones: dict[str, set[str]] = field(default_factory=dict)

    def guardar_token(
        self, *, p: str, id_ref: str, payload: str, expira_epoch: float, conv_id: str
    ) -> None:
        self._tokens.setdefault(p, {})[id_ref] = _Entrada(payload, expira_epoch)
        self._conv_particiones.setdefault(conv_id, set()).add(p)

    def leer_token(self, *, p: str, id_ref: str, ahora_epoch: float) -> str | None:
        entrada = self._tokens.get(p, {}).get(id_ref)
        if entrada is None:
            return None
        if ahora_epoch >= entrada.expira_epoch:
            # Purga perezosa de la referencia vencida (TTL fijo de 15 min).
            del self._tokens[p][id_ref]
            return None
        return entrada.payload

    def guardar_idem(self, *, p: str, clave: str, id_ref: str, expira_epoch: float) -> None:
        self._idem.setdefault(p, {})[clave] = _Entrada(id_ref, expira_epoch)

    def leer_idem(self, *, p: str, clave: str, ahora_epoch: float) -> str | None:
        entrada = self._idem.get(p, {}).get(clave)
        if entrada is None:
            return None
        if ahora_epoch >= entrada.expira_epoch:
            del self._idem[p][clave]
            return None
        return entrada.payload

    def guardar_conversacion(
        self, *, conv_id: str, creado_epoch: float, expira_epoch: float
    ) -> None:
        self._conv[conv_id] = _Conv(creado_epoch, expira_epoch)

    def leer_conversacion(self, *, conv_id: str, ahora_epoch: float) -> float | None:
        conv = self._conv.get(conv_id)
        if conv is None:
            return None
        if ahora_epoch >= conv.expira_epoch:
            self.cerrar_conversacion(conv_id=conv_id)
            return None
        return conv.creado_epoch

    def cerrar_conversacion(self, *, conv_id: str) -> None:
        for p in self._conv_particiones.pop(conv_id, set()):
            self._tokens.pop(p, None)
            self._idem.pop(p, None)
        self._conv.pop(conv_id, None)


# ───────────────────────────── Redis (real) ─────────────────────────────


class AlmacenRedis:
    """Almacén sobre Redis con TTL nativo. `redis` se importa de forma perezosa.

    Claves (`data-model.md` §1.4): `tok:{p}:{id_ref}`, `idem:{p}:{clave}`, `conv:{conv_id}`,
    `partset:{p}` (SET de id_ref), `convset:{conv_id}` (SET de particiones). El TTL nativo de Redis
    implementa la expiración; el parámetro `ahora_epoch` se ignora (lo resuelve Redis).
    """

    def __init__(self, url: str) -> None:
        import redis  # import perezoso: solo cuando se usa el servicio real

        self._r = redis.Redis.from_url(url, decode_responses=True)

    def guardar_token(
        self, *, p: str, id_ref: str, payload: str, expira_epoch: float, conv_id: str
    ) -> None:
        import time

        ttl = max(1, int(expira_epoch - time.time()))
        pipe = self._r.pipeline()
        pipe.set(f"tok:{p}:{id_ref}", payload, ex=ttl)
        pipe.sadd(f"partset:{p}", id_ref)
        pipe.sadd(f"convset:{conv_id}", p)
        pipe.execute()

    def leer_token(self, *, p: str, id_ref: str, ahora_epoch: float) -> str | None:
        return self._r.get(f"tok:{p}:{id_ref}")

    def guardar_idem(self, *, p: str, clave: str, id_ref: str, expira_epoch: float) -> None:
        import time

        ttl = max(1, int(expira_epoch - time.time()))
        self._r.set(f"idem:{p}:{clave}", id_ref, ex=ttl)

    def leer_idem(self, *, p: str, clave: str, ahora_epoch: float) -> str | None:
        return self._r.get(f"idem:{p}:{clave}")

    def guardar_conversacion(
        self, *, conv_id: str, creado_epoch: float, expira_epoch: float
    ) -> None:
        import time

        ttl = max(1, int(expira_epoch - time.time()))
        self._r.set(f"conv:{conv_id}", str(creado_epoch), ex=ttl)

    def leer_conversacion(self, *, conv_id: str, ahora_epoch: float) -> float | None:
        valor = self._r.get(f"conv:{conv_id}")
        return float(valor) if valor is not None else None

    def cerrar_conversacion(self, *, conv_id: str) -> None:
        particiones = self._r.smembers(f"convset:{conv_id}") or set()
        pipe = self._r.pipeline()
        for p in particiones:
            for id_ref in self._r.smembers(f"partset:{p}") or set():
                pipe.delete(f"tok:{p}:{id_ref}")
            pipe.delete(f"partset:{p}")
        pipe.delete(f"conv:{conv_id}")
        pipe.delete(f"convset:{conv_id}")
        pipe.execute()
