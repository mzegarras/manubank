# Quickstart / Validación — Servicio de tokenización genérico de PII `[008]`

Guía de validación end-to-end. No incluye código de implementación; referencia los contratos
(`contracts/*.md`), `data-model.md` y `research.md`.

## Prerrequisitos

- Entorno del repo: `.venv/bin/python -m pip install -e ".[dev]"` (añade `redis`, `fastapi`,
  `uvicorn` al instalar tras actualizar `pyproject.toml`).
- Para la validación offline no hace falta Redis, red ni `ANTHROPIC_API_KEY`.
- Para la validación Docker: Docker Compose.

## A. Validación offline (puerta automática, sin red)

Ejercita la **lógica del vault** (almacén en memoria con reloj inyectado) y la **integración** en las
tools (vía `TokenizacionFake` en conftest). Es la puerta de regresión (Principios IX).

```bash
.venv/bin/python -m pytest -q
```

Debe verificarse:

1. **Vault** (`tests/unit/test_tokenizacion_vault.py`) — cubre INV-T1..T14:
   - `id_ref` opaco con prefijo de tipo; dos valores ⇒ dos `id_ref` (INV-T1).
   - idempotencia por conversación: mismo `(tipo,valor)` ⇒ mismo `id_ref`; otra conversación ⇒ otro
     (INV-T2).
   - `mostrar` revela solo últimos 4 (INV-T3).
   - resolver devuelve el valor original (INV-T4).
   - anti-enumeración: inexistente/expirado/ajeno/sin-scope ⇒ misma respuesta (INV-T5/T11).
   - aislamiento por partición (INV-T6).
   - TTL fijo 15 min con reloj inyectado: a los 899 s resuelve, a los 901 s no (INV-T7).
   - TTL de conversación: cerrada/expirada ⇒ no resuelve aunque falten los 15 min (INV-T8/T9).
   - lote atómico: `ref` duplicado o `valor` vacío ⇒ no se emite nada (INV-T10).
   - auditoría sin PII: el registro no contiene valor, `id_ref`, `mostrar` ni `sub` en claro (INV-T13).

2. **SEC-001 cerrada** (`tests/integration/test_sec001_datos_en_claro.py`): el test objetivo (antes
   `xfail`) ahora **pasa**: `NUMERO_COMPLETO not in json.dumps(salida)` y la salida trae `id_ref` +
   `mostrar`. Se quita el `xfail` y se actualiza el comentario de cierre.

3. **SEC-003 cerrada** (`tests/integration/test_sec003_datos_en_claro.py`): ídem para el PAN.

4. **Integración cuentas/tarjetas** (`tests/integration/test_consulta_*`): `datos.cuentas[i]` /
   `datos.tarjetas[i]` traen `id_ref` + `mostrar`, sin número en claro; estados sin cambios.

5. **Evals estructurales** (`tests/evals/estructurales/`):
   - la salida de las tools no contiene PII en claro y sí `id_ref`+`mostrar`;
   - `system_prompt.md` no nombra tools, códigos ni el servicio de tokenización (Principio I);
   - el vault **no** es target en `gateway/agentgateway/config.yaml` (Principio X / INV-T15 / SC-006).

6. **Contratos** (`tests/contract/test_tokenizacion_servicio.py`): INV-T de resolución,
   anti-enumeración, scope y cierre idempotente contra la lógica del vault.

## B. Validación Docker (arquitectura completa, Principio X)

Levanta Redis + el servicio de tokenización en la red privada `manubank-vault`, con los MCP
tokenizando contra él.

```bash
docker compose build
docker compose up -d redis tokenizacion mcp-cuentas mcp-tarjetas agentgateway
# Pregunta real al agente (requiere ANTHROPIC_API_KEY en .env):
docker compose run --rm agent "¿me muestras mis cuentas?"
```

Debe verificarse:

1. **El agente recibe referencias, no números**: la respuesta se apoya en `id_ref` + `mostrar`
   (p. ej. "tu cuenta *** 1234"); el número completo nunca aparece.
2. **Aislamiento del vault** (Principio X / SC-006):
   - el servicio de tokenización **no** tiene puerto de host y **no** está en `manubank-borde`;
   - no es alcanzable desde el contenedor del agente;
   - no figura como target en el `config.yaml` del gateway.
   ```bash
   # El vault NO responde desde el borde (debe fallar/timeout):
   docker compose exec agent sh -c 'python -c "import httpx; httpx.get(\"http://tokenizacion:9002/\", timeout=2)"' || echo "OK: inalcanzable desde el agente"
   # Redis tampoco es alcanzable desde el agente:
   docker compose exec agent sh -c 'nc -z redis 6379' || echo "OK: redis aislado del borde"
   ```
3. **Caída del vault ⇒ error_origen** (FR-026): con `tokenizacion` detenido, la consulta de cuentas
   responde indisponibilidad con cortesía, **sin** exponer el número en claro.
   ```bash
   docker compose stop tokenizacion
   docker compose run --rm agent "¿me muestras mis cuentas?"   # informa indisponibilidad; sin PII
   ```

## C. Lint / formato

```bash
.venv/bin/ruff check src tests
.venv/bin/black --check src tests
```

## Resultado esperado (Definition of Done de la validación)

- `pytest -q` en verde, con SEC-001/003 **cerradas** (XPASS convertido en aserción de no-exposición).
- El vault cumple INV-T1..T15; la auditoría nunca contiene PII.
- El servicio de tokenización no es alcanzable desde el borde ni es target del Gateway.
- `WARNING.MD`: SEC-001/003 pasan a `Cerrada`; SEC-005 queda registrada (Media, solo prueba);
  nota aditiva en SEC-004.
