# Contrato — agentgateway como proxy MCP (frontera de confianza)

**Feature**: 002-gateway-agentgateway | **Componente**: `gateway/agentgateway/config.yaml`

El gateway es el **único** punto por el que el agente alcanza capacidades MCP (Principio IV).
Recibe MCP del agente por su puerto MCP, aplica autenticación de borde y proxya al MCP de Cuentas
por la red interna, sin alterar el contexto de seguridad.

## Configuración (verificada contra docs de agentgateway)

```yaml
# gateway/agentgateway/config.yaml
# yaml-language-server: $schema=https://agentgateway.dev/schema/config
mcp:
  port: 3000
  policies:
    cors:
      allowOrigins: ["*"]
      allowHeaders: ["*"]
      exposeHeaders: ["Mcp-Session-Id"]
    apiKey:
      mode: strict
      keys:
        - key: "$MANUBANK_GATEWAY_API_KEY"   # referencia; nunca una clave real inline
  targets:
    - name: mcp-cuentas
      mcp:
        host: http://mcp-cuentas:8000/mcp
```

## Autenticación en la frontera

- **Borde (agente→gateway)**: política `apiKey` con `mode: strict`. Una credencial de aplicación
  válida DEBE estar presente; si falta o es inválida ⇒ el gateway rechaza y **no** enruta.
- La credencial validada se **elimina** antes de reenviar al MCP (no se filtra aguas abajo).
- **Interior (gateway→MCP)**: sin token de aplicación en esta iteración; protegido por aislamiento
  de red. **Desviación parcial del Principio IV ⇒ SEC-002** (ver `WARNING.MD`).
- El **JWT de usuario** (terna `sub`/`azp`/`conversacionId`) viaja como argumento de la tool y se
  reenvía **sin alterar**; lo valida el MCP aguas arriba.

## Publicación (qué se expone y qué no)

- Se publica **solo** el target `mcp-cuentas` (operación `consultar_cuentas`).
- NO se publican ni enrutan: el **core bancario** ni el **servicio de tokenización** (no son
  targets ni comparten red de borde). FR-005.

## Invariantes (verificables)

- **INV-G1**: El agente alcanza el MCP de Cuentas **solo** a través del gateway; no existe ruta de
  red directa agente→MCP (FR-001/FR-006). *Verif.*: con el gateway detenido, la consulta falla
  (quickstart E2).
- **INV-G2**: Una petición del agente **sin** credencial de aplicación válida es rechazada por el
  gateway y **no** llega al MCP (FR-011 / SC-007). *Verif.*: quickstart E3.
- **INV-G3**: El JWT de usuario y su terna llegan al MCP **sin modificarse** al cruzar el gateway
  (FR-004). *Verif.*: la verificación de pertenencia aguas arriba sigue pasando (quickstart E1).
- **INV-G4**: El gateway expone **únicamente** capacidades MCP del agente; el número de servicios
  internos (core, tokenización) accesibles a través de él es **0** (FR-005 / SC-004). *Verif.*:
  revisión de `config.yaml` (un solo target).
- **INV-G5**: La credencial de aplicación validada **no** se reenvía al MCP ni al core (D3/TG5).
- **INV-G6**: Añadir una futura capacidad MCP es agregar un `target` tras el gateway, sin que el
  agente conozca la dirección interna del nuevo MCP (FR-010).

## Relación con invariantes de 001

- **INV-M5 (nueva, lado MCP)**: El MCP de Cuentas no es alcanzable por el agente salvo a través del
  gateway (red interna `manubank-interna`, sin puerto de host). Complementa INV-G1.
- INV-M1 [SUSPENDIDA — SEC-001] y demás invariantes de 001 **no se modifican** por esta feature.
