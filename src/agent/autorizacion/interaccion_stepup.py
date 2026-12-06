"""Interacción de autorización step-up en el CLIENTE ([019], research D6 / contracts/cliente-autorizacion.md).

Es **código de cliente**, no del LLM. Ante el estado `requiere_autorizacion` que devuelve
`confirmar_pago`, aquí se (1) valida la URL (HTTPS + allowlist), (2) pide permiso al usuario `[s/N]`,
(3) abre el navegador (+QR en remoto) y (4) hace *polling* de `confirmar_pago` hasta un estado terminal.

La **URL nunca se expone al LLM** (INV-CA7): la consume este módulo; el LLM solo ve el resultado
terminal. "Abrir la URL" NO equivale a aprobar (INV-CA5): solo un estado terminal del *polling* lo hace.

Las dependencias de E/S (preguntar, abrir navegador, imprimir, dormir) son **inyectables**
(`InteraccionIO`) para pruebas deterministas sin stdin/navegador/espera real.
"""

from __future__ import annotations

import time
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass

from src.shared.seguridad.url_allowlist import validar_url_autorizacion

# Estados terminales de `confirmar_pago`: detienen el *polling* y se devuelven al LLM.
_TERMINALES = {
    "pago_realizado",
    "pago_rechazado",
    "pago_expirado",
    "no_pertenece",
    "no_autenticado",
    "error_origen",
}


def _preguntar_sn(prompt: str) -> bool:
    try:
        return input(prompt).strip().lower() in {"s", "si", "sí", "y", "yes"}
    except (EOFError, KeyboardInterrupt):
        return False


@dataclass
class InteraccionIO:
    """E/S inyectable del cliente (defaults reales; dobles en pruebas)."""

    preguntar: Callable[[str], bool] = _preguntar_sn
    abrir: Callable[[str], object] = webbrowser.open
    imprimir: Callable[[str], None] = print
    dormir: Callable[[float], None] = time.sleep
    remota: bool = False  # sesión remota ⇒ también se imprime un QR (si hay dependencia)


def _mostrar_qr(url: str, io: InteraccionIO) -> None:
    """Imprime un QR ASCII de la URL en sesión remota. Degradable: si falta `qrcode`, no hace nada."""
    if not io.remota:
        return
    try:
        import qrcode  # dependencia opcional (D7)
    except ImportError:
        return
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make()
    qr.print_ascii(out=_Escritor(io.imprimir))


@dataclass
class _Escritor:
    """Adapta `imprimir(str)` a un objeto con `.write()` para `qrcode.print_ascii`."""

    imprimir: Callable[[str], None]

    def write(self, s: str) -> None:
        s = s.rstrip("\n")
        if s:
            self.imprimir(s)

    def flush(self) -> None:  # qrcode llama flush()
        pass


def conducir_autorizacion(
    invocar: Callable[[], dict],
    *,
    dominios: tuple[str, ...] | list[str],
    poll_seg: float,
    poll_max_seg: float,
    io: InteraccionIO | None = None,
) -> dict:
    """Conduce el flujo de autorización y devuelve el resultado **terminal** de `confirmar_pago`.

    `invocar` ejecuta una llamada a `confirmar_pago` (mismo `payment_id`) y devuelve su
    `{estado, mensaje, datos}`. Se llama una vez para obtener la URL y luego en cada *poll*.
    """
    io = io or InteraccionIO()
    res = invocar()
    if res.get("estado") != "requiere_autorizacion":
        return res  # p. ej. ya terminal (pago_realizado replay) o un error: nada que autorizar

    datos = res.get("datos", {})
    url = datos.get("url", "")
    dominio = datos.get("dominio", "") or url

    # INV-CA1/CA2: validar HTTPS + allowlist en el cliente (defensa en profundidad). Fail-closed.
    if not validar_url_autorizacion(url, dominios):
        io.imprimir("No se pudo validar el enlace de autorización; operación cancelada.")
        return res

    # INV-CA3: pedir permiso. Declinar ⇒ no se abre ni se hace polling (no se ejecuta el pago).
    if not io.preguntar(
        f"Se requiere autorizar el pago en {dominio}. ¿Abrir en el navegador? [s/N] "
    ):
        io.imprimir("Autorización cancelada por el usuario.")
        return res

    # INV-CA4: abrir el navegador e imprimir la URL completa (+QR en remoto).
    io.abrir(url)
    io.imprimir(f"Abre este enlace para autorizar el pago: {url}")
    _mostrar_qr(url, io)

    # INV-CA6: polling hasta estado terminal o tope de espera.
    esperado = 0.0
    while True:
        res = invocar()
        estado = res.get("estado")
        if estado in _TERMINALES:
            return res
        if esperado >= poll_max_seg:
            io.imprimir("Se agotó el tiempo de espera de la autorización.")
            return res
        io.imprimir("Esperando aprobación...")
        io.dormir(poll_seg)
        esperado += poll_seg
