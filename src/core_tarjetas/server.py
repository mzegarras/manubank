"""Core de Tarjetas [031] — servidor HTTP (FastAPI + uvicorn). Espejo recortado de `core_cuentas/server.py`.

Contrato: `specs/031-core-tarjetas/contracts/core-tarjetas.http.md`. Implementa EXACTAMENTE lo que
`src/mcp_tarjetas/clients/core_tarjetas.py::CoreTarjetasHttp` consume (drop-in, FR-014):

  GET  /tarjetas              → lista de tarjetas del `sub`
  GET  /tarjetas/movimientos  → movimientos del mes

Servicio INTERNO (Principio X): sin puerto de host, NO target del Gateway, solo alcanzable por el MCP de
tarjetas en red privada. Verifica el token delegado OBO como resource server (aud=manubank-core-tarjetas
+ scope) ANTES de la lógica, fail-closed; gated por `MANUBANK_APP_TOKEN_AUDIENCE` (sin ella, modo prueba).
De **solo lectura**: no hay endpoints de escritura. Inicialización PEREZOSA (no en import).
"""

from __future__ import annotations

import contextlib
import os
import threading
from datetime import UTC, datetime

from fastapi import FastAPI, Header, HTTPException, Query

from src.core_tarjetas import db, seed, seguridad
from src.core_tarjetas.repositorio import Repositorio
from src.shared import auditoria
from src.shared.config import cargar_config
from src.shared.seguridad.contexto import ContextoInvalido
from src.shared.seguridad.verificacion import ScopeInsuficiente

app = FastAPI(title="Core de Tarjetas ManuBank", version="0.1.0")

_estado: dict = {}
_lock_init = threading.Lock()


def _inicializar() -> None:
    """Idempotente y perezosa: abre BD, crea esquema, siembra (si vacía) y construye repo/verificador.
    Lee la config fresca (testeable: `reiniciar()` permite cambiar el entorno entre pruebas)."""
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
        _estado["repo"] = Repositorio(con)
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


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1]
    return None


def _ctx(authorization: str | None, scope: str):
    """Verificación resource-server (INV-CT2). 403 si falta scope; 401 en el resto (incl. aud ajena)."""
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


@app.get("/tarjetas")
def get_tarjetas(
    tipo: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
) -> list[dict]:
    ctx = _ctx(authorization, "core:tarjetas:leer")
    tarjetas = _repo().tarjetas_del_sub(ctx.sub, tipo=tipo)
    auditoria.registrar(
        contexto=ctx,
        operacion="core.consultar_tarjetas",
        resultado="ok" if tarjetas else "sin_tarjetas",
        num_items=len(tarjetas),
        timestamp=_now_iso(),
        capacidad="core:tarjetas:leer",
    )
    return [t.model_dump(mode="json") for t in tarjetas]


@app.get("/tarjetas/movimientos")
def get_movimientos(
    anio: int = Query(...),
    mes: int = Query(..., ge=1, le=12),
    tipo: str | None = Query(default=None),
    numero: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
) -> list[dict]:
    ctx = _ctx(authorization, "core:tarjetas:movimientos:leer")
    movs = _repo().movimientos_del_sub(ctx.sub, anio=anio, mes=mes, tipo=tipo, numero=numero)
    auditoria.registrar(
        contexto=ctx,
        operacion="core.consultar_movimientos_tarjeta",
        resultado="ok" if movs else "sin_movimientos",
        num_items=len(movs),
        timestamp=_now_iso(),
        periodo=f"{anio:04d}-{mes:02d}",
        capacidad="core:tarjetas:movimientos:leer",
    )
    return [m.model_dump(mode="json") for m in movs]


if __name__ == "__main__":
    import uvicorn

    # Fail-closed de arranque ([017]): construir el verificador aborta si no hay verificación
    # configurada fuera de modo prueba (ConfiguracionInsegura) ⇒ el servicio NO arranca.
    _inicializar()
    uvicorn.run(
        app,
        host=os.getenv("MANUBANK_CORE_HOST", "0.0.0.0"),
        port=int(os.getenv("MANUBANK_CORE_PORT", "9001")),
    )
