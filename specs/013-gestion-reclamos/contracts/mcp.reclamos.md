# Contrato — MCP de Reclamos: `preparar_reclamo`, `presentar_reclamo`, `consultar_reclamos`

MCP nuevo `src/mcp_reclamos/`, publicado como **target nuevo** del agentgateway. Formato interno del
MCP `{resultado, …}`; la tool del agente lo transforma a `{estado, mensaje, datos}` (ver
`agent-tool.reclamos.md`). No usa el vault.

## Autenticación y contexto

- Cada handler recibe el **JWT del usuario** y extrae la terna (`sub`, `azp`, `conversacion_id`) con
  `validar_jwt`/`ContextoDeSeguridad`. Sin JWT válido ⇒ `no_autenticado` antes de tocar el core.
- La pertenencia se resuelve **aguas arriba** con el JWT; ningún identificador del mensaje prueba
  propiedad.

## Entrada

- `preparar_reclamo`: `id_movimiento: str` (no sensible), `motivo: Motivo` (enum cerrado),
  `descripcion: str`. **No** recibe identidad del cliente.
- `presentar_reclamo`: `token_confirmacion: str`. **No** recibe nada más del negocio.
- `consultar_reclamos`: `folio: str | None` (selector opcional).

## Procesamiento (orden obligatorio)

Ver `data-model.md` §"Orden fijo de los handlers". Resumen: JWT → (preparar: buscar movimiento +
pertenencia → emitir token) / (presentar: validar token → crear/replay) / (consultar: listar) →
auditar → devolver.

## Salida

- `preparar_reclamo` ⇒ `{resultado, detalle?, token_confirmacion?}`.
- `presentar_reclamo` ⇒ `{resultado, comprobante?}` con `comprobante = {folio, estado, id_movimiento}`.
- `consultar_reclamos` ⇒ `{resultado, reclamos: ResumenReclamo[]}`.
- **Ninguna** salida incluye el número de producto (cuenta/tarjeta).

## Invariantes (verificables)

- **INV-MR1**: `presentar_reclamo` **nunca** crea un reclamo sin un `token_confirmacion` válido
  (presente, no expirado, de la terna, pendiente o consumido). Token ausente/ inválido/ expirado/
  ajeno ⇒ **no** se llama a `core.crear_reclamo` y el estado es de fallo de confirmación. *(Principio
  VIII; test del Principio VIII).*
- **INV-MR2**: El `token_confirmacion` lo **emite** `preparar_reclamo` (CSPRNG, no adivinable), es de
  **un solo uso**, de **vida corta** y está **ligado a la terna**. Un token de otra
  `(sub, azp, conversacion_id)` no es válido. *(VIII, X).*
- **INV-MR3**: **Idempotencia**: una segunda llamada a `presentar_reclamo` con el **mismo** token
  consumido devuelve el **mismo** `folio` y **no** crea un segundo reclamo. *(VIII).*
- **INV-MR4**: `preparar_reclamo` emite token **solo** si el `id_movimiento` existe y **pertenece** al
  `sub` (validación aguas arriba). Movimiento inexistente **o** ajeno ⇒ `no_pertenece`
  **indistinguible** (misma salida), sin emitir token ni tocar el core de reclamos. *(IV, V;
  anti-enumeración).*
- **INV-MR5**: `consultar_reclamos` sin reclamos ⇒ `sin_reclamos` (no lista vacía). Con `folio`
  ajeno/inexistente ⇒ `no_pertenece` **indistinguible**. *(III; anti-enumeración).*
- **INV-MR6**: **Ninguna** salida de los tres handlers contiene el número de producto en claro (ni
  enmascarado); el `id_movimiento` sí (no sensible). *(X; SEC-004 no se amplía).*
- **INV-MR7**: Se escribe **auditoría** en todos los caminos (ok/creado/sin_reclamos/no_pertenece/
  no_autenticado/error_origen) **sin PII**: `operacion`, `resultado`, `num_items`, `referencia`(folio),
  identidad **hasheada**. Nunca la descripción, el número de producto, el token ni el `sub` en claro.
  *(XI).*
- **INV-MR8**: La **descripción** es texto no confiable: se almacena y devuelve como dato; el MCP no la
  interpreta ni la ejecuta, ni al preparar ni al consultar. *(VI).*
- **INV-MR9**: Fallo del core ⇒ `error_origen` genérico (sin detalles técnicos ni el token); la
  escritura no deja un reclamo a medias (atómica respecto a lo observable). *(III, FR-015).*
- **INV-MR10**: El MCP de Reclamos es alcanzable **solo** por el gateway, en `manubank-interna`; el
  core no se publica. Hereda **SEC-002** (tramo gateway→MCP sin token de app verificado en prueba).
  *(X).*
