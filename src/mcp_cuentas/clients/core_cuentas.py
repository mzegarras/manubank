"""Cliente del core bancario (T014).

Obtiene las cuentas del cliente autenticado usando el JWT del usuario (pertenencia
aguas arriba, Principio III / INV-M2). La identidad NUNCA se recibe por parámetro: el
core resuelve el `sub` a partir del JWT que se le reenvía.

Incluye una implementación en memoria (`CoreCuentasFake`) para entorno de prueba y
demo, y una HTTP (`CoreCuentasHttp`) para el core real.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

import httpx

from src.mcp_cuentas.models import Cuenta, EstadoCuenta, MovimientoCuenta, TipoCuenta
from src.shared.identificadores import normalizar_numero


@dataclass
class _ReservaFake:
    """[020] Reserva en memoria del core fake (fuente de verdad durable; sin hold de fondos)."""

    payment_id: str
    reserva_ref: str
    origen: str
    beneficiario: str
    importe: Decimal
    moneda: str
    concepto: str
    estado: str = "registrada"  # registrada | capturada | cerrada
    folio: str | None = None


class CoreNoDisponible(Exception):
    """El core no respondió o devolvió un error — se traduce a `error_origen`."""


class FondosInsuficientes(Exception):
    """[020] La cuenta origen no cubre el importe. NO es un fallo del core (no es `error_origen`):
    el handler lo mapea a `fondos_insuficientes`."""


class CoreCuentasClient(Protocol):
    def cuentas_del_usuario(
        self, *, jwt_usuario: str, tipo: TipoCuenta | None = None
    ) -> list[Cuenta]: ...

    def movimientos_de_cuenta(
        self,
        *,
        jwt_usuario: str,
        anio: int,
        mes: int,
        tipo: TipoCuenta | None = None,
        numero: str | None = None,
    ) -> list[MovimientoCuenta]: ...

    def pagar(
        self,
        *,
        jwt_usuario: str,
        token_transaccion: str,
        origen: str,
        beneficiario: str,
        importe: Decimal,
        moneda: str,
        concepto: str,
        clave_idempotencia: str,
    ) -> str:
        """[019] Ejecuta un pago ya AUTORIZADO (token de transacción del step-up) y devuelve el folio.

        `clave_idempotencia` (derivada del `payment_id`) garantiza que un reintento con la misma clave
        NO produzca un segundo cargo: devuelve el mismo folio (INV-MP4).
        """
        ...

    def registrar(
        self,
        *,
        jwt_usuario: str,
        payment_id: str,
        origen: str,
        beneficiario: str,
        importe: Decimal,
        moneda: str,
        concepto: str,
    ) -> str:
        """[020] Registra el pago como RESERVA (fuente de verdad durable) y devuelve `reserva_ref`.

        Valida pertenencia del origen y **fondos** (`saldo_disponible >= importe`) **sin retener/hold**
        (research D3). Idempotente por `payment_id`: registrar de nuevo devuelve la misma `reserva_ref`.
        Fondos insuficientes ⇒ `FondosInsuficientes`. NUNCA mueve dinero (INV-M-R*).
        """
        ...

    def capturar(self, *, jwt_usuario: str, payment_id: str, token_transaccion: str) -> str:
        """[020] Captura la reserva de `payment_id` ejecutando con la instrucción GUARDADA (INV-020-3):
        no recibe importe/beneficiario. Idempotente (mismo folio). Requiere token de transacción no vacío.
        Reserva cerrada ⇒ `CoreNoDisponible`; fondos ya insuficientes (carrera, D3) ⇒ `FondosInsuficientes`.
        """
        ...

    def cancelar(self, *, jwt_usuario: str, payment_id: str) -> None:
        """[020] Cierra la reserva de `payment_id` (terminal, no capturable). Idempotente y best-effort;
        sin fondos retenidos no hay importe que devolver (INV-M-X*)."""
        ...


class CoreCuentasHttp:
    """Implementación real: llama al core por red privada.

    [021] **Transporte de credencial elevable a OBO** (única excepción de FR-025): si se inyecta
    `delegado` (un `ProveedorTokenDelegado`), adjunta un **token delegado** `aud=manubank-core` con el
    **scope de la capacidad** en `Authorization` (reemplaza el JWT de usuario crudo que se enviaba);
    sin `delegado`, envía el `jwt_usuario` tal cual (modo prueba/relajado, como hasta hoy). `http`
    inyectable (p. ej. el `TestClient` del core en pruebas). El mapeo de errores se conserva
    (409→`FondosInsuficientes`; resto→`CoreNoDisponible`) para el drop-in (research.md D7).
    """

    # Scopes por capacidad (mínimo privilegio, Principio X). Ver contracts/core-cuentas.http.md §0.
    _SCOPE_CUENTAS = "core:cuentas:leer"
    _SCOPE_MOVIMIENTOS = "core:cuentas:movimientos:leer"
    _SCOPE_REGISTRAR = "core:pagos:registrar"
    _SCOPE_CAPTURAR = "core:pagos:capturar"
    _SCOPE_CANCELAR = "core:pagos:cancelar"

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 5.0,
        http=None,
        delegado=None,
        core_audiencia: str = "manubank-core",
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._http = http  # objeto estilo httpx con .get/.post; None ⇒ httpx perezoso
        self._delegado = delegado
        self._core_audiencia = core_audiencia

    def _cliente(self):
        if self._http is not None:
            return self._http
        return httpx

    def _auth(self, jwt_usuario: str, scope: str) -> str:
        """Bearer a presentar al core: token delegado OBO (si hay `delegado`) o el JWT crudo."""
        if self._delegado is None:
            return jwt_usuario
        from src.shared.seguridad.token_exchange import TokenDelegadoNoDisponible

        try:
            return self._delegado.token(
                subject_token=jwt_usuario, audience=self._core_audiencia, scope=scope
            )
        except TokenDelegadoNoDisponible as exc:
            raise CoreNoDisponible(str(exc)) from exc

    def cuentas_del_usuario(
        self, *, jwt_usuario: str, tipo: TipoCuenta | None = None
    ) -> list[Cuenta]:
        try:
            # La credencial identifica al usuario; el core devuelve SOLO sus cuentas.
            resp = self._cliente().get(
                f"{self._base_url}/cuentas",
                headers={"Authorization": f"Bearer {self._auth(jwt_usuario, self._SCOPE_CUENTAS)}"},
                params={"tipo": tipo.value} if tipo else None,
                timeout=self._timeout,
            )
            resp.raise_for_status()
            datos = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc
        return [Cuenta.model_validate(c) for c in datos]

    def movimientos_de_cuenta(
        self,
        *,
        jwt_usuario: str,
        anio: int,
        mes: int,
        tipo: TipoCuenta | None = None,
        numero: str | None = None,
    ) -> list[MovimientoCuenta]:
        try:
            # `numero` acota (opcional) a una cuenta concreta ya validada como propia ([005]).
            resp = self._cliente().get(
                f"{self._base_url}/cuentas/movimientos",
                headers={
                    "Authorization": f"Bearer {self._auth(jwt_usuario, self._SCOPE_MOVIMIENTOS)}"
                },
                params={
                    "anio": anio,
                    "mes": mes,
                    **({"tipo": tipo.value} if tipo else {}),
                    **({"numero": numero} if numero else {}),
                },
                timeout=self._timeout,
            )
            resp.raise_for_status()
            datos = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc
        return [MovimientoCuenta.model_validate(m) for m in datos]

    def pagar(
        self,
        *,
        jwt_usuario: str,
        token_transaccion: str,
        origen: str,
        beneficiario: str,
        importe: Decimal,
        moneda: str,
        concepto: str,
        clave_idempotencia: str,
    ) -> str:
        # [019] Pago directo legacy: el core [021] NO expone este endpoint (FR-025b, código muerto).
        try:
            resp = self._cliente().post(
                f"{self._base_url}/cuentas/pagos",
                headers={
                    "Authorization": f"Bearer {self._auth(jwt_usuario, self._SCOPE_REGISTRAR)}",
                    "X-Transaction-Token": token_transaccion,
                    "Idempotency-Key": clave_idempotencia,
                },
                json={
                    "origen": origen,
                    "beneficiario": beneficiario,
                    "importe": str(importe),
                    "moneda": moneda,
                    "concepto": concepto,
                },
                timeout=self._timeout,
            )
            resp.raise_for_status()
            datos = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc
        return str(datos["folio"])

    def registrar(
        self,
        *,
        jwt_usuario: str,
        payment_id: str,
        origen: str,
        beneficiario: str,
        importe: Decimal,
        moneda: str,
        concepto: str,
    ) -> str:
        # [020] Registra la reserva (valida fondos, sin hold) idempotente por payment_id.
        try:
            resp = self._cliente().post(
                f"{self._base_url}/cuentas/pagos/reservas",
                headers={
                    "Authorization": f"Bearer {self._auth(jwt_usuario, self._SCOPE_REGISTRAR)}",
                    "Idempotency-Key": payment_id,
                },
                json={
                    "payment_id": payment_id,
                    "origen": origen,
                    "beneficiario": beneficiario,
                    "importe": str(importe),
                    "moneda": moneda,
                    "concepto": concepto,
                },
                timeout=self._timeout,
            )
            if resp.status_code == 409:  # el core señala fondos insuficientes
                raise FondosInsuficientes(payment_id)
            resp.raise_for_status()
            datos = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc
        return str(datos["reserva_ref"])

    def capturar(self, *, jwt_usuario: str, payment_id: str, token_transaccion: str) -> str:
        # [020] Captura por payment_id; el core ejecuta con la instrucción reservada (INV-020-3).
        if not token_transaccion:
            raise CoreNoDisponible("captura sin token de transacción")
        try:
            resp = self._cliente().post(
                f"{self._base_url}/cuentas/pagos/reservas/{payment_id}/captura",
                headers={
                    "Authorization": f"Bearer {self._auth(jwt_usuario, self._SCOPE_CAPTURAR)}",
                    "X-Transaction-Token": token_transaccion,
                    "Idempotency-Key": payment_id,
                },
                timeout=self._timeout,
            )
            if resp.status_code == 409:
                raise FondosInsuficientes(payment_id)
            resp.raise_for_status()
            datos = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc
        return str(datos["folio"])

    def cancelar(self, *, jwt_usuario: str, payment_id: str) -> None:
        # [020] Cierre best-effort de la reserva; un error no debe enmascarar el resultado principal.
        try:
            resp = self._cliente().post(
                f"{self._base_url}/cuentas/pagos/reservas/{payment_id}/cancelacion",
                headers={
                    "Authorization": f"Bearer {self._auth(jwt_usuario, self._SCOPE_CANCELAR)}",
                    "Idempotency-Key": payment_id,
                },
                timeout=self._timeout,
            )
            resp.raise_for_status()
        except (httpx.HTTPError, ValueError) as exc:
            raise CoreNoDisponible(str(exc)) from exc


class CoreCuentasFake:
    """Core en memoria para pruebas/demo. Particiona por `sub` del JWT (sin verificar firma)."""

    def __init__(
        self,
        cuentas_por_sub: dict[str, list[Cuenta]] | None = None,
        movimientos_por_sub: dict[str, list[MovimientoCuenta]] | None = None,
    ) -> None:
        self._datos = cuentas_por_sub if cuentas_por_sub is not None else _datos_demo()
        self._movimientos = (
            movimientos_por_sub if movimientos_por_sub is not None else _movimientos_demo()
        )
        # [019] Idempotencia de pagos: clave_idempotencia → folio. Permite afirmar en pruebas que un
        # reintento NO ejecuta un segundo cargo (INV-MP4). `_pagos_ejecutados` cuenta ejecuciones reales.
        self._pagos: dict[str, str] = {}
        self._pagos_ejecutados = 0
        self._folio_seq = 0
        # [020] Reservas (patrón registro/captura/cancelación): payment_id → reserva. Sin hold de fondos.
        self._reservas: dict[str, _ReservaFake] = {}
        self._reserva_seq = 0

    def cuentas_del_usuario(
        self, *, jwt_usuario: str, tipo: TipoCuenta | None = None
    ) -> list[Cuenta]:
        claims = self._claims(jwt_usuario)
        cuentas = list(self._datos.get(str(claims.get("sub")), []))
        if tipo is not None:
            cuentas = [c for c in cuentas if c.tipo == tipo]
        return cuentas

    def movimientos_de_cuenta(
        self,
        *,
        jwt_usuario: str,
        anio: int,
        mes: int,
        tipo: TipoCuenta | None = None,
        numero: str | None = None,
    ) -> list[MovimientoCuenta]:
        claims = self._claims(jwt_usuario)
        sub = str(claims.get("sub"))
        movs = [
            m
            for m in self._movimientos.get(sub, [])
            if m.fecha_hora.year == anio and m.fecha_hora.month == mes
        ]
        if tipo is not None:
            # El filtro por tipo se resuelve cruzando con las cuentas del cliente (pertenencia):
            # solo movimientos de cuentas cuyo tipo coincide.
            numeros = {c.numero_cuenta for c in self._datos.get(sub, []) if c.tipo == tipo}
            movs = [m for m in movs if m.numero_cuenta in numeros]
        if numero:
            # Acota a una cuenta concreta (comparación normalizada; [005]).
            objetivo = normalizar_numero(numero)
            movs = [m for m in movs if normalizar_numero(m.numero_cuenta) == objetivo]
        return movs

    def pagar(
        self,
        *,
        jwt_usuario: str,
        token_transaccion: str,
        origen: str,
        beneficiario: str,
        importe: Decimal,
        moneda: str,
        concepto: str,
        clave_idempotencia: str,
    ) -> str:
        # [019] Idempotente por `clave_idempotencia`: si ya se ejecutó, devuelve el mismo folio sin
        # contar una segunda ejecución (INV-MP4). Requiere un token de transacción no vacío (step-up).
        if not token_transaccion:
            raise CoreNoDisponible("pago sin token de transacción")
        if clave_idempotencia in self._pagos:
            return self._pagos[clave_idempotencia]
        self._folio_seq += 1
        folio = f"PAY-{self._folio_seq:04d}"
        self._pagos[clave_idempotencia] = folio
        self._pagos_ejecutados += 1
        return folio

    def _cuenta_de(self, *, jwt_usuario: str, origen: str) -> Cuenta | None:
        return next(
            (
                c
                for c in self.cuentas_del_usuario(jwt_usuario=jwt_usuario)
                if normalizar_numero(c.numero_cuenta) == normalizar_numero(origen)
            ),
            None,
        )

    def registrar(
        self,
        *,
        jwt_usuario: str,
        payment_id: str,
        origen: str,
        beneficiario: str,
        importe: Decimal,
        moneda: str,
        concepto: str,
    ) -> str:
        # [020] Idempotente: misma reserva_ref si ya existe. Valida pertenencia + fondos, SIN hold.
        if payment_id in self._reservas:
            return self._reservas[payment_id].reserva_ref
        cuenta = self._cuenta_de(jwt_usuario=jwt_usuario, origen=origen)
        if cuenta is None:
            raise CoreNoDisponible("origen no pertenece al usuario")
        if cuenta.saldo_disponible < importe:
            raise FondosInsuficientes(payment_id)
        self._reserva_seq += 1
        reserva_ref = f"RSV-{self._reserva_seq:04d}"
        self._reservas[payment_id] = _ReservaFake(
            payment_id=payment_id,
            reserva_ref=reserva_ref,
            origen=origen,
            beneficiario=beneficiario,
            importe=importe,
            moneda=moneda,
            concepto=concepto,
        )
        return reserva_ref

    def capturar(self, *, jwt_usuario: str, payment_id: str, token_transaccion: str) -> str:
        # [020] Ejecuta con la instrucción GUARDADA (INV-020-3). Idempotente. Requiere token.
        if not token_transaccion:
            raise CoreNoDisponible("captura sin token de transacción")
        reserva = self._reservas.get(payment_id)
        if reserva is None:
            raise CoreNoDisponible("reserva inexistente")
        if reserva.estado == "capturada":
            return reserva.folio or ""
        if reserva.estado == "cerrada":
            raise CoreNoDisponible("reserva cerrada")
        # Revalida fondos: sin hold, una retirada concurrente puede dejar la cuenta sin saldo (D3).
        cuenta = self._cuenta_de(jwt_usuario=jwt_usuario, origen=reserva.origen)
        if cuenta is None or cuenta.saldo_disponible < reserva.importe:
            raise FondosInsuficientes(payment_id)
        self._folio_seq += 1
        folio = f"PAY-{self._folio_seq:04d}"
        reserva.estado = "capturada"
        reserva.folio = folio
        self._pagos[payment_id] = folio
        self._pagos_ejecutados += 1
        return folio

    def cancelar(self, *, jwt_usuario: str, payment_id: str) -> None:
        # [020] Cierra la reserva (terminal). No-op si ya está capturada o no existe. Idempotente.
        reserva = self._reservas.get(payment_id)
        if reserva is not None and reserva.estado == "registrada":
            reserva.estado = "cerrada"

    @staticmethod
    def _claims(jwt_usuario: str) -> dict:
        import jwt as _jwt

        try:
            return _jwt.decode(jwt_usuario, options={"verify_signature": False})
        except _jwt.PyJWTError as exc:
            raise CoreNoDisponible("JWT ilegible en el core fake") from exc


def _datos_demo() -> dict[str, list[Cuenta]]:
    """Clientes de prueba con cuentas conocidas (para quickstart E1/E3/E5)."""
    return {
        "cli-001": [
            Cuenta(
                numero_cuenta="0011-2233-4455-1234",
                tipo=TipoCuenta.ahorros,
                moneda="PEN",
                saldo_disponible=Decimal("1530.75"),
                estado=EstadoCuenta.activa,
            ),
            Cuenta(
                numero_cuenta="0011-2233-4455-9876",
                tipo=TipoCuenta.corriente,
                moneda="USD",
                saldo_disponible=Decimal("240.00"),
                estado=EstadoCuenta.activa,
            ),
        ],
        # cli-002: cliente sin cuentas (escenario E5 → sin_cuentas)
        "cli-002": [],
        # cli-003: otro titular, para validar pertenencia cruzada ([005] E2): su cuenta NO es
        # de cli-001; si cli-001 la indica por número ⇒ no_pertenece.
        "cli-003": [
            Cuenta(
                numero_cuenta="0022-2233-4455-5555",
                tipo=TipoCuenta.ahorros,
                moneda="PEN",
                saldo_disponible=Decimal("980.00"),
                estado=EstadoCuenta.activa,
            ),
        ],
    }


def _movimientos_demo() -> dict[str, list[MovimientoCuenta]]:
    """Movimientos de prueba por `sub` (para quickstart E1/E5). [004]

    cli-001 tiene movimientos en el mes actual de las pruebas (2026-11) sobre su cuenta de
    ahorros. Otros meses quedan vacíos (p. ej. 2026-09 → `sin_movimientos`). Los movimientos de
    meses previos (2026-10) se añaden en la historia US3 (T029).
    """
    ahorros = "0011-2233-4455-1234"  # cuenta de ahorros de cli-001 (ver _datos_demo)
    corriente = "0011-2233-4455-9876"  # [013] cuenta corriente de cli-001 (ver _datos_demo)
    return {
        "cli-001": [
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 3, 9, 41),
                glosa="Supermercado Metro Lima",
                moneda="PEN",
                importe=Decimal("-120.50"),  # cargo
                saldo=Decimal("1410.25"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 15, 14, 5),
                glosa="Abono de haberes noviembre",
                moneda="PEN",
                importe=Decimal("1800.00"),  # abono
                saldo=Decimal("3210.25"),
            ),
            # [007] Más movimientos del mes actual (2026-11) para superar los 10 y ejercitar la
            # paginación en el demo/docker (los 10 más recientes + "ver el resto").
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 2, 8, 15),
                glosa="Pago suscripcion gimnasio",
                moneda="PEN",
                importe=Decimal("-99.00"),
                saldo=Decimal("1431.75"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 5, 19, 2),
                glosa="Restaurante La Mar",
                moneda="PEN",
                importe=Decimal("-180.00"),
                saldo=Decimal("1251.75"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 7, 10, 30),
                glosa="Farmacia InkaFarma",
                moneda="PEN",
                importe=Decimal("-42.80"),
                saldo=Decimal("1208.95"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 9, 13, 45),
                glosa="Transferencia recibida",
                moneda="PEN",
                importe=Decimal("250.00"),
                saldo=Decimal("1458.95"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 11, 9, 5),
                glosa="Pago internet Movistar",
                moneda="PEN",
                importe=Decimal("-129.90"),
                saldo=Decimal("1329.05"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 13, 16, 20),
                glosa="Compra Falabella",
                moneda="PEN",
                importe=Decimal("-320.00"),
                saldo=Decimal("1009.05"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 18, 11, 10),
                glosa="Retiro cajero automatico",
                moneda="PEN",
                importe=Decimal("-200.00"),
                saldo=Decimal("2810.25"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 20, 20, 0),
                glosa="Cine y comida",
                moneda="PEN",
                importe=Decimal("-75.50"),
                saldo=Decimal("2734.75"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 23, 7, 55),
                glosa="Grifo Primax",
                moneda="PEN",
                importe=Decimal("-150.00"),
                saldo=Decimal("2584.75"),
            ),
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 11, 26, 15, 30),
                glosa="Supermercado Wong",
                moneda="PEN",
                importe=Decimal("-210.40"),
                saldo=Decimal("2374.35"),
            ),
            # Mes previo (2026-10) para la consulta de meses previos (US3 / E4).
            MovimientoCuenta(
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 10, 20, 11, 0),
                glosa="Pago servicio de luz (octubre)",
                moneda="PEN",
                importe=Decimal("-85.30"),
                saldo=Decimal("1530.75"),
            ),
            # [013] Mes actual (2026-12) en la cuenta de ahorros, con número de transacción (`id_tx`).
            MovimientoCuenta(
                id_tx="tx-cta-20261201-0001",
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 12, 1, 8, 30),
                glosa="Abono de haberes diciembre",
                moneda="PEN",
                importe=Decimal("1800.00"),
                saldo=Decimal("4174.35"),
            ),
            # CARGO DUPLICADO en cuenta (escenario "cargo_duplicado"): dos débitos IGUALES en todo
            # (glosa, importe, cuenta) con `id_tx` DISTINTO y 2 min de diferencia; solo el tx los separa.
            MovimientoCuenta(
                id_tx="tx-cta-20261202-0004",
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 12, 2, 9, 15),
                glosa="Pago suscripcion streaming",
                moneda="PEN",
                importe=Decimal("-39.90"),
                saldo=Decimal("4134.45"),
            ),
            MovimientoCuenta(
                id_tx="tx-cta-20261202-0005",
                numero_cuenta=ahorros,
                fecha_hora=datetime(2026, 12, 2, 9, 17),
                glosa="Pago suscripcion streaming",
                moneda="PEN",
                importe=Decimal("-39.90"),
                saldo=Decimal("4094.55"),
            ),
            # [013] Mes actual (2026-12) en la cuenta CORRIENTE 9876 (antes sin movimientos).
            MovimientoCuenta(
                id_tx="tx-cte-20261201-0002",
                numero_cuenta=corriente,
                fecha_hora=datetime(2026, 12, 1, 12, 0),
                glosa="Transferencia a proveedor",
                moneda="PEN",
                importe=Decimal("-620.00"),
                saldo=Decimal("1380.00"),
            ),
            MovimientoCuenta(
                id_tx="tx-cte-20261203-0006",
                numero_cuenta=corriente,
                fecha_hora=datetime(2026, 12, 3, 16, 45),
                glosa="Deposito en ventanilla",
                moneda="PEN",
                importe=Decimal("900.00"),
                saldo=Decimal("2280.00"),
            ),
        ],
        # cli-002: sin movimientos
        "cli-002": [],
        # cli-003: movimientos de SU cuenta (no de cli-001); sirven para la pertenencia cruzada.
        "cli-003": [
            MovimientoCuenta(
                numero_cuenta="0022-2233-4455-5555",
                fecha_hora=datetime(2026, 11, 7, 10, 0),
                glosa="Compra en farmacia",
                moneda="PEN",
                importe=Decimal("-35.00"),
                saldo=Decimal("945.00"),
            ),
        ],
    }
