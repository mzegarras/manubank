"""Contrato de la interacción de autorización del cliente ([019], INV-CA1-CA8).

Prueba `conducir_autorizacion` con E/S inyectada (sin stdin/navegador/espera real) y una secuencia de
resultados de `confirmar_pago`."""

from __future__ import annotations

from src.agent.autorizacion.interaccion_stepup import InteraccionIO, conducir_autorizacion

DOMINIOS = ("manubank.test",)
URL_OK = "https://auth.manubank.test/device?user_code=x"


def _requiere(url=URL_OK):
    return {
        "estado": "requiere_autorizacion",
        "mensaje": "",
        "datos": {"url": url, "dominio": "auth.manubank.test"},
    }


def _realizado():
    return {"estado": "pago_realizado", "mensaje": "", "datos": {"folio": "PAY-0001"}}


def _io(respuesta_sn=True):
    reg = {"abierto": [], "preguntas": 0, "impreso": []}

    def preguntar(_p):
        reg["preguntas"] += 1
        return respuesta_sn

    io = InteraccionIO(
        preguntar=preguntar,
        abrir=lambda u: reg["abierto"].append(u),
        imprimir=lambda m: reg["impreso"].append(m),
        dormir=lambda _s: None,
    )
    return io, reg


def _secuencia(respuestas):
    it = iter(respuestas)
    llamadas = {"n": 0}

    def invocar():
        llamadas["n"] += 1
        return next(it)

    return invocar, llamadas


def test_inv_ca3_declinar_no_abre_ni_hace_polling():
    io, reg = _io(respuesta_sn=False)
    invocar, llamadas = _secuencia([_requiere()])
    res = conducir_autorizacion(invocar, dominios=DOMINIOS, poll_seg=0, poll_max_seg=1, io=io)
    assert reg["abierto"] == []  # no se abrió el navegador
    assert llamadas["n"] == 1  # solo la llamada inicial, sin polling
    assert res["estado"] == "requiere_autorizacion"  # no se ejecutó el pago


def test_inv_ca1_url_no_permitida_se_cancela():
    io, reg = _io(respuesta_sn=True)
    invocar, llamadas = _secuencia([_requiere(url="http://atacante.test/x")])
    conducir_autorizacion(invocar, dominios=DOMINIOS, poll_seg=0, poll_max_seg=1, io=io)
    assert reg["abierto"] == []  # no se abre una URL no permitida
    assert llamadas["n"] == 1


def test_inv_ca2_allowlist_vacia_fail_closed():
    io, reg = _io(respuesta_sn=True)
    invocar, _ = _secuencia([_requiere()])
    conducir_autorizacion(invocar, dominios=(), poll_seg=0, poll_max_seg=1, io=io)
    assert reg["abierto"] == []


def test_inv_ca6_ca7_polling_hasta_terminal_sin_url_al_llm():
    io, reg = _io(respuesta_sn=True)
    # requiere → pendiente → pendiente → realizado
    invocar, llamadas = _secuencia(
        [
            _requiere(),
            {"estado": "pago_pendiente", "mensaje": "", "datos": {}},
            {"estado": "pago_pendiente", "mensaje": "", "datos": {}},
            _realizado(),
        ]
    )
    res = conducir_autorizacion(invocar, dominios=DOMINIOS, poll_seg=0, poll_max_seg=10, io=io)
    assert reg["abierto"] == [URL_OK]  # se abrió exactamente la URL validada
    assert res["estado"] == "pago_realizado"
    assert "url" not in res["datos"]  # la URL no llega al LLM (INV-CA7)
    assert llamadas["n"] == 4


def test_tope_de_espera_detiene_el_polling():
    io, _ = _io(respuesta_sn=True)
    # Siempre pendiente: debe parar al superar poll_max_seg (sin bucle infinito).
    invocar, llamadas = _secuencia(
        [_requiere()] + [{"estado": "pago_pendiente", "mensaje": "", "datos": {}}] * 50
    )
    res = conducir_autorizacion(invocar, dominios=DOMINIOS, poll_seg=1, poll_max_seg=2, io=io)
    assert res["estado"] == "pago_pendiente"
    assert llamadas["n"] <= 5  # acotado por el tope, no 50
