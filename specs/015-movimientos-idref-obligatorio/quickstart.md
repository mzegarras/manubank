# Quickstart / Validación: `id_ref` obligatorio en las consultas de movimientos

Guía de validación end-to-end. No incluye código de implementación; referencia los contratos
(`contracts/`) y el `data-model.md` para el detalle.

## Prerrequisitos

- Entorno: `.venv/bin/python -m pip install -e ".[dev]"`.
- Modo prueba (sin red ni Redis): `MANUBANK_CORE_FAKE=true` (default) y tokenización fake
  (`MANUBANK_TOKENIZACION_FAKE=true`) con reloj inyectado.

## Validación offline (pytest)

```bash
.venv/bin/python -m pytest -q
```

Escenarios que deben cubrirse (mapean a US1/US2/US3 y SC-001..SC-005):

1. **Schema requiere `id_ref` (SC-001 / US1.3)** — eval estructural + contrato de agente:
   el schema visible de `consultar_movimientos_cuenta`/`_tarjeta` declara `id_ref` en `required`.
   Verificar que `jwt_usuario` **no** está (Principio IV) y que `id_ref` **sí**.

2. **Consulta acotada a un producto (US1.1/US1.2)**: emitir un `id_ref` para una cuenta del cliente
   (vía la consulta fake de cuentas), pedir movimientos con ese `id_ref` ⇒ `ok` con solo los
   movimientos de esa cuenta; el número real no aparece en la salida ni en la auditoría. Ídem tarjeta.

3. **`id_ref` ausente/vacío ⇒ `no_pertenece` (US3.1 / SC-003)**: invocar el handler sin `id_ref` (o con
   `""`) ⇒ `no_pertenece`, **sin** consultar el core. La respuesta es **idéntica** (mismo estado y
   mensaje) a la de un `id_ref` inexistente, de otra conversación o expirado.

4. **No-resolución indistinguible (US3.2)**: `id_ref` inventado / de otra conversación / expirado ⇒
   `no_pertenece`, indistinguible entre sí y del caso ausente; sin consultar el core.

5. **Caída del vault ⇒ `error_origen`**: con el tokenizador fake configurado para fallar, un `id_ref`
   presente ⇒ `error_origen` genérico (distinto de `no_pertenece`), sin filtrar el `id_ref`.

6. **Pregunta transversal (US2 / SC-005)** — eval de comportamiento (se omite sin `ANTHROPIC_API_KEY`):
   ante "¿tengo cargos duplicados?" con un cliente de varias cuentas/tarjetas, el agente **lista**
   productos y realiza **una** consulta de movimientos **por `id_ref`**, sin ninguna consulta agregada.

7. **Paginación por producto (007 intacta)**: con > 10 movimientos de un producto, la consulta devuelve
   los 10 más recientes con `total`/`hay_mas`; `desde` continúa dentro del mismo producto.

## Validación en Docker (frontera levantada)

```bash
docker compose build
docker compose run --rm agent "¿me muestras los movimientos de mi cuenta?"
```

Comportamiento esperado: el agente primero lista las cuentas (para obtener el `id_ref`) y luego pide los
movimientos con ese `id_ref`; la resolución `id_ref → número` ocurre **dentro** del MCP contra el vault
por la red privada `manubank-vault` (el agente nunca ve el número ni alcanza el vault, Principio X).

## Criterios de aceptación de la validación

- Ninguna consulta de movimientos se ejecuta sin `id_ref` (schema + handler).
- Ausente, inexistente, ajeno y expirado producen respuestas **indistinguibles** (`no_pertenece`).
- La auditoría de estas operaciones nunca contiene el `id_ref` ni el número resuelto.
- Sin regresión en la resolución OK / caída (`error_origen`) ni en la paginación de `007` (por
  producto).
