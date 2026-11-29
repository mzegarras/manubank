# Contrato — MCP de Tarjetas: operación `consultar_tarjetas`

**Feature**: 003-mcp-tarjetas | **Componente**: `src/mcp_tarjetas/`

Operación publicada por el MCP de Tarjetas **en el MCP Gateway** (segundo target, junto al MCP
de Cuentas). Es el único componente que habla con el core de tarjetas (por red privada).

> ⚠️ **Iteración actual (gap SEC-003)**: esta operación **no usa el servicio de tokenización** y
> devuelve los datos **en claro**, incluido el número de tarjeta (PAN) completo. Incumple el
> Principio II / FR-007. La integración con tokenización se difiere a un módulo posterior.

## Autenticación y contexto

- Requiere **JWT de usuario** con claims `sub`, `azp`, `conversacionId`, propagado por el
  gateway sin alterar (feature 002, INV-G3). El contexto de seguridad viaja en tokens firmados,
  nunca en el body.
- Tramo agente→gateway: credencial de aplicación exigida por el gateway (feature 002). Tramo
  gateway→MCP: sin token de aplicación, apoyado en aislamiento de red (**SEC-002**, heredado).
- El MCP valida el JWT antes de operar; si no es válido ⇒ error de autenticación (el agente lo
  traduce a `no_autenticado`).

## Entrada

| Parámetro | Tipo | Obligatorio | Descripción |
|-----------|------|-------------|-------------|
| jwt_usuario | string (JWT firmado) | sí | Propagado por el gateway; de él se deriva el `sub` |
| tipo | enum (`credito`\|`debito`) | no | Filtro opcional |

La identidad NO se recibe como dato de negocio: se deriva del JWT (`sub`). (TT2, Principio III)

## Procesamiento (orden obligatorio)

1. Validar JWT y extraer `sub`, `azp`, `conversacionId`.
2. Consultar el core de tarjetas **con el JWT del usuario**; obtener solo las tarjetas de ese
   `sub`.
3. Construir `ResumenTarjeta[]` con los datos **en claro** (SEC-003; sin tokenizar ni
   enmascarar), incluyendo ambos flags (tri-estado).
4. Escribir `RegistroAuditoria` (sin PII; `operacion = consultar_tarjetas`, `num_items`).
5. Devolver el resultado.

## Salida

> ⚠️ Gap SEC-003: `numero_tarjeta` en claro.

```json
{
  "resultado": "ok",
  "tarjetas": [
    {
      "numero_tarjeta": "4111-1111-1111-1234",
      "tipo": "credito",
      "marca": "visa",
      "moneda": "PEN",
      "estado": "activa",
      "compras_internet": true,
      "compras_extranjero": false
    }
  ]
}
```

`resultado`: `ok` | `sin_tarjetas` | `error_origen` (el caso de JWT inválido se devuelve como
error de autenticación del MCP, que el agente traduce a `no_autenticado`).

## Invariantes (verificables)

- **INV-MT1 [SUSPENDIDA — SEC-003]**: Objetivo tras remediar: la respuesta no contiene
  `numero_tarjeta` completo ni `sub` en claro. Hoy NO se cumple por decisión de alcance.
- **INV-MT2**: Las tarjetas provienen de la consulta al core con el JWT del usuario; no hay
  filtrado por identidad recibida como dato de negocio (TT2, TT3). **VIGENTE**
- **INV-MT3 [DIFERIDA]**: Referencia opaca resoluble solo dentro de la terna
  (sub, azp, conversacionId) y que expira con la conversación (TT6). Aplica al remediar SEC-003.
- **INV-MT4 [DIFERIDA]**: El servicio de tokenización se invoca solo desde el MCP, por red
  privada (TT4). Aplica al remediar SEC-003.
- **INV-MT5**: Se escribe auditoría en todos los caminos (ok/sin_tarjetas/error) sin PII (TT7).
  **VIGENTE**
- **INV-MT6**: Cada `ResumenTarjeta` incluye `compras_internet` y `compras_extranjero` con el
  valor que devuelve el core (`true`/`false`/`null`), sin transformarlo ni asumir default
  (FR-003, FR-004). **VIGENTE**
- **INV-MT7**: La operación es solo lectura; no muta estado del core ni de las tarjetas
  (FR-010). **VIGENTE**
