"""US3 / VIII / FR-009 / SC-005 [014]: un reintento de escritura no duplica el reclamo.

La resiliencia (reintentos/reconexión del bridge) reejecuta la MISMA llamada con los MISMOS
argumentos. Para la única operación de escritura (`presentar_reclamo`), el `token_confirmacion` es la
clave de idempotencia (token→folio, [013]): un reintento devuelve el **mismo folio** y no crea un
segundo reclamo. Aquí se ejerce esa idempotencia a nivel del MCP (lo que hace seguros los reintentos
del bridge): un segundo `presentar` con el mismo token replica el comprobante, sin duplicar.
"""

from __future__ import annotations

from tests.conftest import McpReclamosClientFake, emitir_jwt


def test_reintento_de_presentar_devuelve_el_mismo_folio(
    core_reclamos_demo, core_demo_movimientos_cuenta
):
    sub = next(iter(core_demo_movimientos_cuenta._movimientos))
    id_mov = core_demo_movimientos_cuenta._movimientos[sub][0].id_movimiento
    jwt = emitir_jwt(sub)
    cliente = McpReclamosClientFake(core_reclamos_demo)

    preparado = cliente.invocar(
        "preparar_reclamo_tool",
        {
            "jwt_usuario": jwt,
            "id_movimiento": id_mov,
            "motivo": "otro",
            "descripcion": "cargo no reconocido",
        },
    )
    token = preparado["token_confirmacion"]
    assert token  # preparar emitió el token de confirmación

    primera = cliente.invocar(
        "presentar_reclamo_tool", {"jwt_usuario": jwt, "token_confirmacion": token}
    )
    # El reintento repite la MISMA llamada (mismo token): replay idempotente.
    reintento = cliente.invocar(
        "presentar_reclamo_tool", {"jwt_usuario": jwt, "token_confirmacion": token}
    )

    assert primera["resultado"] == "reclamo_creado"
    assert reintento == primera  # mismo comprobante → mismo folio
    # No se duplicó el reclamo en el core.
    total = sum(len(v) for v in core_reclamos_demo.reclamos_por_sub.values())
    assert total == 1
