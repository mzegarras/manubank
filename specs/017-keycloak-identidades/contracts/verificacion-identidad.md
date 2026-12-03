# Contrato — Verificación de identidad del usuario (`VerificadorJwt`) `[017]`

Ámbito: verificación del **JWT de usuario** en la frontera. Implementado por
`src/shared/seguridad/verificacion.py` e inyectado en los handlers de los MCP y el vault. Prueba de
contrato: `tests/contract/test_verificacion_identidad.py`.

## Interfaz

```text
Protocol VerificadorJwt:
    validar(token: str | None) -> ContextoDeSeguridad   # lanza ContextoInvalido
```

## Invariantes

- **INV-K1** — Un JWT **válido** (firma RS256 del realm, no expirado, `iss` y `aud` correctos, con la
  terna) ⇒ `validar` devuelve `ContextoDeSeguridad(sub, azp, conversacion_id)` correctos.
- **INV-K2** — Firma **inválida** (o claims manipulados sin re-firmar) ⇒ `ContextoInvalido` (el
  handler lo mapea a `no_autenticado`), **sin** consultar core ni vault.
- **INV-K3** — JWT **expirado** (`exp` pasado) o **aún no válido** (`nbf` futuro) ⇒ `ContextoInvalido`.
  `decode` se invoca con `options={"require": ["exp"]}` (exp obligatorio en la ruta OIDC).
- **INV-K4** — `iss` distinto del emisor esperado ⇒ `ContextoInvalido`.
- **INV-K5** — `aud` que no incluye la audiencia esperada del JWT de usuario ⇒ `ContextoInvalido`
  (anti-confusión de credenciales, FR-010: un **app-token** presentado como JWT de usuario falla `aud`).
- **INV-K6** — `alg=none` o algoritmo distinto de los permitidos ⇒ `ContextoInvalido`. `decode` fija
  `algorithms=["RS256"]` (FR-004); nunca se acepta `none` ni confusión HS/RS.
- **INV-K7** — Token **ausente/vacío** o **sin la terna** completa ⇒ `ContextoInvalido`.
- **INV-K8** — **Rotación de claves**: tras rotar la clave del realm, un JWT firmado con la clave nueva
  se verifica correctamente sin reconfiguración (el cliente JWKS re-descubre por `kid` desconocido).

## Fábrica y fail-closed (D3 / FR-011a)

- **INV-K1f** — `verificador_desde_config(config)` con `auth_fake=true` ⇒ `VerificadorSinFirma`
  (ruta de prueba explícita).
- **INV-K2f** — Con `auth_fake=false` y **sin** `oidc_issuer`/`jwks` ⇒ lanza `ConfiguracionInsegura`
  (el servicio **no arranca**). El guardia se ejerce en el entrypoint, no en la importación del módulo
  (la introspección de `tools/list` en evals no lo dispara).

## No-regresión (Principio IV)

- **INV-K3r** — El `VerificadorJwt` opera **dentro** de la tool/handler; el `jwt_usuario` sigue siendo
  argumento excluido del schema visible al LLM (no se documenta en el docstring). La eval estructural de
  identidad (`tests/evals/estructurales/test_identidad_no_visible.py`) debe seguir verde.

## Pruebas (sin red)

Se usa un **par RSA de prueba** generado en el test para firmar JWTs y un `PyJWKClient` apuntado a un
JWKS servido en memoria (o `VerificadorOIDC` con la clave pública inyectada), de modo que la verificación
se prueba **sin** Keycloak ni red.
