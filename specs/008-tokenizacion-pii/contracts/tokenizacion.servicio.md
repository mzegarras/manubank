# Contrato — Servicio de tokenización (vault interno) `[008]`

Servicio HTTP **interno**, genérico, nunca publicado en el MCP Gateway (Principio X). Refina el
borrador `tokenizacion.yaml` v0.4.0 a un modelo genérico (tipo como dato, scope por tipo). Deriva de
`data-model.md` §1 y `research.md` D1–D8. Las invariantes `INV-T*` son verificables por prueba.

## Operaciones

| Método | Ruta | Scope requerido | Resultado |
|--------|------|-----------------|-----------|
| POST | `/v1/tokens` | `tokens:{tipo}:emitir` | 200 Emitidos \| 400 \| 401 \| 403 \| 429 |
| POST | `/v1/tokens/resolve` | `tokens:{tipo}:resolver` | 200 Resueltos \| 400 \| 401 \| 403 \| 404 \| 429 |
| DELETE | `/v1/conversations/{id}` | `conversaciones:revocar` | 204 (idempotente) \| 401 \| 403 |

Seguridad: `Authorization: Bearer` (token de aplicación, scope) + `X-User-Token` (JWT de usuario con
la terna). El contexto NUNCA se acepta en el body (FR-016). `DELETE` no exige `X-User-Token` (el
`conversationId` es UUID global; revoca toda la partición de ese id).

## Invariantes del vault

- **INV-T1 (opacidad)**: todo `id_ref` casa `^{prefijo}_[A-Za-z0-9_-]{22,}$`, es aleatorio (CSPRNG,
  ≥128 bits) y **no** es derivable del valor. Emitir dos valores distintos nunca produce el mismo
  `id_ref`. (FR-002)
- **INV-T2 (idempotencia por conversación)**: emitir el **mismo** `(tipo, valor)` en la misma
  partición devuelve el **mismo** `id_ref`, sin crear una relación nueva. En conversaciones distintas
  ⇒ `id_ref` distintos. (FR-006)
- **INV-T3 (enmascarado)**: `mostrar` revela a lo sumo los últimos 4 dígitos del valor normalizado y
  oculta el resto; se calcula al emitir y **no** se persiste. (FR-003/004)
- **INV-T4 (resolución interna)**: resolver un `id_ref` vigente en su partición devuelve exactamente
  el valor original. El `valor` es carga interna; el contrato de respuesta lo marca "no retornable al
  agente". (FR-008/010)
- **INV-T5 (anti-enumeración)**: `id_ref` inexistente, expirado, revocado, de otra partición (otro
  `sub`/`azp`/`conversacionId`) o de tipo sin scope producen una respuesta **indistinguible**
  (`TOKEN_NO_VALIDO`), sin pistas en el mensaje. La causa real solo va a auditoría. (FR-009)
- **INV-T6 (aislamiento estructural)**: toda operación opera solo dentro de la partición
  `p = hash(sub|azp|conversacionId)`. No se compara la terna al resolver; dos particiones nunca
  resuelven el `id_ref` de la otra. (FR-015)
- **INV-T7 (TTL por referencia)**: una referencia deja de resolver exactamente al cumplir 900 s
  (configurable) desde su emisión, con reloj inyectable. Fija, no deslizante. (FR-011/014)
- **INV-T8 (TTL de conversación, gana el menor)**: si la conversación expira (inactividad o tope
  absoluto) o se cierra, **todas** sus referencias dejan de resolver aunque no hayan cumplido sus
  900 s. A la inversa, pasados los 900 s la referencia no resuelve aunque la conversación siga viva.
  (FR-012/014)
- **INV-T9 (cierre idempotente)**: `DELETE /v1/conversations/{id}` responde 204 aunque la
  conversación no exista o ya esté cerrada, revoca todas sus referencias y no revela si existía.
  (FR-013)
- **INV-T10 (lote atómico)**: si algún ítem de un lote de emisión es inválido (p. ej. `ref`
  duplicado, `valor` vacío) ⇒ 400 `SOLICITUD_INVALIDA` y **no** se emite ninguna referencia del lote.
  (FR-007)
- **INV-T11 (scope por tipo)**: emitir/resolver un `tipo` cuyo scope no está en el token de
  aplicación ⇒ 403 `SCOPE_INSUFICIENTE`, auditado, sin revelar si el `id_ref` existía. (FR-017/D5)
- **INV-T12 (almacenamiento mínimo)**: el vault persiste solo `id_ref→(tipo,valor)` y el índice de
  idempotencia; nunca el `mostrar`, titular ni atributos extra. Las claves no contienen PII en claro
  (partición y `sub` hasheados). (FR-019/Principio XI)
- **INV-T13 (auditoría sin PII)**: cada emitir/resolver/cierre/denegado emite un registro con `sub`
  hasheado, `num_items` neutro, sin valor, sin `id_ref`, sin `mostrar`. (FR-021/Principio XI)
- **INV-T14 (sin fuga técnica)**: ningún mensaje de error expone el valor, la causa concreta de
  invalidez, trazas ni nombres internos. (FR-022)
- **INV-T15 (no en el Gateway)**: el servicio no figura como target en
  `gateway/agentgateway/config.yaml` y vive en una red sin el agente ni el Gateway. (Principio X / SC-006)

## Notas de entorno de prueba

- **SEC-005**: en pruebas el token de aplicación no se verifica criptográficamente (sin authorization
  server); el aislamiento recae en la red privada `manubank-vault`. INV-T11 se prueba con un stub de
  scopes inyectado, no con verificación real de firma.
