"""Saneo determinista de la glosa de movimientos [016].

La glosa es texto libre del origen bancario: **dato no confiable** (Principio VI), vector de
inyección de prompt almacenado (amenaza TM9) y posible portador de **PII estructurada embebida**
(p. ej. un número de cuenta dentro del texto). Este helper transversal la **neutraliza de forma
determinista en el borde del MCP** (Principio VII), antes de que llegue al contexto del LLM; lo
invocan `ResumenMovimientoCuenta.desde_movimiento` y `ResumenMovimientoTarjeta.desde_movimiento`.

Orden fijo del pipeline (contracts/saneo-glosa.md):
  1. colapso de *whitespace* (saltos de línea/tabuladores/espacios múltiples → un espacio; strip);
  2. allowlist de caracteres (se descarta lo que no esté permitido; se preserva el español);
  3. redacción de identificadores embebidos (corridas de ≥`UMBRAL_DIGITOS` dígitos → `***` + últimos 4);
  4. recorte a `MAX_LARGO`;
  5. vacío ⇒ `""`.

Puro: sin reloj, sin aleatoriedad, sin E/S → determinista y testeable (INV-SG1). NO cierra SEC-004
(el número de producto del movimiento y el nombre de comercio siguen en claro): mitiga la inyección
estructural (TM9) y los identificadores embebidos.
"""

from __future__ import annotations

import re

# ── Constantes: fuente única (research.md §Resumen de constantes) ──

MAX_LARGO = 140  # tope de longitud de la glosa expuesta (INV-SG3)
UMBRAL_DIGITOS = 8  # nº mínimo de dígitos de una corrida para tratarla como identificador (INV-SG4)
MAX_REVELADO = 4  # dígitos visibles tras redactar (coherente con el guardrail de enmascarado [010])

# Allowlist: dígitos, letras del español (acentos, ñ/Ñ, ü/Ü) y puntuación mínima de glosas
# bancarias. Se descarta TODO lo demás (emoji, otros alfabetos, caracteres de control, símbolos).
_NO_PERMITIDO = re.compile(r"[^0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ .,\-/&:#'()]")
_ESPACIOS = re.compile(r"\s+")
# Corrida de dígitos con separadores internos opcionales (espacios/guiones). El umbral real (nº de
# dígitos ≥ UMBRAL_DIGITOS) lo decide `_redactar` contando solo los dígitos.
_CORRIDA_DIGITOS = re.compile(r"\d(?:[\d \-]*\d)?")


def _redactar(match: re.Match[str]) -> str:
    """Redacta una corrida de dígitos si parece un identificador (≥UMBRAL_DIGITOS dígitos).

    Revela a lo sumo los últimos `MAX_REVELADO` dígitos; números cortos legítimos (cuotas,
    cantidades) se conservan intactos.
    """
    solo_digitos = re.sub(r"\D", "", match.group())
    if len(solo_digitos) < UMBRAL_DIGITOS:
        return match.group()  # número corto: no es un identificador, se conserva
    if len(solo_digitos) < MAX_REVELADO:
        return "***"
    return "***" + solo_digitos[-MAX_REVELADO:]


def sanear_glosa(bruta: str) -> str:
    """Neutraliza la glosa (dato no confiable, TM9) de forma determinista. Ver docstring del módulo.

    Devuelve la glosa saneada (allowlist aplicada, identificadores embebidos redactados, recortada a
    `MAX_LARGO`); `""` si tras el saneo queda vacía (INV-SG6).
    """
    if not bruta:
        return ""
    # 1. Colapso de whitespace (saltos de línea/tabuladores/espacios múltiples → un espacio) + strip.
    texto = _ESPACIOS.sub(" ", bruta).strip()
    # 2. Allowlist: descarta lo no permitido y vuelve a colapsar espacios que pudieran quedar.
    texto = _ESPACIOS.sub(" ", _NO_PERMITIDO.sub("", texto)).strip()
    # 3. Redacción de identificadores embebidos (tras la allowlist, antes del recorte).
    texto = _CORRIDA_DIGITOS.sub(_redactar, texto)
    # 4. Recorte de longitud. 5. (vacío ⇒ "" ya está cubierto arriba y por el propio recorte).
    return texto[:MAX_LARGO]
