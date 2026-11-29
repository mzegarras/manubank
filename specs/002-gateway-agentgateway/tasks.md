---
description: "Lista de tareas — 002-gateway-agentgateway"
---

# Tasks: Integración vía MCP Gateway (agentgateway)

**Input**: Documentos de diseño en `/specs/002-gateway-agentgateway/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: INCLUIDOS. El plan (`plan.md §Technical Context → Testing`) especifica pruebas de
contrato e integración con dobles (sin red ni Claude), coherente con las puertas de calidad del
Principio V de la constitución.

**Organización**: por historia de usuario (US1 P1, US2 P2, US3 P2) para entrega incremental.

> ⚠️ **Solo entorno de prueba** (`MANUBANK_CORE_FAKE=true`). SEC-001 (datos en claro) sigue
> abierta. SEC-002 (tramo gateway→MCP sin token de aplicación) está registrada en `WARNING.MD` y
> se documenta en quickstart E4 — **no** se cierra en esta feature.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede correr en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: US1 / US2 / US3

---

## Phase 1: Setup (infraestructura compartida)

**Purpose**: estructura y gestión de secretos del nuevo componente.

- [X] T001 [P] Crear la carpeta `gateway/agentgateway/` y añadir a `.env.example` las entradas de secreto `MANUBANK_GATEWAY_APP_TOKEN` (lado agente) y `MANUBANK_GATEWAY_API_KEY` (lado gateway) con valores ficticios de prueba y comentario de que son secretos fuera del repo (ver `data-model.md §Credencial de aplicación`: `Credencial.MANUBANK_GATEWAY_APP_TOKEN`, `Credencial.MANUBANK_GATEWAY_API_KEY`).

---

## Phase 2: Foundational (prerrequisitos bloqueantes)

**Purpose**: configuración compartida de la que dependen el cliente del agente y las pruebas.

**⚠️ CRITICAL**: ninguna historia puede completarse hasta terminar esta fase.

- [X] T002 Añadir el campo `gateway_app_token` a `src/shared/config.py` leyendo `MANUBANK_GATEWAY_APP_TOKEN`, y documentar que `mcp_gateway_url` pasa a apuntar al gateway (ver `data-model.md §Puntos de configuración`: `Config.MANUBANK_MCP_GATEWAY_URL` = `http://agentgateway:3000/mcp` y `Credencial.MANUBANK_GATEWAY_APP_TOKEN`). No romper el default de modo prueba.

**Checkpoint**: configuración lista — las historias pueden empezar.

---

## Phase 3: User Story 1 - Todo el tráfico agente→MCP cruza el gateway (Priority: P1) 🎯 MVP

**Goal**: el agente alcanza el MCP de Cuentas **solo** a través de agentgateway, presentando una
credencial de aplicación; no existe ruta directa agente→MCP.

**Independent Test**: levantar el entorno y verificar que (a) un cliente autenticado consulta sus
cuentas con éxito a través del gateway (E1), y (b) con el gateway detenido la consulta falla de
forma controlada, sin ruta directa al MCP (E2).

### Tests for User Story 1 ⚠️ (escribir primero; deben FALLAR antes de implementar)

- [X] T003 [P] [US1] Test de contrato agente→gateway en `tests/contract/test_agent_gateway.py`: el cliente envía la credencial de aplicación y su único destino es `MANUBANK_MCP_GATEWAY_URL` (INV-A1, INV-A2); sin credencial válida la consulta resuelve `error_origen` (INV-A2/INV-A3), usando un doble del transporte.
- [X] T004 [P] [US1] Test de integración en `tests/integration/test_ruta_via_gateway.py`: ruta feliz vía gateway (E1) con `McpClientFake`/doble que exige credencial, y fallo controlado cuando el gateway no responde (E2 → `error_origen`), verificando que el `jwt_usuario` llega intacto (INV-G3).

### Implementation for User Story 1

- [X] T005 [P] [US1] Crear `gateway/agentgateway/config.yaml`: proxy MCP con `mcp.port: 3000`, política `apiKey` `mode: strict` con clave `$MANUBANK_GATEWAY_API_KEY`, política `cors` que expone `Mcp-Session-Id`, y **un único** target `mcp-cuentas` → `http://mcp-cuentas:8000/mcp` (ver `data-model.md §Gateway`: `Gateway.puerto_mcp`, `Gateway.politicas` (apiKey mode strict), `Gateway.targets`; contrato `contracts/gateway-mcp-proxy.md`). La clave NUNCA inline real: solo la referencia `$VAR`.
- [X] T006 [P] [US1] Extender `src/agent/clients/mcp_cuentas_http.py` para enviar la credencial de aplicación como cabecera de autorización (p. ej. `Authorization: Bearer <token>`) al abrir la sesión `streamable_http_client`, tomándola de la config (ver `data-model.md §Credencial de aplicación`: `Credencial.MANUBANK_GATEWAY_APP_TOKEN`). No alterar el reenvío de `jwt_usuario` (INV-G3) y no registrar la credencial (INV-A3).
- [X] T007 [US1] Modificar `docker-compose.yml`: añadir el servicio `agentgateway` (imagen `cr.agentgateway.dev/agentgateway:latest`, arranque `-f /config.yaml` montando `gateway/agentgateway/config.yaml`, puerto `3000`); definir las redes `manubank-borde` y `manubank-interna`; poner `agent` solo en `manubank-borde` apuntando `MANUBANK_MCP_GATEWAY_URL=http://agentgateway:3000/mcp`; poner `mcp-cuentas` solo en `manubank-interna` y **eliminar su puerto de host**; inyectar `MANUBANK_GATEWAY_APP_TOKEN` al agente y `MANUBANK_GATEWAY_API_KEY` al gateway (ver `data-model.md §Topología de red` y `§Puntos de configuración`). Cumple FR-001/FR-004/FR-006.

**Checkpoint**: US1 funcional y testeable de forma independiente (E1 + E2 verdes).

---

## Phase 4: User Story 2 - Arranque reproducible con Docker Compose (Priority: P2)

**Goal**: levantar gateway + agente + MCP con un solo comando, con el agente ya apuntando al
gateway, y sin dar por buena una consulta si el gateway aún no está listo.

**Independent Test**: `docker compose up --build` inicia los tres servicios y el agente resuelve
su destino MCP hacia el gateway sin cableado manual; si el gateway no está listo, el agente
refleja indisponibilidad.

### Tests for User Story 2 ⚠️

- [X] T008 [P] [US2] Test de configuración en `tests/contract/test_compose_arranque.py`: `docker-compose.yml` declara `agent.depends_on` de `agentgateway` con `condition: service_started` (ordena el arranque) y el gateway expone el puerto de readiness `15021`; el aislamiento de red (MCP sin puerto de host, agente solo en `manubank-borde`) también se verifica aquí (lectura estática del YAML).

### Implementation for User Story 2

- [X] T009 [US2] En `docker-compose.yml`, `depends_on: { agentgateway: { condition: service_started } }` en `agent` y exponer `15021` (readiness) del gateway. Nota: la imagen de agentgateway es distroless (sin shell/curl), por lo que NO lleva `HEALTHCHECK` de contenedor; la ventana "gateway aún no listo" la maneja el agente de forma elegante (conexión fallida → `error_origen`, FR-007/FR-008), verificado en ejecución.

**Checkpoint**: US1 y US2 funcionan de forma independiente; arranque de un comando verificado.

---

## Phase 5: User Story 3 - El gateway no expone servicios internos (Priority: P2)

**Goal**: el gateway publica únicamente la capacidad MCP del agente (cuentas) y ningún servicio
interno (core, tokenización).

**Independent Test**: revisar la configuración publicada del gateway y confirmar que solo aparece
el target de cuentas; 0 servicios internos accesibles a través de él.

### Tests for User Story 3 ⚠️

- [X] T010 [P] [US3] Test de configuración en `tests/contract/test_gateway_config.py`: `gateway/agentgateway/config.yaml` tiene **exactamente un** target cuyo nombre es `mcp-cuentas` y ninguna referencia a core ni tokenización (INV-G4 / SC-004; ver `data-model.md §Gateway`: `Gateway.targets`).

### Implementation for User Story 3

- [X] T011 [US3] Revisar y asegurar en `gateway/agentgateway/config.yaml` que no hay más targets ni rutas hacia core/tokenización, y que esos componentes no comparten la red de borde (FR-005, INV-G4; consistente con `data-model.md §Topología de red`).
- [X] T012 [P] [US3] Actualizar `gateway/registro-mcp-cuentas.md`: agentgateway como implementación del Gateway, qué se publica (solo `consultar_cuentas`) y qué NO (core, servicio de tokenización), y nota de SEC-002 en el tramo interior.

**Checkpoint**: las tres historias funcionan de forma independiente.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: verificación transversal, sin regresiones y validación end-to-end.

- [X] T013 [P] Verificar por `grep` que el agente (código y `docker-compose.yml`) no referencia `mcp-cuentas:8000` como destino: su único destino MCP es el gateway (INV-A1).
- [X] T014 Ejecutar `.venv/bin/python -m pytest -q` y confirmar sin regresiones de 001 (pertenencia, auditoría sin PII — FR-009/SC-006); SEC-001 sigue siendo el único FAIL esperado del Principio II.
- [X] T015 [P] Pasar `.venv/bin/ruff check src tests` y `.venv/bin/black src tests` sobre los archivos tocados.
- [X] T016 Ejecutar la validación de `quickstart.md` (E1–E5) con `docker compose`, incluida la comprobación de que desde el contenedor `agent` no hay ruta de red al MCP (E2) y el rechazo sin credencial (E3).
- [X] T017 [P] Confirmar que `WARNING.MD` (SEC-002) y la referencia por ID en los artefactos de la feature están coherentes; no duplicar la ficha.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias.
- **Foundational (Phase 2)**: depende de Setup. **Bloquea** todas las historias.
- **US1 (Phase 3)**: depende de Foundational. Es el MVP.
- **US2 (Phase 4)** y **US3 (Phase 5)**: dependen de Foundational; se apoyan en el `docker-compose.yml` y `config.yaml` creados en US1 (T005/T007), por lo que en la práctica siguen a US1.
- **Polish (Phase 6)**: depende de las historias deseadas completas.

### User Story Dependencies

- **US1 (P1)**: independiente; entrega la frontera efectiva y la credencial de borde.
- **US2 (P2)**: añade orden/readiness de arranque sobre el compose de US1; testeable aparte.
- **US3 (P2)**: acota la superficie publicada del `config.yaml` de US1; testeable aparte.

### Within Each User Story

- Tests ([P]) se escriben y FALLAN antes de implementar.
- US1: config.yaml / cliente (T005, T006 en paralelo) → wiring de compose (T007).

### Parallel Opportunities

- T003 y T004 (tests de US1) en paralelo.
- T005 y T006 (config.yaml y cliente del agente, archivos distintos) en paralelo; T007 después.
- T008 y T010 (tests de US2/US3) en paralelo entre sí.
- En Polish: T013, T015, T017 en paralelo.

---

## Parallel Example: User Story 1

```bash
# Tests de US1 juntos (deben fallar primero):
Task: "Test de contrato agente→gateway en tests/contract/test_agent_gateway.py"
Task: "Test de integración ruta vía gateway en tests/integration/test_ruta_via_gateway.py"

# Implementación de US1 en paralelo (archivos distintos):
Task: "Crear gateway/agentgateway/config.yaml (proxy MCP + apiKey strict + 1 target)"
Task: "Extender src/agent/clients/mcp_cuentas_http.py para enviar la credencial"
```

---

## Implementation Strategy

### MVP First (solo US1)

1. Fase 1 Setup → 2. Fase 2 Foundational → 3. Fase 3 US1.
4. **PARAR y VALIDAR**: E1 (ruta vía gateway) y E2 (sin gateway, falla). Demo del MVP: la frontera
   de confianza ya es efectiva.

### Incremental Delivery

1. Setup + Foundational → base lista.
2. US1 → frontera efectiva + credencial de borde (MVP).
3. US2 → arranque de un comando con readiness.
4. US3 → superficie publicada acotada a cuentas.
5. Polish → sin regresiones + validación quickstart.

---

## Notes

- `[P]` = archivos distintos, sin dependencias.
- No se escribe código de gateway: es configuración declarativa (`config.yaml`).
- SEC-001 y SEC-002 permanecen abiertas/aceptadas; no se cierran aquí.
- Commit tras cada tarea o grupo lógico; marcar `[X]` en esta lista al completar.
