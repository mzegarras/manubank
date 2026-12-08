# Research — 023 El MCP de cuentas usa el core real

Base: el microservicio real (`src/core_cuentas/`) y su cableado en `docker-compose` ya existen (`021`).
Esta feature consolida el **default del producto** y añade la **verificación viva**. No hay incógnitas de
tecnología (todo el camino HTTP MCP→core ya está implementado); las decisiones son de configuración y de
proceso de verificación.

---

## D1 — Invertir el valor por defecto `MANUBANK_CORE_FAKE` (`true` → `false`)

**Decisión**: En `src/shared/config.py`, el default de `MANUBANK_CORE_FAKE` pasa de `"true"` a `"false"`.
Así, cualquier ejecución del producto (local o en contenedores) usa el core real **sin configuración
adicional**; usar el doble en memoria requiere fijar `MANUBANK_CORE_FAKE=true` de forma **explícita**.

**Rationale**:
- La petición es "nada de usar datos fake" en ejecución. Mientras el default sea fake, el comportamiento
  por defecto del producto es servir datos de demostración — justo lo que se quiere eliminar (FR-002).
- Es **seguro para las pruebas**: se verificó que **ninguna** prueba lee `MANUBANK_CORE_FAKE`/`core_fake`
  ni depende del default. Las pruebas (unidad, contrato, evals estructurales y de comportamiento) inyectan
  `CoreCuentasFake` **directamente** en `McpClientFake`/handlers (vía `tests/conftest.py`), no a través del
  `_core` de módulo de `server.py`. Invertir el default no las altera (FR-005, US2).
- Importar `src.mcp_cuentas.server` con el nuevo default no hace red: `CoreCuentasHttp.__init__` es
  perezoso (solo guarda la URL); la red solo ocurre al invocar una tool realmente.

**Alternativas descartadas**:
- *Mantener el default en `true` y confiar en que cada despliegue lo invierta* (el compose ya lo hace):
  rechazada porque deja "datos fake" como comportamiento por defecto del producto y como trampa silenciosa
  en cualquier ejecución fuera de ese compose.
- *Eliminar `CoreCuentasFake` por completo*: rechazada (decisión del usuario). Rompería la ejecución
  offline/determinista de las pruebas; el fake se conserva **solo** como doble de prueba (FR-003).

---

## D2 — Alinear el puerto por defecto de `core_cuentas_url` (`:9000` → `:9004`)

**Decisión**: El default de `MANUBANK_CORE_CUENTAS_URL` en `config.py` pasa de `http://localhost:9000` a
`http://localhost:9004`, que es el puerto real del core (`MANUBANK_CORE_PORT` por defecto `9004` en
`src/core_cuentas/server.py` y en el compose).

**Rationale**: con D1 el modo real es el default; un default de URL que apunta a un puerto donde no corre
el core produciría `error_origen` confuso en una ejecución local legítima. Alinear el puerto evita ese
misconfig silencioso (FR-004). En el compose la URL se sigue fijando explícitamente
(`http://core-cuentas:9004`), así que el cambio solo afecta a ejecuciones locales sin env.

**Alternativas descartadas**: *dejar `:9000`*: rechazada por el misconfig silencioso anterior.

---

## D3 — Sin fallback a fake; fail-closed ante fallo del core

**Decisión**: No se añade ningún fallback. `_construir_core()` ya es **binario** (`CoreCuentasFake` si
`core_fake`, si no `CoreCuentasHttp`); no existe ni se introduce un camino "si el real falla, usa el fake".
Un fallo del core real se propaga como `CoreNoDisponible` y el handler lo mapea a `error_origen`
(genérico, sin detalles técnicos — Principio III). El arranque del MCP ya es **fail-closed** por el
verificador OIDC de `017` (no arranca sin identidad verificable fuera de modo prueba).

**Rationale**: FR-001/FR-004: en un producto bancario, ante un fallo de origen el cliente debe recibir un
error, nunca datos fabricados. Como `core_cuentas_url` siempre tiene un default, el caso "modo real sin
dirección" no ocurre; no hace falta un guardia nuevo de configuración.

**Alternativas descartadas**: *fallback a fake ante error del core* (para "no romper la demo"): rechazada
frontalmente — es exactamente la fuga que la feature elimina.

---

## D4 — Verificación viva end-to-end

**Decisión**: La verificación es un **quickstart repetible** con `docker compose` (no una eval automática,
que requeriría `ANTHROPIC_API_KEY` y red). Pasos y observables:
1. Levantar el stack; el core siembra su SQLite si está vacío (comportamiento de `021`).
2. Consultar cuentas y movimientos de un cliente y comprobar que coinciden con lo sembrado en el core (y
   que un dato que solo existía en el conjunto demo en memoria del fake **no** aparece — se puede
   distinguir modificando el seed del core).
3. Ejecutar un pago (preparar → confirmar) y verificar que la reserva/captura queda en el SQLite del core.
4. Modificar un dato directamente en el SQLite del core y confirmar que la nueva consulta lo refleja
   (prueba de que la fuente es el core, no memoria).
5. Reiniciar el stack y confirmar que el efecto del pago persiste (durabilidad, SC-006).
6. Apagar el core y confirmar que la consulta devuelve `error_origen`, sin datos de demostración (SC-004).

**Rationale**: cierra el gap que `021` dejó (validado solo offline) y cubre US3/FR-006. Observar el efecto
en el SQLite durable (no solo la respuesta del agente) demuestra que la fuente es el core.

**Alternativas descartadas**: *añadir una eval de comportamiento que ejercite el core real*: rechazada —
las evals de comportamiento se omiten sin `ANTHROPIC_API_KEY` y deben correr con **core fake** (dobles);
convertirlas en dependientes de red/servicios rompería la disciplina de la suite.

---

## D5 — No-regresión y confinamiento del doble a pruebas

**Decisión**: Se añade una prueba de invariante en `tests/unit/` (p. ej. `test_config.py`): `cargar_config()`
sin variables de entorno ⇒ `core_fake is False` (INV-023-1). El doble en memoria se conserva pero solo lo
instancian (a) las pruebas (inyección directa) y (b) `server.py` cuando `MANUBANK_CORE_FAKE=true` se fija
de forma explícita.

**Rationale**: convierte "core real por defecto" en una regla verificable (Principio IX) y protege contra
una regresión futura que reponga el fake como default. La suite offline sigue verde porque las pruebas no
dependen del default.

**Nota de alcance (fuera de esta feature)**: `src/mcp_reclamos/server.py` instancia `CoreCuentasFake()`
directamente en su arranque para validar pertenencia; eso pertenece al MCP de **reclamos** (su core real es
trabajo futuro) y queda explícitamente **fuera de alcance**. SC-003 ("0 rutas del producto que instancien
el doble") se evalúa sobre la ruta de **cuentas**.
