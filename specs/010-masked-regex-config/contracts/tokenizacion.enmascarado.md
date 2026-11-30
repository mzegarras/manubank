# Contrato — Motor de enmascarado y contrato del vault `[010]`

Invariantes verificables del servicio de tokenización afectados por esta feature. Revisa/añade sobre
los `INV-T*` de `[008]`. Cada `INV` tiene al menos una prueba.

## Campos del contrato (renombrado)

- **INV-T15** — El contrato de emisión acepta `{ref, type, value}` por ítem y devuelve
  `{ref, id_ref, masked}`. El de resolución acepta `{type, tokens}` y devuelve `{token, value}`. No
  existen `tipo`/`valor`/`mostrar` en `models.py`, en los dicts JSON de `server.py` ni en el cuerpo/
  lectura de `shared/tokenizacion_cliente.py`.
  *Prueba*: unit/contract que inspecciona los modelos y el JSON emitido/resuelto.

## Enmascarado por regla configurable (revisa INV-T3 de [008])

- **INV-T3′** (revisado) — El `masked` se genera aplicando la **regla del tipo** (o `por_defecto`)
  como `re.sub(patron, reemplazo, valor_normalizado)`. Para `tarjeta` con la config inicial, un valor
  terminado en `1232` produce `**** ***** ***** 1232`; para `cuenta`, `*** <ult4>`.
  *Prueba*: `tests/unit/test_enmascarado.py::test_sustitucion_por_tipo`,
  `test_tokenizacion_vault.py::test_inv_t3_...` (formato de tarjeta actualizado).

- **INV-T16** — Guardrail duro: el `masked` NUNCA contiene un tramo de más de `MAX_REVELADO` (4)
  caracteres consecutivos del valor normalizado. Si la regla configurada revelara de más (o no
  casara dejando el valor casi intacto), la salida es `"***"` (máscara segura) y se registra un
  warning **sin** el valor. `MAX_REVELADO` no es configurable desde el YAML.
  *Prueba*: `test_enmascarado.py::test_guardrail_degrada_regla_insegura` (regla que revela todo ⇒
  `"***"`); verificación de que el log no contiene el valor.

- **INV-T17** — Fallback por tipo: un `type` sin regla propia usa `por_defecto` y produce un `masked`
  válido (revela ≤4).
  *Prueba*: `test_enmascarado.py::test_tipo_desconocido_usa_por_defecto`.

- **INV-T18** — Carga fail-safe: `cargar_mascaras` parte de `MASCARAS_POR_DEFECTO` y sobrescribe por
  tipo desde el YAML; ante archivo ausente, YAML inválido, o una regla con regex inválido, cae al
  default de esa parte sin lanzar y sin quedarse sin enmascarado.
  *Prueba*: `test_enmascarado.py::test_cargar_mascaras_desde_yaml`,
  `test_cargar_mascaras_archivo_inexistente_cae_a_defaults`.

- **INV-T19** — Determinismo: mismo `(tipo, valor, reglas)` ⇒ mismo `masked` (Principio VII).
  *Prueba*: cubierta por las aserciones de igualdad exacta en los tests de enmascarado.

- **INV-T20** — Sin PII en auditoría/logs: ni la config ni el `masked` se registran junto al valor
  en claro; el warning del guardrail no incluye el valor (Principio XI, FR-011).
  *Prueba*: `test_tokenizacion_vault.py::test_inv_t13_auditoria_sin_pii` (sigue verde) + revisión del
  warning del guardrail.

## No-objetivos (anti-regresión)

- **INV-T21** — El vault sigue sin publicarse en el Gateway y la red privada no cambia (Principio X).
  `docker-compose.yml` y `gateway/agentgateway/config.yaml` intactos.
  *Prueba*: eval estructural de Principio X existente.
