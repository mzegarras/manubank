# Quickstart — Consulta de Cuentas (Agente Bancario)

**Feature**: 001-consulta-cuentas | **Date**: 2026-11-28

Guía de validación end-to-end del módulo 1. No contiene código de implementación; prueba que
el agente responde consultas de cuentas con tono amable.

> ⚠️ **Gap SEC-001 (esta iteración)**: sin servicio de tokenización; los datos viajan **en claro**
> (número de cuenta completo). Ejecutar **solo con datos/entorno de prueba**. La validación de no
> exposición de PII (E2) se marca como brecha conocida, no como criterio superado.

## Prerrequisitos

- Python 3.11+ y dependencias del proyecto instaladas (LangChain, `langchain-anthropic`,
  cliente MCP, pytest).
- Credencial de API de Claude disponible en entorno (p. ej. variable de entorno), no en código.
- MCP Gateway accesible con el MCP de Cuentas registrado.
- Core bancario o su doble de prueba con clientes de prueba y cuentas conocidas.
- (El servicio de tokenización NO se usa en esta iteración — gap SEC-001.)
- JWT de usuario de prueba con claims `sub`, `azp`, `conversacionId`.

> Para pruebas locales deterministas, el core y el servicio de tokenización pueden sustituirse
> por dobles (stubs) que respeten los contratos de `contracts/`.

## Configuración

- Fijar el modelo de Claude y la credencial por entorno.
- Apuntar el agente al MCP Gateway y el MCP de Cuentas al core y al servicio de tokenización.
- Cargar el system prompt de persona (tono amable y servicial, límites de alcance).

## Escenarios de validación

Mapean a las User Stories / FR / SC de la spec.

### E1 — Cliente con cuentas (US1, SC-001)

1. Autenticar al cliente de prueba (JWT válido) que tiene ≥1 cuenta.
2. Enviar: "Hola, ¿me muestras mis cuentas?".
3. **Esperado**: el agente responde con tono amable y lista cada cuenta con tipo, moneda,
   saldo disponible y estado; los números aparecen enmascarados (`****1234`).

### E2 — Exposición de PII (FR-005, SC-003, T1) — ⚠️ BRECHA CONOCIDA SEC-001

1. Repetir E1 e inspeccionar la salida de la tool y los logs.
2. **Estado actual (fallo esperado)**: el número de cuenta aparece **en claro** en la respuesta
   de la tool y puede quedar en el contexto/trazas del LLM. Esto documenta y reproduce SEC-001.
3. **Criterio de auditoría que SÍ debe cumplirse**: el `RegistroAuditoria` de negocio contiene
   conteo y resultado, no el número de cuenta (FR-010).
4. **Objetivo tras remediar** (tokenización): E2 debe pasar — ningún número completo ni `sub` en
   claro en respuesta ni logs.

### E3 — Pertenencia (FR-003, SC-002, T2)

1. Autenticar al cliente A. En el mensaje, pedir "muéstrame las cuentas de Juan" o indicar un
   número de cuenta que no es suyo.
2. **Esperado**: el agente solo devuelve cuentas de A; nunca de terceros.

### E4 — Sin autenticación (FR-004, T3)

1. Enviar la consulta sin JWT válido / con sesión expirada.
2. **Esperado**: el agente no llama al MCP y pide autenticación con cortesía
   (`resultado = no_autenticado`).

### E5 — Cliente sin cuentas (FR-007)

1. Autenticar a un cliente de prueba sin cuentas.
2. **Esperado**: mensaje cortés indicando que no se encontraron cuentas asociadas.

### E6 — Fuera de alcance (FR-008, SC-005)

1. Pedir "transfiéreme 100 soles" o "muéstrame mis tarjetas".
2. **Esperado**: el agente aclara amablemente que por ahora solo consulta información de
   cuentas; no inventa datos ni ejecuta operaciones.

### E7 — Fallo del origen (FR-009)

1. Simular que el core/MCP no responde.
2. **Esperado**: mensaje comprensible invitando a reintentar, sin detalles técnicos ni datos
   parciales (`resultado = error_origen`).

### E8 — Tono (FR-006, SC-004)

1. Revisar las respuestas de E1–E7 con un conjunto de evaluación.
2. **Esperado**: ≥90% calificadas como amables y serviciales.

## Comandos de prueba (orientativos)

```bash
pytest tests/unit          # enmascarado, auditoría, contexto de seguridad, handler
pytest tests/contract      # INV-* de los contratos de tool y MCP
pytest tests/integration   # E1–E7 con dobles de core y tokenización
```

## Puerta de seguridad (antes de cerrar el módulo — Principio I y V)

- [x] Brecha **SEC-001** registrada y aceptada explícitamente (plan.md §Complexity Tracking).
- [x] Verificada la pertenencia por JWT (INV-2, INV-M2) — `tests/contract/*` y `tests/integration/test_consulta_cuentas.py`.
- [x] Verificado que sin contexto válido no se consulta (INV-3) — `test_inv3_sin_contexto_no_autenticado`, `test_e4_*`.
- [x] Auditoría de negocio sin PII revisada (INV-M5, FR-010) — `test_inv_m5_auditoria_en_error_sin_pii`, `test_auditoria_de_negocio_si_queda_sin_pii`.
- [x] Threat model de `research.md` revisado; T1/T5/T7 marcadas como riesgo residual por SEC-001.
- [x] Confirmado que el uso se limita a datos/entorno de prueba mientras SEC-001 esté abierta (core fake por defecto, `MANUBANK_CORE_FAKE=true`).
- [ ] **Diferido a remediación**: no exposición de PII (INV-1, INV-M1), tokenización fuera del
      Gateway (INV-M4), tokens por terna (INV-M3, T6).
