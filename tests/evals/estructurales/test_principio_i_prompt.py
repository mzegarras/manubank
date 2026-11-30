"""Eval estructural — Principio I: system prompt mínimo [006] (INV-SP1/SP2).

Oráculo (constitución §Verificación automática): el prompt NO debe contener el nombre de
ninguna tool registrada ni ninguno de sus códigos de estado. Las tools se construyen con un
doble inerte solo para leer su `.name`; los códigos se derivan de `auditoria.Resultado`.
"""

from __future__ import annotations

import re
from typing import get_args

from src.agent.prompts.system_prompt import SYSTEM_PROMPT
from src.agent.tools.consultar_cuentas import construir_tool as _t_cuentas
from src.agent.tools.consultar_movimientos_cuenta import construir_tool as _t_mov_cuenta
from src.agent.tools.consultar_movimientos_tarjeta import construir_tool as _t_mov_tarjeta
from src.agent.tools.consultar_tarjetas import construir_tool as _t_tarjetas
from src.shared import auditoria


class _ClienteInerte:
    """Satisface cualquier protocolo de cliente; nunca se invoca (solo leemos `.name`)."""

    def __getattr__(self, _nombre):
        def _f(**_kwargs):
            return {}

        return _f


def _nombres_de_tools() -> set[str]:
    inerte = _ClienteInerte()
    return {
        _t_cuentas(inerte, jwt_usuario=None).name,
        _t_tarjetas(inerte, jwt_usuario=None).name,
        _t_mov_cuenta(inerte, jwt_usuario=None).name,
        _t_mov_tarjeta(inerte, jwt_usuario=None).name,
    }


def test_prompt_no_nombra_ninguna_tool():
    prompt = SYSTEM_PROMPT.lower()
    for nombre in _nombres_de_tools():
        assert nombre.lower() not in prompt, f"el prompt nombra la tool {nombre!r}"


def test_prompt_no_contiene_codigos_de_estado():
    prompt = SYSTEM_PROMPT.lower()
    for codigo in get_args(auditoria.Resultado):
        # Coincidencia por token delimitado para no castigar prosa natural (p. ej. 'ok').
        assert not re.search(
            rf"\b{re.escape(codigo)}\b", prompt
        ), f"el prompt contiene el código de estado {codigo!r}"
