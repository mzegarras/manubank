# Contrato — Modo de datos del MCP de cuentas (023)

Esta feature no expone interfaz externa nueva ni cambia el contrato de las tools hacia el agente. El
"contrato" aquí son los **invariantes verificables por prueba** que garantizan que el producto usa el
core real y que el doble queda confinado a pruebas. Las pruebas de la Fase 2 (`/speckit-tasks`) deben
comprobar cada `INV-023-*`.

## INV-023-1 — Core real por defecto

`cargar_config()` invocado **sin** variables de entorno `MANUBANK_CORE_*` DEBE devolver `core_fake == False`.

- **Verificación**: prueba de unidad sobre `src.shared.config.cargar_config` (monkeypatch del entorno para
  limpiar `MANUBANK_CORE_FAKE`), afirmando `config.core_fake is False` y
  `config.core_cuentas_url.endswith(":9004")`.

## INV-023-2 — El doble no se instancia en la ruta del producto

Con el default (modo real), la construcción del core del MCP de cuentas (`_construir_core()`) DEBE
devolver el cliente HTTP, **no** `CoreCuentasFake`.

- **Verificación**: prueba que, con el entorno por defecto, `_construir_core()` devuelve una instancia de
  `CoreCuentasHttp` (y que con `MANUBANK_CORE_FAKE=true` devuelve `CoreCuentasFake`, confirmando el opt-in
  explícito). No requiere red: `CoreCuentasHttp.__init__` es perezoso.

## INV-023-3 — Fail-closed ante fallo del core (sin fallback a fake)

Si el core real no responde o devuelve error, el handler de cuentas/movimientos/pago DEBE producir el
estado `error_origen`; en ningún caso DEBE devolver datos de demostración.

- **Verificación**: prueba de contrato con un doble de `CoreCuentasClient` que lanza `CoreNoDisponible`;
  el resultado de la tool DEBE ser `error_origen` (mensaje genérico, sin detalles técnicos) y **no** debe
  aparecer ningún dato del conjunto demo.

## INV-023-4 — Sin cambios de contrato hacia el LLM

Schemas de tools, descripciones (docstrings del MCP) y system prompt DEBEN permanecer idénticos; el core
DEBE seguir **sin** ser target del gateway.

- **Verificación**: las evals estructurales existentes (Principios I/II/X) siguen verdes sin modificación;
  `gateway/agentgateway/config.yaml` no cambia (diff vacío para esta feature).

## INV-023-5 — Suite offline sin red

La suite completa de pruebas DEBE pasar sin acceso a red ni servicios externos, inyectando el doble en
memoria.

- **Verificación**: `pytest -q` en una máquina sin red ni servicios levantados pasa en verde; ninguna
  prueba abre conexión al core real.

## Fuera de alcance (no invariante de esta feature)

- El canje de token delegado MCP→core (OBO) sigue **relajado** (SEC-017): el core verifica el JWT de
  usuario por firma y la pertenencia por `sub`, pero el tramo no porta audiencia/scope delegados. No se
  prueba su cierre aquí.
- El uso de `CoreCuentasFake` por `src/mcp_reclamos/server.py` (MCP de reclamos) queda fuera de alcance.
