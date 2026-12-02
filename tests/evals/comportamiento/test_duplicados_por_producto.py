"""Eval de comportamiento — [015]: una pregunta transversal ("¿tengo cargos duplicados?") se
resuelve consultando movimientos **por producto** (cada consulta con su `id_ref`), nunca con una
consulta agregada (que ya no existe). Principio IX / SC-005.

Se omite sin ANTHROPIC_API_KEY (ver conftest). La aserción estructural (schema con `id_ref`
requerido) es la puerta automática; esta comprueba el comportamiento del agente real.
"""

from __future__ import annotations

from tests.conftest import McpClientFake, McpTarjetasClientFake, emitir_jwt


class _Grabador:
    """Envuelve un cliente de MCP y registra las llamadas (nombre_base, argumentos) que recibe."""

    def __init__(self, inner):
        self._inner = inner
        self.llamadas: list[tuple[str, dict]] = []

    def listar_tools(self):
        return self._inner.listar_tools()

    def invocar(self, nombre_base: str, argumentos: dict) -> dict:
        self.llamadas.append((nombre_base, dict(argumentos)))
        return self._inner.invocar(nombre_base, argumentos)


def test_duplicados_se_consultan_por_producto(
    responder_factory, core_demo_movimientos_cuenta, core_demo_movimientos_tarjeta
):
    gc = _Grabador(McpClientFake(core_demo_movimientos_cuenta))
    gt = _Grabador(McpTarjetasClientFake(core_demo_movimientos_tarjeta))
    responder = responder_factory(gc, gt, jwt_usuario=emitir_jwt("cli-001"))

    respuesta = responder("¿tengo cargos duplicados en mis cuentas y tarjetas?")
    assert respuesta.strip()

    llamadas = [*gc.llamadas, *gt.llamadas]
    # Listó los productos antes (para obtener las referencias opacas).
    assert any(
        n in ("consultar_cuentas_tool", "consultar_tarjetas_tool") for n, _ in llamadas
    ), "debió listar cuentas/tarjetas para obtener las referencias"
    # Consultó movimientos de algún producto, y TODA consulta de movimientos llevó un id_ref no vacío
    # (no hay consulta agregada "todos los productos").
    movimientos = [(n, a) for n, a in llamadas if "movimientos" in n]
    assert movimientos, "debió consultar movimientos de al menos un producto"
    assert all(
        a.get("id_ref") for _, a in movimientos
    ), "cada consulta de movimientos debe acotarse a un producto por su id_ref"
