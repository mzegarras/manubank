# Contrato Cliente — Interacción de autorización step-up

**Feature**: 019 | Invariantes `INV-CA*` verificables por pruebas
(`tests/contract/test_cliente_autorizacion.py`).

Ámbito: `src/agent/autorizacion/interaccion_stepup.py`, invocado por el wrapper de `confirmar_pago`.
Es **código de cliente**, no del LLM. Materializa los pasos 5–8 y 11–13 del flujo del usuario.

## Validación de la URL (antes de abrir)

- **INV-CA1** — Ante `requiere_autorizacion`, el cliente valida que `datos.url` sea **HTTPS** y que su
  host esté en la **allowlist de dominios del banco** (`shared/seguridad/url_allowlist`). Si no cumple,
  **cancela** sin abrir el navegador e informa el motivo; **no** se ejecuta el pago.
- **INV-CA2** — La allowlist se obtiene de configuración (`MANUBANK_PAGO_DOMINIOS_PERMITIDOS`); vacía o
  ausente ⇒ **fail-closed** (ninguna URL se considera permitida).

## Permiso del usuario

- **INV-CA3** — El cliente muestra el `mensaje` y el **dominio** (no necesariamente la URL completa aún)
  y pregunta `¿Abrir en el navegador? [s/N]`. Respuesta negativa (o EOF) ⇒ termina **sin** ejecutar el
  pago (no hay *polling*).
- **INV-CA4** — Respuesta afirmativa ⇒ abre el navegador del sistema (`webbrowser`) e **imprime la URL
  completa**; en **sesión remota** imprime además un **QR** (degradable si falta `qrcode`, D7).

## Semántica accept ≠ aprobado

- **INV-CA5** — Abrir/aceptar la URL **no** marca el pago como aprobado. La única señal de aprobación es
  un estado terminal devuelto por `confirmar_pago` tras el *polling*.

## Polling

- **INV-CA6** — Tras abrir, el cliente hace *polling* de `confirmar_pago(payment_id)` cada
  `MANUBANK_PAGO_POLL_SEG` segundos (o al presionar Enter), mostrando "Esperando aprobación...", hasta un
  estado **terminal** (`pago_realizado`/`pago_rechazado`/`pago_expirado`) o cancelación por el usuario.
  `pago_pendiente` ⇒ seguir esperando. Hay un **tope** de espera (`MANUBANK_PAGO_POLL_MAX_SEG`) tras el
  cual se trata como `pago_expirado`.

## La URL nunca llega al LLM

- **INV-CA7** — La `url` y el *loop* de espera los consume el cliente; al LLM solo se le devuelve el
  **resultado terminal** (o la cancelación). La URL **no** se incorpora al contexto del modelo. *(eval
  estructural).*

## Idempotencia del lado cliente

- **INV-CA8** — Todas las llamadas de *polling* usan el **mismo `payment_id`**; por INV-MP4 no duplican el
  pago. Un reintento del usuario (Enter) tampoco.
