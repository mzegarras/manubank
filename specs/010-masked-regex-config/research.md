# Research & Decisiones — 010 Masked configurable por regex

Fase 0. No quedaron `NEEDS CLARIFICATION` en el spec (dos decisiones de alcance se cerraron en
`/speckit-clarify`). Este documento consolida las decisiones de diseño y las alternativas
descartadas. Threat model al final.

## D1 — Formato de la regla: sustitución regex (`patrón` + `reemplazo`)

**Decisión**: Cada regla es `re.sub(patrón, reemplazo, valor_normalizado)`. El `patrón` captura en un
grupo los caracteres revelados; el `reemplazo` compone la salida con relleno de máscara fijo y las
backreferences (`\1`). Ejemplo tarjeta: `patrón='^.*(\d{4})$'`, `reemplazo='**** ***** ***** \1'` ⇒
`**** ***** ***** 1232`.

**Rationale**: Es la forma más expresiva con una sola primitiva: reproduce el prefijo de asteriscos
fijo del ejemplo del usuario y cualquier otro formato por tipo, sin inventar un mini-lenguaje de
plantillas. Determinista (Principio VII).

**Alternativas descartadas**:
- *Plantilla con placeholder* (`"**** ***** ***** {ult4}"`): más simple pero menos flexible; no cubre
  casos donde la parte revelada no sea exactamente el sufijo.
- *Reglas estructuradas* (`caracter`, `grupos:[4,5,5,4]`, `visibles:4`): más verboso y un esquema
  propio que mantener; el regex ya lo expresa.
- *Patrón derivado del valor* (reproduce longitud real): menos control del formato exacto que pidió
  el usuario (grupos fijos).

## D2 — Guardrail duro: nunca revelar más de los últimos 4

**Decisión**: Constante de código `MAX_REVELADO = 4`, **no configurable** desde el YAML. Tras aplicar
la regla, se comprueba que la salida no contenga ningún tramo de **>4 caracteres consecutivos** del
valor normalizado; si lo contiene (o la regla no aplicó y dejó el valor casi intacto), se degrada a
una **máscara segura** `"***"` (no revela nada) y se registra un warning **sin** el valor.

**Rationale**: El `masked` viaja al LLM; una regla mal escrita (o maliciosa) en el YAML podría filtrar
PII, reabriendo SEC-001/SEC-003. Separar el tope de la config (fail-closed) convierte el guardrail en
un control real, no en otro parámetro ajustable. Alinea con Principios VII (determinista) y XI (sin
PII en logs). El chequeo "¿algún sub-tramo de longitud `cap+1` del original aparece en el masked?" es
O(n²) trivial sobre ≤64 chars y detecta tanto el exceso como el no-match.

**Alternativas descartadas**:
- *`max_revelado` en el YAML*: un descuido en el mismo archivo que define la regla anularía la
  protección; no es un guardrail.
- *Validar solo al cargar la config*: no cubre valores concretos en runtime (p. ej. patrón que no
  casa con cierto valor y lo deja intacto).

## D3 — Ubicación de la config: `src/tokenizacion/mascaras.yaml` (runtime), no el OpenAPI

**Decisión**: Archivo YAML propio del servicio, empaquetado con el módulo (`Path(__file__).with_name(
"mascaras.yaml")`), con override por entorno `MANUBANK_MASCARAS_PATH`. El documento OpenAPI
`tokenizacion.yaml` de la raíz **no** se toca (fuera de alcance; ya divergente).

**Rationale**: Separa contrato (OpenAPI, documental) de config operativa (runtime). Coherente con la
decisión de `/speckit-clarify` (Q2 = fuera de alcance).

**Alternativas descartadas**:
- *Sección `x-mascaras` dentro del OpenAPI*: mezcla contrato con config y toca un archivo divergente.
- *Variables de entorno por tipo*: no escala a patrones con espacios/escapes; peor legibilidad.

## D4 — Carga fail-safe de la config

**Decisión**: `cargar_mascaras(ruta)` parte de `MASCARAS_POR_DEFECTO` (defaults de código) y
**sobrescribe** por tipo con lo que traiga el YAML. Si el archivo falta, no parsea, o una regla trae
un regex inválido, se **cae al default** de esa parte y se registra un warning; nunca se arranca sin
enmascarado.

**Rationale**: FR-009/SC-005. Un error de config no debe dejar el servicio exponiendo valores ni
caerse; debe degradar a un enmascarado seguro conocido.

## D5 — Frontera del renombrado: contrato efectivo + campo del agente; nombres internos en español

**Decisión**: Se renombran a inglés **solo los nombres de campo del contrato** (los campos pydantic/
JSON del vault: `type`/`value`/`masked`) y el **campo cara-al-agente** `masked` (en `ResumenCuenta`/
`ResumenTarjeta`). Los nombres internos de Python que no son contrato (dataclasses `EntradaTok`/
`SalidaTok`, DTO `Tokenizado`, kwargs `tipo=`/`valores=`, parámetros de helpers) **pueden** quedarse
en español, con un mapeo limpio en el borde (server/handler).

**Rationale**: Minimiza el blast radius y evita sombrear el builtin `type` en el código interno,
manteniendo la disciplina de español salvo donde el usuario pidió explícitamente inglés (los campos
del contrato y el `masked` visible). La clarificación Q1 fijó "de punta a punta" para el **campo**
`masked`; esto se satisface renombrando el campo en cada capa, no cada variable interna.

**Alternativas descartadas**:
- *Inglés en todo el código interno*: churn alto, sombra del builtin `type`, rompe español sin que el
  usuario lo pidiera.
- *Solo el contrato del vault* (no el agente): descartado por Q1 (el usuario eligió punta a punta).

## D6 — Normalización previa

**Decisión**: El regex corre sobre el valor **normalizado** (`normalizar_numero`: quita espacios y
guiones, conserva letras), igual que hoy. El guardrail compara contra ese mismo normalizado.

**Rationale**: Consistencia con `[008]`; los patrones `\d{4}` funcionan sobre el número limpio.

## Threat model (incremental sobre `[008]`)

| ID | Amenaza | Mitigación en esta feature |
|----|---------|----------------------------|
| TM-010-1 | Regla de máscara mal escrita o maliciosa en el YAML filtra PII al LLM (reabre SEC-001/003) | Guardrail duro `MAX_REVELADO=4` no configurable; fail-closed a `"***"` (D2). |
| TM-010-2 | Patrón que no casa deja el valor casi intacto en el `masked` | El mismo guardrail detecta el exceso por sub-tramo y degrada (D2). |
| TM-010-3 | Config ausente/corrupta deja el servicio sin enmascarado o lo tumba | Carga fail-safe a defaults de código (D4). |
| TM-010-4 | El warning del guardrail filtra el valor a los logs | Se registra solo el `tipo` y el hecho, nunca el valor (Principio XI, FR-011). |
| TM-010-5 | ReDoS por regex adversario en el YAML | Config interna, de confianza (solo operadores con acceso al servicio, red privada); valores acotados a ≤64 chars. Riesgo aceptado; se documenta. |

Ningún principio de la constitución se suspende ⇒ sin entrada nueva en `WARNING.MD`.
