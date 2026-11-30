"""Lógica del vault de tokenización (`[008]`, contracts/tokenizacion.servicio.md).

Orquesta emitir/resolver/cerrar sobre un `Almacen`, aplicando la POLÍTICA de vigencia:
- referencia: TTL **fijo** de 15 min desde la emisión (no deslizante) — FR-011 / INV-T7.
- conversación: TTL deslizante por actividad, con tope absoluto — FR-012 / INV-T8 (D2b).
- "gana el menor": resolver exige la conversación viva **y** la referencia vigente.

Aislamiento estructural por partición `p = sha256(sub|azp|conversacionId)` (INV-T6); nunca se compara
la terna al resolver. Idempotencia por conversación (INV-T2). Lote atómico (INV-T10). Anti-enumeración:
cualquier fallo de resolución ⇒ `TokenInvalido` único (INV-T5). Auditoría sin PII (INV-T13).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime

from src.shared import auditoria
from src.shared.seguridad.contexto import ContextoDeSeguridad
from src.tokenizacion.almacen import Almacen
from src.tokenizacion.enmascarado import MASCARAS_POR_DEFECTO, ReglaMascara, enmascarar
from src.tokenizacion.referencias import generar_id_ref

_SEP = "\x1f"


class TokenInvalido(Exception):
    """Referencia inexistente/expirada/ajena/de conversación muerta (respuesta indistinguible)."""


class SolicitudInvalida(Exception):
    """Lote inválido: `ref` duplicado o `valor` fuera de rango (el lote se rechaza entero)."""


@dataclass(frozen=True)
class EntradaTok:
    ref: str
    tipo: str
    valor: str


@dataclass(frozen=True)
class SalidaTok:
    ref: str
    id_ref: str
    mostrar: str


@dataclass(frozen=True)
class ResultadoEmitir:
    items: list[SalidaTok]
    conversacion_expira_en: int


@dataclass(frozen=True)
class ResultadoResolver:
    valores: list[str]
    conversacion_expira_en: int


def _particion(contexto: ContextoDeSeguridad) -> str:
    base = f"{contexto.sub}{_SEP}{contexto.azp}{_SEP}{contexto.conversacion_id}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def _idem_clave(tipo: str, valor: str) -> str:
    return hashlib.sha256(f"{tipo}{_SEP}{valor}".encode()).hexdigest()


class VaultTokenizacion:
    def __init__(
        self,
        almacen: Almacen,
        *,
        token_ttl: int = 900,
        conv_ttl: int = 3600,
        conv_ttl_abs: int = 28800,
        mascaras: dict[str, ReglaMascara] | None = None,
    ) -> None:
        self._almacen = almacen
        self._token_ttl = token_ttl
        self._conv_ttl = conv_ttl
        self._conv_ttl_abs = conv_ttl_abs
        # [010] Reglas de enmascarado por tipo (de `mascaras.yaml` en el servicio; defaults en pruebas).
        self._mascaras = mascaras if mascaras is not None else MASCARAS_POR_DEFECTO

    # ── conversación (TTL deslizante + tope absoluto) ──

    def _refrescar_conversacion(self, conv_id: str, ahora_epoch: float) -> int:
        """Crea/renueva la conversación por actividad; devuelve segundos hasta expirar."""
        creado = self._almacen.leer_conversacion(conv_id=conv_id, ahora_epoch=ahora_epoch)
        if creado is None:
            creado = ahora_epoch
        expira = min(ahora_epoch + self._conv_ttl, creado + self._conv_ttl_abs)
        self._almacen.guardar_conversacion(
            conv_id=conv_id, creado_epoch=creado, expira_epoch=expira
        )
        return max(0, int(expira - ahora_epoch))

    # ── emitir ──

    def emitir(
        self, *, contexto: ContextoDeSeguridad, items: list[EntradaTok], ahora: datetime
    ) -> ResultadoEmitir:
        self._validar_lote(items)  # atómico: valida todo antes de tocar el almacén (INV-T10)
        p = _particion(contexto)
        conv_id = contexto.conversacion_id
        ahora_epoch = ahora.timestamp()
        conv_expira = self._refrescar_conversacion(conv_id, ahora_epoch)

        salidas: list[SalidaTok] = []
        for item in items:
            id_ref = self._emitir_uno(p, conv_id, item, ahora_epoch)
            salidas.append(
                SalidaTok(
                    ref=item.ref,
                    id_ref=id_ref,
                    mostrar=enmascarar(item.tipo, item.valor, mascaras=self._mascaras),
                )
            )

        auditoria.registrar(
            contexto=contexto,
            operacion="tokenizar",
            resultado="ok",
            num_items=len(items),
            timestamp=ahora.isoformat(),
        )
        return ResultadoEmitir(items=salidas, conversacion_expira_en=conv_expira)

    def _emitir_uno(self, p: str, conv_id: str, item: EntradaTok, ahora_epoch: float) -> str:
        clave = _idem_clave(item.tipo, item.valor)
        existente = self._almacen.leer_idem(p=p, clave=clave, ahora_epoch=ahora_epoch)
        if (
            existente is not None
            and self._almacen.leer_token(p=p, id_ref=existente, ahora_epoch=ahora_epoch) is not None
        ):
            return existente  # idempotencia por conversación (INV-T2)

        id_ref = generar_id_ref(item.tipo)
        expira_tok = ahora_epoch + self._token_ttl  # TTL fijo (INV-T7)
        payload = f"{item.tipo}{_SEP}{item.valor}"
        self._almacen.guardar_token(
            p=p, id_ref=id_ref, payload=payload, expira_epoch=expira_tok, conv_id=conv_id
        )
        self._almacen.guardar_idem(p=p, clave=clave, id_ref=id_ref, expira_epoch=expira_tok)
        return id_ref

    @staticmethod
    def _validar_lote(items: list[EntradaTok]) -> None:
        if not items or len(items) > 50:
            raise SolicitudInvalida("lote vacío o excede 50 ítems")
        refs = [i.ref for i in items]
        if len(set(refs)) != len(refs):
            raise SolicitudInvalida("ref duplicado en el lote")
        for item in items:
            if not item.valor or len(item.valor) > 64 or len(item.ref) > 32:
                raise SolicitudInvalida("valor/ref fuera de rango")

    # ── resolver ──

    def resolver(
        self, *, contexto: ContextoDeSeguridad, id_refs: list[str], ahora: datetime
    ) -> ResultadoResolver:
        p = _particion(contexto)
        conv_id = contexto.conversacion_id
        ahora_epoch = ahora.timestamp()

        # Gana el menor: si la conversación no vive, nada resuelve (aunque la referencia no haya
        # cumplido sus 15 min) — INV-T8.
        if self._almacen.leer_conversacion(conv_id=conv_id, ahora_epoch=ahora_epoch) is None:
            self._auditar_resolucion_invalida(contexto, ahora)
            raise TokenInvalido()

        valores: list[str] = []
        for id_ref in id_refs:
            payload = self._almacen.leer_token(p=p, id_ref=id_ref, ahora_epoch=ahora_epoch)
            if payload is None:
                self._auditar_resolucion_invalida(contexto, ahora)
                raise TokenInvalido()  # indistinguible (INV-T5)
            _, _, valor = payload.partition(_SEP)
            valores.append(valor)

        conv_expira = self._refrescar_conversacion(conv_id, ahora_epoch)  # actividad renueva
        auditoria.registrar(
            contexto=contexto,
            operacion="resolver_token",
            resultado="ok",
            num_items=len(id_refs),
            timestamp=ahora.isoformat(),
        )
        return ResultadoResolver(valores=valores, conversacion_expira_en=conv_expira)

    @staticmethod
    def _auditar_resolucion_invalida(contexto: ContextoDeSeguridad, ahora: datetime) -> None:
        auditoria.registrar(
            contexto=contexto,
            operacion="resolver_token",
            resultado="token_invalido",
            num_items=0,
            timestamp=ahora.isoformat(),
        )

    # ── cerrar ──

    def cerrar_conversacion(self, *, conversacion_id: str, ahora: datetime) -> None:
        """Revoca todas las referencias de la conversación. Idempotente (INV-T9)."""
        self._almacen.cerrar_conversacion(conv_id=conversacion_id)
        auditoria.registrar(
            contexto=None,
            operacion="cerrar_conversacion",
            resultado="ok",
            num_items=0,
            timestamp=ahora.isoformat(),
        )
