"""Enmascarado por regex configurable del valor sensible (`[010]`, revisa `[008]` FR-003/FR-004).

El `masked` se obtiene aplicando una SUSTITUCIÓN regex (`re.sub`) al valor normalizado: el grupo
capturado por `patron` son los caracteres REVELADOS y `reemplazo` arma la máscara final (p. ej.
`patron='^.*(\\d{4})$'` + `reemplazo='**** ***** ***** \\1'` ⇒ `'**** ***** ***** 1232'`). La regla
se elige por `tipo` con fallback `por_defecto`. La config vive en `mascaras.yaml` (runtime) sobre los
defaults de este módulo. Se calcula al emitir y NO se persiste (`data-model.md` §2/§3).

Guardrail de seguridad (INV-T16, SEC-001/SEC-003): pase lo que pase en la config, el `masked` NUNCA
revela más de `MAX_REVELADO` (4) caracteres consecutivos del valor original; si una regla mal escrita
revelara de más, se degrada a una máscara segura que no revela nada. Determinista (Principio VII):
se resuelve aquí, no en el modelo ni en el LLM.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from src.shared.identificadores import normalizar_numero

_log = logging.getLogger("manubank.tokenizacion")

# Invariante de negocio (INV-T16): a lo sumo los últimos 4 caracteres del valor son visibles. Tope
# DURO en código, independiente de la config: su fin es atrapar reglas mal escritas que revelen más.
MAX_REVELADO = 4

# Máscara segura cuando una regla revelaría de más o no aplica: no revela nada del valor.
_MASCARA_SEGURA = "***"

_CLAVE_POR_DEFECTO = "por_defecto"


@dataclass(frozen=True)
class ReglaMascara:
    """Sustitución regex que transforma el valor normalizado en su representación enmascarada."""

    patron: re.Pattern[str]
    reemplazo: str

    def aplicar(self, normalizado: str) -> str:
        return self.patron.sub(self.reemplazo, normalizado)


def _regla(patron: str, reemplazo: str) -> ReglaMascara:
    return ReglaMascara(patron=re.compile(patron), reemplazo=reemplazo)


# Defaults canónicos (mismos que `mascaras.yaml`). El YAML de runtime puede sobrescribirlos.
MASCARAS_POR_DEFECTO: dict[str, ReglaMascara] = {
    "cuenta": _regla(r"^.*(\d{4})$", r"*** \1"),
    "tarjeta": _regla(r"^.*(\d{4})$", r"**** ***** ***** \1"),
    "cliente": _regla(r"^.*(\d{4})$", r"*** \1"),
    _CLAVE_POR_DEFECTO: _regla(r"^.*(\d{4})$", r"*** \1"),
}

_RUTA_POR_DEFECTO = Path(__file__).with_name("mascaras.yaml")


def cargar_mascaras(ruta: str | Path | None = None) -> dict[str, ReglaMascara]:
    """Carga las reglas de enmascarado desde YAML, sobre los defaults del módulo.

    Si el archivo no existe o está mal formado (o una regla trae un regex inválido), cae a los
    defaults para esa parte (fail-safe: el servicio arranca con enmascarado seguro, nunca sin él).
    """
    import yaml

    ruta = Path(ruta) if ruta is not None else _RUTA_POR_DEFECTO
    reglas = dict(MASCARAS_POR_DEFECTO)
    try:
        datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        _log.warning("mascaras.yaml no cargado (%s); se usan los defaults", exc)
        return reglas
    for tipo, cfg in (datos.get("mascaras") or {}).items():
        try:
            reglas[tipo] = _regla(cfg["patron"], cfg["reemplazo"])
        except (KeyError, TypeError, re.error) as exc:
            _log.warning("regla de máscara inválida para %r (%s); se usa el default", tipo, exc)
    return reglas


def _revela_de_mas(original: str, masked: str, cap: int = MAX_REVELADO) -> bool:
    """`True` si `masked` contiene algún tramo de >cap caracteres consecutivos del valor original."""
    largo = cap + 1
    if len(original) < largo:
        return False  # no puede revelar más caracteres de los que tiene
    return any(original[i : i + largo] in masked for i in range(len(original) - largo + 1))


def enmascarar(tipo: str, valor: str, *, mascaras: dict[str, ReglaMascara] | None = None) -> str:
    """Representación enmascarada del valor según la regla del `tipo` (o `por_defecto`).

    Garantía dura: nunca revela más de `MAX_REVELADO` caracteres del valor original; si la regla
    configurada lo hiciera, degrada a `_MASCARA_SEGURA` (no revela nada) y lo registra (sin el valor).
    """
    reglas = mascaras if mascaras is not None else MASCARAS_POR_DEFECTO
    normalizado = normalizar_numero(valor)
    regla = (
        reglas.get(tipo)
        or reglas.get(_CLAVE_POR_DEFECTO)
        or MASCARAS_POR_DEFECTO[_CLAVE_POR_DEFECTO]
    )
    masked = regla.aplicar(normalizado)
    if _revela_de_mas(normalizado, masked):
        _log.warning("regla de máscara para %r revela de más; se degrada a máscara segura", tipo)
        return _MASCARA_SEGURA
    return masked
