# Registro del MCP de Cuentas en el MCP Gateway (T007)

Documenta cómo se publica el **MCP de Cuentas** en el MCP Gateway y qué queda fuera.

## Qué se publica

- **MCP de Cuentas** (`src/mcp_cuentas/server.py`), operación `consultar_cuentas`.
- El agente (LangChain + Claude) solo accede a este MCP **a través del Gateway**
  (Principio IV: el Gateway es la frontera de confianza).

## Qué NO se publica

- El **servicio de tokenización** NO se registra en el Gateway. (En esta iteración,
  además, no se usa — ver brecha **SEC-001** en [`WARNING.MD`](../WARNING.MD)).
- El **core bancario** NO se expone al agente; solo el MCP de Cuentas lo consulta,
  por red privada, usando el JWT del usuario.

## Autenticación en la frontera

- El MCP exige **token de aplicación** (MCP registrado) + **JWT de usuario** con los
  claims `sub`, `azp`, `conversacionId`.
- El contexto de seguridad viaja en tokens firmados, **nunca en el body**.

## Ejemplo de entrada de registro (ilustrativo)

```yaml
mcp_servers:
  - name: mcp-cuentas
    transport: stdio            # o la URL interna cuando el Gateway lo invoque por red privada
    command: ["python", "-m", "src.mcp_cuentas.server"]
    scopes: ["cuentas:consultar"]
    expone_al_agente: true
# El servicio de tokenización se omite deliberadamente: interno, no publicado.
```

> ⚠️ **SEC-001 vigente**: mientras no se integre la tokenización, el MCP devuelve datos
> en claro. Usar solo en entorno de prueba.
