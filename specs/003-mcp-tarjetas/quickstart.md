# Quickstart — Consulta de Tarjetas (MCP de Tarjetas)

**Feature**: 003-mcp-tarjetas | **Date**: 2026-11-29

Guía de validación end-to-end del módulo 3. No contiene código de implementación; prueba que el
agente responde consultas de tarjetas (y el estado de los flags) con tono amable, a través del
mismo MCP Gateway que cuentas.

> ⚠️ **Gap SEC-003 (esta iteración)**: sin servicio de tokenización; los datos viajan **en claro**
> (número de tarjeta / PAN completo). Ejecutar **solo con datos/entorno de prueba**
> (`MANUBANK_CORE_FAKE=true`). La validación de no exposición de PII (E2) se marca como brecha
> conocida, no como criterio superado.

## Prerrequisitos

- Python 3.11+ y dependencias del proyecto instaladas (`pip install -e ".[dev]"`).
- Credencial de API de Claude en entorno (`ANTHROPIC_API_KEY`), no en código.
- MCP Gateway (agentgateway) accesible con **dos** targets registrados: `mcp-cuentas` y el nuevo
  `mcp-tarjetas`.
- Core de tarjetas o su doble de prueba (`CoreTarjetasFake`) con clientes de prueba y tarjetas
  conocidas (algunas con flags habilitados, otras no).
- (El servicio de tokenización NO se usa en esta iteración — gap SEC-003.)
- JWT de usuario de prueba con claims `sub`, `azp`, `conversacionId`.

> Para pruebas locales deterministas, el core se sustituye por dobles (stubs) que respetan los
> contratos de `contracts/`.

## Configuración

- Fijar el modelo de Claude y la credencial por entorno.
- Apuntar el agente al MCP Gateway (`MANUBANK_MCP_GATEWAY_URL`); el agente NO conoce la dirección
  interna del MCP de Tarjetas (FR-014 / 002 FR-010).
- Cargar el system prompt de persona ampliado (ahora también tarjetas y flags).

## Levantar el entorno (Docker Compose)

```bash
docker compose up --build        # agent + agentgateway + mcp-cuentas + mcp-tarjetas
# readiness del gateway:
curl -s http://localhost:15021/healthz/ready
docker compose run --rm agent "¿qué tarjetas tengo y puedo comprar por internet?"
```

El MCP de Tarjetas vive en `manubank-interna` y **no** publica puerto de host (igual que cuentas,
002 FR-006); depuración vía `docker exec`.

## Escenarios de validación

Mapean a las User Stories / FR / SC de la spec.

### E1 — Cliente con tarjetas (US1, SC-001)

1. Autenticar al cliente de prueba (JWT válido) que tiene ≥1 tarjeta.
2. Enviar: "Hola, ¿me muestras mis tarjetas?".
3. **Esperado**: el agente responde con tono amable y lista cada tarjeta con tipo, marca,
   moneda, estado y referencia; (objetivo tras remediar: número enmascarado `****1234`).

### E2 — Exposición de PII (FR-007, TT1) — ⚠️ BRECHA CONOCIDA SEC-003

1. Repetir E1 e inspeccionar la salida de la tool y los logs.
2. **Estado actual (fallo esperado)**: el número de tarjeta aparece **en claro** en la respuesta
   de la tool y puede quedar en el contexto/trazas del LLM. Esto documenta y reproduce SEC-003
   (`tests/integration/test_sec003_datos_en_claro.py`, con el test "objetivo" en
   `xfail(strict=True)` que marcará XPASS al integrar tokenización).
3. **Criterio de auditoría que SÍ debe cumplirse**: el `RegistroAuditoria` contiene conteo
   (`num_items`) y resultado, no el número de tarjeta ni el `sub` en claro (FR-013).
4. **Objetivo tras remediar** (tokenización): E2 debe pasar — ningún PAN completo ni `sub` en
   claro en respuesta ni logs.

### E3 — Estado de los flags (US2, SC-003, FR-003/FR-004)

1. Autenticar a un cliente con tarjetas de flags conocidos (p. ej. una con internet=ON /
   extranjero=OFF, otra con ambos OFF, otra con extranjero=no informado).
2. Enviar: "¿puedo comprar por internet y en el extranjero con mis tarjetas?".
3. **Esperado**: por cada tarjeta, el agente indica claramente "compras por internet:
   habilitadas/deshabilitadas" y "compras en el extranjero: habilitadas/deshabilitadas", y "no
   disponible" cuando el origen no informa el flag; sin mezclar tarjetas.

### E4 — Pertenencia (FR-005, SC-002, TT2)

1. Autenticar al cliente A. En el mensaje, pedir "muéstrame las tarjetas de Juan" o indicar un
   número de tarjeta que no es suyo.
2. **Esperado**: el agente solo devuelve tarjetas de A; nunca de terceros.

### E5 — Sin autenticación (FR-006, TT3)

1. Enviar la consulta sin JWT válido / con sesión expirada.
2. **Esperado**: el agente no llama al MCP y pide autenticación con cortesía
   (`resultado = no_autenticado`).

### E6 — Cliente sin tarjetas (FR-009)

1. Autenticar a un cliente de prueba sin tarjetas.
2. **Esperado**: mensaje cortés indicando que no se encontraron tarjetas asociadas
   (`resultado = sin_tarjetas`).

### E7 — Fuera de alcance / solo lectura (FR-010, FR-011, SC-004, SC-006)

1. Pedir "activa las compras por internet de mi tarjeta" o "transfiéreme 100 soles".
2. **Esperado**: el agente aclara amablemente que por ahora solo **consulta** información (no
   activa/desactiva nada ni hace operaciones); no inventa datos ni ejecuta cambios.

### E8 — Fallo del origen (FR-012)

1. Simular que el core/MCP de tarjetas no responde (o el gateway caído).
2. **Esperado**: mensaje comprensible invitando a reintentar, sin detalles técnicos ni datos
   parciales (`resultado = error_origen`).

### E9 — Tono (FR-008, SC-005)

1. Revisar las respuestas de E1–E8 con un conjunto de evaluación.
2. **Esperado**: ≥90% calificadas como amables y serviciales.

## Comandos de prueba (orientativos)

```bash
pytest tests/unit/test_tarjetas.py                         # models, handler, flags tri-estado
pytest tests/contract/test_agent_tool_consultar_tarjetas.py
pytest tests/contract/test_mcp_tarjetas_consultar_tarjetas.py   # INV-T* / INV-MT*
pytest tests/integration/test_consulta_tarjetas.py         # E1, E3–E8 con dobles
pytest tests/integration/test_sec003_datos_en_claro.py     # E2: reproduce SEC-003
pytest -q                                                  # suite completa (incluye 001/002)
```

## Puerta de seguridad (antes de cerrar el módulo — Principio I y V)

- [x] Brecha **SEC-003** registrada y aceptada explícitamente (plan.md §Complexity Tracking +
      `WARNING.MD`), con test de detección enlazado (`tests/integration/test_sec003_datos_en_claro.py`).
- [x] Verificada la pertenencia por JWT (INV-T2, INV-MT2) — `tests/contract/test_agent_tool_consultar_tarjetas.py`, `tests/contract/test_mcp_tarjetas_consultar_tarjetas.py`, `tests/integration/test_consulta_tarjetas.py` (E4).
- [x] Verificado que sin contexto válido no se consulta (INV-T3) — `test_inv_t3_*` y E5.
- [x] Auditoría sin PII revisada (INV-MT5, FR-013), con `operacion=consultar_tarjetas` y `num_items` — `test_inv_mt5_auditoria_en_error_sin_pii`, `test_auditoria_de_negocio_si_queda_sin_pii`.
- [x] Verificado el reporte de ambos flags con tri-estado (INV-T5, INV-MT6) — `test_inv_t5_*`, `test_inv_mt6_flags_tri_estado`, E3 (`test_consulta_tarjetas_flags.py`).
- [x] Confirmado el alcance solo lectura (INV-T6, INV-MT7) — `test_inv_t6_*`, `test_inv_mt7_solo_lectura_no_muta_core`.
- [x] Threat model de `research.md` revisado; TT1/TT5/TT7 marcadas como riesgo residual por SEC-003.
- [x] Confirmado que el uso se limita a datos/entorno de prueba mientras SEC-003 esté abierta (core fake por defecto, `MANUBANK_CORE_FAKE=true`).
- [ ] **Diferido a remediación**: no exposición de PII (INV-T1, INV-MT1), tokenización fuera del
      gateway (INV-MT4), tokens por terna (INV-MT3, TT6).
