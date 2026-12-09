"""Contrato del borde de pagos [030] (INV-030-7/8/9): relay fino al core, superficie mínima tras nginx,
y NO es target del Gateway de agentes. Sin red: se monkeypatchea `httpx.post` del borde."""

from __future__ import annotations

from pathlib import Path

import yaml
from fastapi.testclient import TestClient

import src.pagos_borde.server as borde

_RAIZ = Path(__file__).resolve().parents[2]


class _Resp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def test_pagar_relaya_al_core_y_muestra_detalle_enmascarado(monkeypatch):
    # [030] GET /pagar relaya a core autorizacion y muestra importe + beneficiario ENMASCARADO (FR-005).
    def fake_post(url, **kwargs):
        assert url.endswith("/cuentas/pagos/reservas/pay_1/autorizacion")
        return _Resp(
            200,
            {
                "authorize_url": "https://keycloak.test/auth?request_uri=x",
                "importe": "500.00",
                "moneda": "PEN",
                "beneficiario_masked": "*** 4321",
            },
        )

    monkeypatch.setattr(borde.httpx, "post", fake_post)
    r = TestClient(borde.app).get("/pagar/pay_1")
    assert r.status_code == 200
    assert "*** 4321" in r.text and "500.00" in r.text  # consentimiento informado
    assert "0099-8877-6655-4321" not in r.text  # nunca el beneficiario en claro (INV-030-8)


def test_callback_relaya_vuelta_y_muestra_resultado(monkeypatch):
    def fake_post(url, **kwargs):
        assert url.endswith("/cuentas/pagos/autorizacion/vuelta")
        return _Resp(200, {"resultado": "aprobado"})

    monkeypatch.setattr(borde.httpx, "post", fake_post)
    r = TestClient(borde.app).get("/callback", params={"code": "c", "state": "s", "iss": "i"})
    assert r.status_code == 200 and "aprobado" in r.text.lower()


def test_nginx_expone_solo_dos_rutas_publicas():
    # [030] INV-030-7: nginx enruta SOLO /pagar/{id} y /callback; el resto ⇒ 404 (superficie mínima).
    conf = (_RAIZ / "src/pagos_borde/nginx/nginx.conf").read_text(encoding="utf-8")
    assert "location ~ ^/pagar/[^/]+$" in conf
    assert "location = /callback" in conf
    assert "location / { return 404; }" in conf


def test_borde_no_es_target_del_gateway():
    # [030] INV-030-9: el borde de pagos NO es un target MCP del Gateway de agentes.
    cfg = yaml.safe_load((_RAIZ / "gateway/agentgateway/config.yaml").read_text(encoding="utf-8"))
    blob = yaml.safe_dump(cfg)
    assert "pagos-borde" not in blob and "pagos.manubank.test" not in blob
