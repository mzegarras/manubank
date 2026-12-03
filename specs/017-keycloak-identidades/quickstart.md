# Quickstart / Validación — Identidades con Keycloak (`017`)

Guía de validación end-to-end. Prerrequisitos: `docker compose` y el entorno del repo
(`.venv` con `pip install -e ".[dev]"`). Referencias de detalle: [data-model.md](./data-model.md),
[contracts/](./contracts/), [research.md](./research.md).

> **Nota de versión / SPIKES (T0, como hizo `[011]`)**: antes de cablear, validar contra las versiones
> fijadas: (a) sintaxis de la **política JWT** y el **backend-auth** de `agentgateway v1.7.0` (D6);
> (b) forma de envolver la app ASGI del `MCPServer` con **middleware** de verificación (D7); (c) mapper
> de **`conversacionId`** por-parámetro en la versión fijada de **Keycloak** (D5). Si alguno difiere,
> aplicar el *fallback* documentado en research.md **sin** cambiar el comportamiento observable.

## 0. Pruebas sin red (determinista, puerta automática)

```bash
.venv/bin/python -m pytest -q \
  tests/unit/test_verificacion.py \
  tests/unit/test_cliente_credenciales.py \
  tests/contract/test_verificacion_identidad.py \
  tests/contract/test_tokens_servicio_y_hops.py \
  tests/contract/test_keycloak_realm.py \
  tests/integration/test_sec011_identidad_verificada.py \
  tests/evals/estructurales/test_identidad_no_visible.py
```
Esperado: verde. Cubre INV-K1..K23 con par RSA de prueba (sin Keycloak) y `VerificadorSinFirma`.

## A. SEC-011 — identidad verificada (cierre)

1. Con `VerificadorOIDC` (clave pública de prueba) y la verificación activa:
   - JWT válido ⇒ se resuelve la pertenencia de `cli-001`.
   - JWT con `sub` **forjado** (re-armado sin re-firmar) ⇒ `no_autenticado` (INV-K2), sin tocar core.
   - JWT **expirado** ⇒ `no_autenticado` (INV-K3).
2. Esperado: el test objetivo `test_sec011_identidad_verificada.py` pasa (ya no `xfail`).

## B. Fail-closed de arranque (C4 / INV-K2f)

```bash
# Sin OIDC configurado y sin flag de prueba ⇒ el servicio NO arranca.
MANUBANK_AUTH_FAKE=false .venv/bin/python -m src.mcp_cuentas.server    # => ConfiguracionInsegura
# Ruta de prueba explícita ⇒ arranca con verificación relajada.
MANUBANK_AUTH_FAKE=true MANUBANK_MCP_TRANSPORT=streamable-http .venv/bin/python -m src.mcp_cuentas.server
```

## C. Entorno compuesto (Keycloak + los 3 tramos)

```bash
docker compose build
docker compose up -d keycloak      # importa keycloak/realms/manubank-realm.json (--import-realm)
# Esperar readiness del realm; luego el resto:
docker compose up -d
```

1. **Usuario**: minar el JWT de prueba vía el helper (direct-grant) y pasarlo al agente fuera de banda:
   ```bash
   export MANUBANK_DEMO_JWT="$(.venv/bin/python scripts/token_usuario.py --sub cli-001 --conv conv-demo-1)"
   docker compose run --rm agent "¿me muestras mis cuentas?"
   ```
   Esperado: responde con las cuentas de `cli-001` (JWT verificado por el MCP vía JWKS).

2. **Tramo agente→gateway** (INV-K12): sin token de servicio válido, el borde rechaza antes de MCP/modelo.
3. **Tramo gateway→MCP** (INV-K13): una invocación **directa** al MCP desde la red interna **sin** el
   app-token del gateway ⇒ 401 (ya no basta el aislamiento de red).
4. **Tramo MCP→vault** (INV-K15/K16): el vault exige `aud=manubank-vault` + scope del tipo; un token sin
   scope ⇒ 403. El MCP ante 401/403 ⇒ `error_origen` (nunca número en claro).

## D. Frontera de confianza preservada (Principio X / INV-K23)

- El agente (red `borde`) alcanza `keycloak` y `agentgateway`, pero **no** `mcp-cuentas` ni
  `tokenizacion` (no comparte `interna`/`vault`). Verificar que una conexión directa del contenedor del
  agente a `mcp-cuentas:8000` **falla** (sin ruta), mientras `keycloak:8080` responde.
- Keycloak **no** aparece como `target` en `gateway/agentgateway/config.yaml`.

## E. Rotación de claves (INV-K8)

- Rotar la clave de firma del realm en Keycloak y emitir un JWT nuevo; sin reiniciar los servicios, la
  verificación sigue funcionando (el `PyJWKClient` re-descubre por `kid`).

## F. No-regresión

```bash
.venv/bin/python -m pytest -q      # suite completa + evals estructurales (I/III/IV/VII/X/XI)
```
- El system prompt no cambia (I); el JWT (de usuario y app-token) no aparece en schemas/descripciones
  de tools (IV); no hay estados nuevos (III).

## Brechas (ver WARNING.MD tras la fase final)

- **SEC-011** CERRADA; **SEC-002/SEC-005** cierre parcial (remanente mTLS); **SEC-012** NUEVA (consola
  de admin de Keycloak / credenciales de realm de prueba sin endurecer, clase SEC-006).
