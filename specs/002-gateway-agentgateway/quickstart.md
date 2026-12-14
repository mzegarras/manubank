# Quickstart / Validación: Integración vía MCP Gateway (agentgateway)

**Feature**: 002-gateway-agentgateway | **Date**: 2026-11-29

Guía de validación de la frontera agente ⇄ **agentgateway** ⇄ MCP de Cuentas. Prueba los
requisitos observables de la spec. Detalles de configuración en
[`contracts/`](./contracts/) y [`data-model.md`](./data-model.md). Implementación en `tasks.md`.

> ⚠️ **Solo entorno de prueba** (`MANUBANK_CORE_FAKE=true`): SEC-001 sigue abierta (datos en
> claro hacia el LLM). SEC-002 (tramo interior sin token de aplicación) está documentada en E4.

> ✅ **Validado en ejecución (2026-11-29, agentgateway v1.7.0)**: E1 (ruta vía gateway → `ok`),
> E2 (gateway detenido → `error_origen`), E3/E3b (sin/mala credencial → **401**, no alcanza el
> MCP) e INV-G3 (JWT intacto: cli-002 → `sin_cuentas`) se comprobaron contra el gateway real con
> el cliente del agente (sin Claude). La ruta LLM completa de E1 (que invoca Claude) requiere
> `ANTHROPIC_API_KEY` y queda para ejecución del usuario.

## Prerrequisitos

- Docker + Docker Compose.
- `.env` con `ANTHROPIC_API_KEY` y `MANUBANK_GATEWAY_APP_TOKEN` (valor ficticio de prueba; ver
  `.env.example`). El mismo valor debe estar disponible para el gateway como
  `MANUBANK_GATEWAY_API_KEY`.
- Rama `002-gateway-agentgateway`.

## Arranque (SC-003)

```bash
docker compose up --build
# Levanta: agentgateway (:3000), mcp-cuentas (red interna, sin puerto de host) y agent.
# El agente queda apuntando a http://agentgateway:3000/mcp sin cableado manual adicional.
```

Comprobación: los tres servicios inician y el agente resuelve su destino MCP hacia el gateway.

---

## E1 — Ruta feliz a través del gateway (FR-001, FR-003, FR-004, SC-001, SC-005)

```bash
docker compose run --rm agent "¿me muestras mis cuentas?"
```

**Esperado**: el agente responde con el resumen de cuentas del cliente de prueba, con tono amable.
La petición MCP viajó agente → **gateway** → MCP de Cuentas; el JWT de usuario llegó intacto al
MCP (la pertenencia aguas arriba devolvió solo las cuentas de ese `sub`). Equivale a la ruta de
001, ahora pasando por el gateway.

---

## E2 — Sin gateway, no hay ruta alternativa (FR-006, SC-002) — INV-G1 / INV-M5

```bash
docker compose stop agentgateway
docker compose run --rm agent "¿me muestras mis cuentas?"
```

**Esperado**: la consulta **falla de forma controlada** (el agente informa indisponibilidad e
invita a reintentar, sin inventar datos). El agente **no** puede alcanzar `mcp-cuentas` por otra
ruta: no comparte red con él y el MCP no publica puerto de host. Comprobación adicional:

```bash
# Desde el contenedor del agente, el MCP no es alcanzable por red:
docker compose exec agent sh -c 'getent hosts mcp-cuentas || echo "sin ruta al MCP"'
```

---

## E3 — Sin credencial de aplicación, el gateway rechaza (FR-011, SC-007) — INV-G2 / INV-A2

Reiniciar el gateway y ejecutar el agente **sin** `MANUBANK_GATEWAY_APP_TOKEN` (o con un valor
inválido):

```bash
docker compose start agentgateway
MANUBANK_GATEWAY_APP_TOKEN="" docker compose run --rm -e MANUBANK_GATEWAY_APP_TOKEN agent "¿me muestras mis cuentas?"
```

**Esperado**: el gateway rechaza la petición (política `apiKey mode: strict`); la petición **no**
llega al MCP. El agente lo trata como indisponibilidad (`error_origen`) y responde con cortesía.
La credencial no aparece en la respuesta ni en los logs (INV-A3).

---

## E4 — El gateway no expone servicios internos (FR-005, SC-004) — INV-G4

Revisión de la configuración publicada:

```bash
grep -A3 "targets:" gateway/agentgateway/config.yaml   # debe haber UN solo target: mcp-cuentas
```

**Esperado**: el gateway declara **solo** el target `mcp-cuentas`. Ni el core ni el servicio de
tokenización son targets ni comparten la red de borde ⇒ 0 servicios internos accesibles por el
gateway.

> ⚠️ **SEC-002 (documentada, no bloqueante)**: el tramo gateway→MCP no exige token de aplicación
> (se apoya en aislamiento de red). Hoy, una carga dentro de `manubank-interna` con un JWT de
> usuario válido podría invocar el MCP sin credencial de aplicación. Tras remediar (auth mutua
> gateway→MCP), esa invocación directa debe ser rechazada. Ver [`WARNING.MD`](../../docs/WARNING.MD).

---

## E5 — Sin regresiones en los controles de 001 (FR-009, SC-006)

```bash
.venv/bin/python -m pytest -q      # unit/contract/integration con dobles; no requieren red
```

**Esperado**: la suite de 001 sigue verde (pertenencia por JWT, auditoría sin PII). Se añaden los
tests de contrato de esta feature (credencial requerida, destino = gateway). SEC-001 sigue siendo
el único FAIL esperado/registrado del Principio II.

---

## Resumen de cobertura

| Escenario | Requisitos | Invariantes |
|-----------|------------|-------------|
| E1 | FR-001, FR-003, FR-004, SC-001, SC-005 | INV-G3 |
| E2 | FR-006, SC-002 | INV-G1, INV-M5 |
| E3 | FR-011, SC-007 | INV-G2, INV-A2, INV-A3 |
| E4 | FR-005, SC-004 | INV-G4 (+ nota SEC-002) |
| E5 | FR-009, SC-006 | sin regresión de 001 |
