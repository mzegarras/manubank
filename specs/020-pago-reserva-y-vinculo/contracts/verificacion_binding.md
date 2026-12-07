# Contrato — Verificación del binding de autorización (a la vuelta)

Define cómo el MCP convierte el `token_transaccion` aprobado en una decisión de ejecutar/no ejecutar,
**antes** de capturar. El token es material de **verificación**, nunca instrucción (INV-020-3).

## Entrada

- `token_transaccion` (JWT del AS, aprobado) con claim `authorization_details` (RAR):
  `[{ type: "payment_initiation", paymentId, instructedAmount:{amount,currency}, creditorAccountHash }]`.
- `IntentPago` del MCP: `payment_id`, `importe`, `moneda`, `beneficiario_hash`.

## Procedimiento (en el borde del MCP, offline)

1. **Decodificar/verificar el JWT offline** reutilizando `shared/seguridad/verificacion.py` (`[017]`):
   firma (JWKS), `exp`/`nbf`, `iss`. Ruta de prueba sin firma bajo `MANUBANK_AUTH_FAKE` (coherente con el
   resto de verificadores y con el `AutorizacionStepUpFake`).
2. **Extraer** `authorization_details`; si ausente/malformado ⇒ **fail-closed** (INV-020-2).
3. **Comparar** (INV-020-1), todas deben cumplirse:
   - `paymentId == IntentPago.payment_id`
   - `amount == importe` (comparación decimal exacta) y `currency == moneda`
   - `creditorAccountHash == IntentPago.beneficiario_hash`
4. **Decisión**:
   - Todas ok ⇒ proceder a `capturar(payment_id, token_transaccion)`.
   - Alguna falla ⇒ **`pago_no_autorizado`**, **no** se toca el core, se **cierra** la reserva
     (`cancelar`), se audita como intento no autorizado (sin PII).
   - Token no verificable (firma/exp/estructura) ⇒ fail-closed: `pago_no_autorizado` o `error_origen`
     según la causa (estructura inválida ⇒ no autorizado; AS/JWKS no disponible ⇒ `error_origen`).

## Invariantes verificables

- **INV-020-1 / INV-020-2** (ver data-model): igualdad total o no ejecuta; fail-closed ante token no
  verificable.
- **INV-B3**: la verificación es **offline** — no hay llamada nueva al AS (Principio X; research D1).
- **INV-B4**: ningún campo del `authorization_details` se usa como dato de ejecución; solo para comparar.
- **INV-B5 (auditoría)**: un `pago_no_autorizado` se audita con `capacidad` y, si aplica, `referencia`
  (reserva_ref); **nunca** el `paymentId`, el token, el importe ni el hash.

## Casos de prueba (contract)

| Caso | authorization_details del token | Esperado |
|------|---------------------------------|----------|
| Feliz | mismo paymentId/amount/currency/hash que el intento | captura ⇒ `pago_realizado` |
| paymentId ajeno | paymentId de otro intento | `pago_no_autorizado`, core intacto, reserva cerrada |
| importe alterado | amount distinto | `pago_no_autorizado` |
| beneficiario alterado | `creditorAccountHash` distinto | `pago_no_autorizado` |
| sin authorization_details | claim ausente | fail-closed ⇒ no ejecuta |
| token expirado/firma inválida | — | fail-closed ⇒ no ejecuta |
