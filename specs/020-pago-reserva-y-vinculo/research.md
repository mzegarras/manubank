# Research — 020 Pago con autorización vinculada y reserva/captura

Resuelve los puntos aplazados en `/speckit-clarify`. Formato: Decisión · Razón · Alternativas.

## D1. Cómo lee y verifica el MCP el binding del token aprobado

**Decisión**: El `token_transaccion` aprobado es un JWT que porta el claim **`authorization_details`**
(RAR, RFC 9396) con `paymentId`, `instructedAmount` y el **hash** del beneficiario. El MCP lo decodifica
y verifica **offline** reutilizando el verificador OIDC existente (`src/shared/seguridad/verificacion.py`,
`[017]`): firma (JWKS), `exp`/`nbf`, `iss`, y luego compara el `authorization_details` contra el intento.
No se hace introspección ni ninguna llamada extra al AS.

**Razón**: Coherente con `[017]` (verificación OFFLINE, sin dependencias nuevas) y con el Principio X (no
añade tráfico hacia el AS más allá del *polling* ya existente). La verificación es determinista y
testeable; un token no decodificable/sin `authorization_details` ⇒ **fail-closed** (no ejecuta).

**Alternativas**: (a) *Token introspection* (RFC 7662) contra el AS — descartada: llamada extra, acopla
a disponibilidad del AS en el momento de capturar, sin beneficio sobre la verificación offline del JWT.
(b) Confiar en que el AS "ya ligó bien" y no verificar — descartada: es justamente SEC-015.

## D2. Representación del beneficiario en el binding (hash)

**Decisión**: El binding del beneficiario se compara por **SHA-256** sobre el beneficiario **normalizado**
(reutilizar `shared/identificadores.normalizar_numero`: sin espacios/guiones; sin coincidencias
parciales). El `authorization_details` lleva ese hash (campo p. ej. `creditorAccountHash`); el MCP calcula
el hash del beneficiario de su `IntentPago` y exige igualdad. El valor **enmascarado** se sigue usando
solo para **mostrar** (nunca para el binding).

**Razón**: El AS vive en el borde y no debe recibir el beneficiario completo en claro (SEC-004); el
enmascarado (`*** 4321`) colisiona (dos cuentas con mismos últimos 4). Un hash unidireccional da binding
**fuerte** sin exponer PII. Determinista ⇒ el doble del AS en pruebas puede atestiguar el mismo hash.

**Alternativas**: Enmascarado (débil, colisiona) y beneficiario completo en el token (PII al borde) —
ambas descartadas en clarify.

## D3. Semántica de reserva en el core (registro, sin hold)

**Decisión**: El core gana tres operaciones idempotentes por `payment_id`:
- `registrar(...)`: valida que la cuenta origen existe, pertenece al `sub` y tiene **fondos suficientes**
  (`saldo_disponible >= importe`), y **guarda la instrucción** (origen, importe, moneda, beneficiario,
  concepto) como fuente de verdad durable. **No retiene** fondos. Devuelve una **referencia de reserva**.
  Registrar dos veces el mismo `payment_id` devuelve la misma referencia (idempotente).
- `capturar(payment_id, token_transaccion)`: ejecuta el movimiento con la instrucción **guardada** y
  devuelve el **folio**. Idempotente: capturar de nuevo devuelve el mismo folio sin segundo cargo.
- `cancelar(payment_id)`: cierra el registro (estado terminal no reutilizable). Sin fondos que devolver.

**Razón**: Clarify fijó "solo validar saldo" (sin hold) y "captura por solo `payment_id`". Así el core es
la **fuente de verdad durable** (sobrevive al reinicio del MCP) y la captura nunca recibe una instrucción
mutable del MCP. La idempotencia por `payment_id` unifica el gate de `019` con la nueva reserva.

**Consecuencia asumida**: sin hold, una retirada concurrente entre `registrar` y `capturar` puede hacer
que `capturar` **falle por fondos**; ese caso se maneja sin cargo y se audita (ver quickstart E7). Es una
decisión explícita (simplicidad), no un descuido.

**Alternativas**: Hold/retención real (más robusto ante carrera, pero el cliente eligió check-only para
el alcance de la feature). Queda anotado como posible evolución futura.

## D4. TTL de la reserva

**Decisión**: La reserva reutiliza el **TTL del `IntentPago`** (hoy 600 s, `TTL_POR_DEFECTO_SEGUNDOS`);
gana el **menor** entre intent, reserva y vida del step-up. Al vencer el intent (`vencido`), su reserva
asociada se cierra (D3 `cancelar`).

**Razón**: Coherente con el patrón de TTL del proyecto (vault/tokenización: "gana el menor"). Evita
introducir un reloj/TTL nuevo y mantiene un único punto de expiración (el handler de `confirmar_pago`).

**Alternativas**: TTL de reserva independiente/configurable aparte — innecesario para el MVP; se puede
exponer por `config.py` después sin romper nada.

## D5. Estados y auditoría (aditivos)

**Decisión**: Se añaden, sin romper los de `019`:
- Resultado de tool: `datos_invalidos` ya existe (`019`); se reutiliza para fondos insuficientes como
  variante, **o** se añade `fondos_insuficientes` si se quiere distinguir (data-model lo fija). Para
  binding no coincidente se añade **`pago_no_autorizado`** (distinto de `pago_rechazado`, que es rechazo
  explícito del usuario en el AS).
- `EstadoIntent`: se reutilizan los de `019`; la referencia de reserva vive en el `IntentPago`.
- Auditoría (`shared/auditoria.py`): el `Resultado` suma de forma **aditiva** los nuevos; se reutiliza el
  campo no sensible **`referencia`** (folio al capturar; referencia de reserva al registrar/cerrar) y
  **`capacidad`** (scope `[018]/[019]`). **Nunca** número, importe, beneficiario, token ni URL.

**Razón**: Minimiza el blast radius y respeta Principios III/XI. La distinción `pago_no_autorizado` vs
`pago_rechazado` importa para auditar "el AS aprobó algo que no cuadra" (señal de ataque) frente a "el
usuario dijo que no".

**Alternativas**: Reusar `error_origen` para binding no coincidente — descartada: ocultaría una señal de
seguridad relevante bajo un error genérico.

## D6. Compatibilidad con la ruta de prueba/demo (fake)

**Decisión**: El `AutorizacionStepUpFake` expone, junto al `token_transaccion` aprobado, un
`authorization_details` **atestiguado** (mismo `paymentId`/importe/hash que registró en `iniciar`), para
que la verificación del binding (D1) sea ejercitable **sin red**. El `CoreCuentasFake` implementa D3 en
memoria. El verificador de binding acepta una ruta de prueba (sin firma) coherente con
`MANUBANK_AUTH_FAKE`, igual que el resto de verificadores.

**Razón**: Mantiene la suite offline verde (constitución, evals) y permite tests deterministas de SEC-015
y SEC-016.

**Alternativas**: Exigir Keycloak real para probar el binding — descartada: rompería la suite offline.

## Brechas registradas (se formalizan en WARNING.MD durante la implementación)

- **SEC-015 (Alta)**: binding de autorización **registrado pero no verificado/forzado** a la vuelta
  (token tomado tal cual). Remediación = US1/FR-001/FR-003/FR-008 de esta feature. Test objetivo
  `tests/integration/test_sec015_binding.py`.
- **SEC-016 (Media)**: instrucción de pago **no registrada en el core** antes de autorizar (single-shot,
  instrucción solo en estado efímero del MCP). Remediación = US2/FR-004..FR-007. Test objetivo
  `tests/integration/test_sec016_reserva.py`.
