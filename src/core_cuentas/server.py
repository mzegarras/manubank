"""Core de Cuentas [021] — servidor HTTP (FastAPI + uvicorn).

Contrato: `specs/021-core-cuentas-fastapi/contracts/core-cuentas.http.md`. Implementa EXACTAMENTE lo
que `src/mcp_cuentas/clients/core_cuentas.py::CoreCuentasHttp` consume (drop-in, FR-025):

  GET  /cuentas                                     → lista de cuentas del `sub`
  GET  /cuentas/movimientos                         → movimientos del mes
  POST /cuentas/pagos/reservas                      → registrar reserva (409 = fondos insuficientes)
  POST /cuentas/pagos/reservas/{payment_id}/captura → capturar (409 = fondos insuficientes)
  POST /cuentas/pagos/reservas/{payment_id}/cancelacion → cancelar (idempotente)

Servicio INTERNO (Principio X): sin puerto de host, NO target del Gateway, solo alcanzable por el MCP de
cuentas en red privada. Verifica el token delegado OBO como resource server (aud=manubank-core + scope)
ANTES de la lógica, fail-closed; gated por `MANUBANK_APP_TOKEN_AUDIENCE` (sin ella, modo prueba).
Inicialización PEREZOSA (no en import): abre la BD, crea el esquema y siembra en el primer uso/arranque.
"""

from __future__ import annotations

import contextlib
import os
import threading
from datetime import UTC, datetime

from fastapi import FastAPI, Header, HTTPException, Query

from src.core_cuentas import db, seed, seguridad
from src.core_cuentas.cliente_oidc import (
    AutorizacionNoDisponible,
    ClienteOIDCFake,
    ClienteOIDCHttp,
)
from src.core_cuentas.models import ReservaIn, VueltaIn
from src.core_cuentas.repositorio import Repositorio
from src.core_cuentas.servicio import FondosInsuficientes, OperacionInvalida, Servicio
from src.shared import auditoria
from src.shared.config import cargar_config
from src.shared.seguridad.contexto import ContextoDeSeguridad, ContextoInvalido
from src.shared.seguridad.verificacion import ScopeInsuficiente

app = FastAPI(title="Core de Cuentas ManuBank", version="0.1.0")

_estado: dict = {}
_lock_init = threading.Lock()


def _inicializar() -> None:
    """Idempotente y perezosa: abre BD, crea esquema, siembra (si vacía) y construye repo/servicio/
    verificador. Lee la config fresca (testeable: `reiniciar()` permite cambiar el entorno entre pruebas).
    """
    if _estado:
        return
    with _lock_init:
        if _estado:
            return
        config = cargar_config()
        con = db.conectar()
        db.crear_esquema(con)
        if os.getenv("MANUBANK_CORE_SEED", "true").lower() in ("1", "true", "yes"):
            seed.sembrar_si_vacia(con)
        repo = Repositorio(con)
        ttl = int(os.getenv("MANUBANK_CORE_RESERVA_TTL_SEGUNDOS", "600"))
        # [030] Cliente OAuth del step-up: real contra Keycloak si hay client_id + credencial (secreto o
        # clave) + issuer; si no, AS fake (demo offline). El `iss` esperado del callback es el issuer del realm.
        _cred = config.pago_cliente_secret or config.pago_cliente_clave_path
        if config.pago_cliente_id and _cred and config.oidc_issuer:
            clave = None
            if config.pago_cliente_clave_path:
                from pathlib import Path

                clave = Path(config.pago_cliente_clave_path).read_text(encoding="utf-8")
            oidc = ClienteOIDCHttp(
                issuer=config.oidc_issuer,
                jwks_url=config.jwks_url_efectiva or "",
                client_id=config.pago_cliente_id,
                redirect_uri=config.pago_redirect_uri or "",
                client_secret=config.pago_cliente_secret,
                clave_privada_pem=clave,
            )
        else:
            oidc = ClienteOIDCFake(
                issuer=config.oidc_issuer or "https://keycloak.test/realms/manubank"
            )
        _estado["repo"] = repo
        _estado["servicio"] = Servicio(
            repo,
            ttl_seg=ttl,
            cliente_oidc=oidc,
            issuer_esperado=config.oidc_issuer,
            acr_exigido=config.pago_acr_exigido,
            auth_ttl_seg=config.pago_auth_ttl_segundos,
        )
        _estado["verificador"] = seguridad.construir_verificador(config)
        _estado["exigir_obo"] = config.app_token_audience is not None


def reiniciar() -> None:
    """Hook de pruebas: cierra la conexión y limpia los singletons para reinicializar con nuevo entorno."""
    with _lock_init:
        repo = _estado.get("repo")
        if repo is not None:
            with contextlib.suppress(Exception):  # best-effort: cerrar la conexión al reiniciar
                repo.con.close()
        _estado.clear()


def _repo() -> Repositorio:
    _inicializar()
    return _estado["repo"]


def _servicio() -> Servicio:
    _inicializar()
    return _estado["servicio"]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1]
    return None


def _ctx(authorization: str | None, scope: str) -> ContextoDeSeguridad:
    """Verificación resource-server (INV-CR1..CR3). 403 si falta scope; 401 en el resto (incl. aud ajena)."""
    _inicializar()
    try:
        return seguridad.verificar_acceso(
            _bearer(authorization),
            scope=scope,
            verificador=_estado["verificador"],
            exigir_obo=_estado["exigir_obo"],
        )
    except ScopeInsuficiente as exc:
        raise HTTPException(status_code=403, detail="SCOPE_INSUFICIENTE") from exc
    except ContextoInvalido as exc:  # incluye AudienciaInvalida → 401 (anti passthrough)
        raise HTTPException(status_code=401, detail="NO_AUTENTICADO") from exc


# ---- Consultas (US1/US2) ----------------------------------------------------


@app.get("/cuentas")
def get_cuentas(
    tipo: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
) -> list[dict]:
    ctx = _ctx(authorization, "core:cuentas:leer")
    cuentas = _repo().cuentas_del_sub(ctx.sub, tipo=tipo)
    auditoria.registrar(
        contexto=ctx,
        operacion="core.consultar_cuentas",
        resultado="ok" if cuentas else "sin_cuentas",
        num_items=len(cuentas),
        timestamp=_now_iso(),
        capacidad="core:cuentas:leer",
    )
    return [c.model_dump(mode="json") for c in cuentas]


@app.get("/cuentas/movimientos")
def get_movimientos(
    anio: int = Query(...),
    mes: int = Query(..., ge=1, le=12),
    tipo: str | None = Query(default=None),
    numero: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
) -> list[dict]:
    ctx = _ctx(authorization, "core:cuentas:movimientos:leer")
    movs = _repo().movimientos_del_sub(ctx.sub, anio=anio, mes=mes, tipo=tipo, numero=numero)
    auditoria.registrar(
        contexto=ctx,
        operacion="core.consultar_movimientos",
        resultado="ok" if movs else "sin_movimientos",
        num_items=len(movs),
        timestamp=_now_iso(),
        periodo=f"{anio:04d}-{mes:02d}",
        capacidad="core:cuentas:movimientos:leer",
    )
    return [m.model_dump(mode="json") for m in movs]


# ---- Pago: reserva / captura / cancelación (US3/US4) ------------------------


@app.post("/cuentas/pagos/reservas")
def post_reserva(
    cuerpo: ReservaIn,
    authorization: str | None = Header(default=None),
) -> dict:
    ctx = _ctx(authorization, "core:pagos:registrar")
    try:
        ref = _servicio().registrar(sub=ctx.sub, datos=cuerpo)
    except FondosInsuficientes as exc:
        auditoria.registrar(
            contexto=ctx,
            operacion="core.registrar_reserva",
            resultado="fondos_insuficientes",
            num_items=0,
            timestamp=_now_iso(),
            capacidad="core:pagos:registrar",
        )
        raise HTTPException(status_code=409, detail="FONDOS_INSUFICIENTES") from exc
    except OperacionInvalida as exc:
        raise HTTPException(status_code=exc.codigo, detail="OPERACION_INVALIDA") from exc
    auditoria.registrar(
        contexto=ctx,
        operacion="core.registrar_reserva",
        resultado="reserva_registrada",
        num_items=1,
        timestamp=_now_iso(),
        referencia=ref,
        capacidad="core:pagos:registrar",
    )
    return {"reserva_ref": ref}


@app.post("/cuentas/pagos/reservas/{payment_id}/captura")
def post_captura(
    payment_id: str,
    authorization: str | None = Header(default=None),
) -> dict:
    ctx = _ctx(authorization, "core:pagos:capturar")
    try:
        folio = _servicio().capturar(sub=ctx.sub, payment_id=payment_id)
    except FondosInsuficientes as exc:
        auditoria.registrar(
            contexto=ctx,
            operacion="core.capturar_pago",
            resultado="fondos_insuficientes",
            num_items=0,
            timestamp=_now_iso(),
            capacidad="core:pagos:capturar",
        )
        raise HTTPException(status_code=409, detail="FONDOS_INSUFICIENTES") from exc
    except OperacionInvalida as exc:
        raise HTTPException(status_code=exc.codigo, detail="OPERACION_INVALIDA") from exc
    auditoria.registrar(
        contexto=ctx,
        operacion="core.capturar_pago",
        resultado="pago_realizado",
        num_items=1,
        timestamp=_now_iso(),
        referencia=folio,
        capacidad="core:pagos:capturar",
    )
    return {"folio": folio}


@app.post("/cuentas/pagos/reservas/{payment_id}/cancelacion")
def post_cancelacion(
    payment_id: str,
    authorization: str | None = Header(default=None),
) -> dict:
    ctx = _ctx(authorization, "core:pagos:cancelar")
    _servicio().cancelar(sub=ctx.sub, payment_id=payment_id)
    auditoria.registrar(
        contexto=ctx,
        operacion="core.cancelar_reserva",
        resultado="ok",
        num_items=0,
        timestamp=_now_iso(),
        capacidad="core:pagos:cancelar",
    )
    return {"estado": "cerrada"}


# ---- Step-up por enlace [030]: el banco como cliente OAuth -------------------


@app.post("/cuentas/pagos/reservas/{payment_id}/autorizacion")
def post_autorizacion(payment_id: str) -> dict:
    """[030] Inicia la autorización fuerte (lo llama el BORDE, no un usuario). El `payment_id` es una
    capacidad opaca; no se exige identidad aquí (la del dueño se verifica en la vuelta). Devuelve la URL de
    Keycloak + el detalle enmascarado para la página del banco. Auditoría sin PII. Tramo borde→core relajado
    en el demo (SEC-020, como MCP→core SEC-017)."""
    _inicializar()
    try:
        datos = _servicio().iniciar_autorizacion(payment_id=payment_id)
    except OperacionInvalida as exc:
        raise HTTPException(status_code=exc.codigo, detail="OPERACION_INVALIDA") from exc
    except AutorizacionNoDisponible as exc:
        # El authorization server (PAR) no respondió / rechazó. Log del motivo real, sin 500 opaco.
        raise HTTPException(status_code=502, detail=f"AS_NO_DISPONIBLE: {exc}") from exc
    auditoria.registrar(
        contexto=None,
        operacion="core.iniciar_autorizacion",
        resultado="ok",
        num_items=0,
        timestamp=_now_iso(),
        capacidad="core:pagos:autorizar",
    )
    return datos


@app.post("/cuentas/pagos/autorizacion/vuelta")
def post_vuelta(cuerpo: VueltaIn) -> dict:
    """[030] Procesa la vuelta de la aprobación (lo llama el BORDE, no un usuario): resuelve por `state`
    (no por identidad del llamante) y verifica token/binding/`sub`==dueño/`acr`/`iss`/un-solo-uso; si todo
    coincide, autoriza+captura atómico. Devuelve SOLO el resultado. Tramo borde→core relajado (SEC-020).
    """
    _inicializar()
    resultado = _servicio().procesar_vuelta(code=cuerpo.code, state=cuerpo.state, iss=cuerpo.iss)
    auditoria.registrar(
        contexto=None,
        operacion="core.procesar_vuelta",
        resultado="pago_realizado" if resultado == "aprobado" else "pago_rechazado",
        num_items=0,
        timestamp=_now_iso(),
        capacidad="core:pagos:autorizar",
    )
    return {"resultado": resultado}


@app.get("/cuentas/pagos/reservas/{payment_id}")
def get_reserva(
    payment_id: str,
    authorization: str | None = Header(default=None),
) -> dict:
    """[030] Estado de la reserva del dueño para el *polling* del MCP. 404 si ajena/inexistente."""
    ctx = _ctx(authorization, "core:pagos:leer")
    estado = _servicio().estado_reserva(sub=ctx.sub, payment_id=payment_id)
    if estado is None:
        raise HTTPException(status_code=404, detail="NO_ENCONTRADA")
    return estado


if __name__ == "__main__":
    import uvicorn

    # Fail-closed de arranque (T009/[017]): construir el verificador aborta si no hay verificación
    # configurada fuera de modo prueba (ConfiguracionInsegura) ⇒ el servicio NO arranca.
    _inicializar()
    uvicorn.run(
        app,
        host=os.getenv("MANUBANK_CORE_HOST", "0.0.0.0"),
        port=int(os.getenv("MANUBANK_CORE_PORT", "9004")),
    )
