# Data Model — 010 Masked configurable por regex

Fuente canónica de restricciones de campo para esta feature. Los invariantes verificables viven en
`contracts/`.

## 1. Contrato del servicio de tokenización (campos renombrados)

Los modelos pydantic de `src/tokenizacion/models.py` **son** el contrato efectivo (el JSON del
servicio). Renombrado `[010]`:

### SolicitudEmitir → items[] (ItemEmitir)

| Campo | Antes | Tipo | Restricción |
|-------|-------|------|-------------|
| `ref` | `ref` | str | ≤32, único en el lote |
| `type` | `tipo` | str | tipo de recurso (`cuenta`/`tarjeta`/`cliente`/…) |
| `value` | `valor` | str | 1–64, PII a tokenizar |

### RespuestaEmitir → items[] (ItemEmitido)

| Campo | Antes | Tipo | Restricción |
|-------|-------|------|-------------|
| `ref` | `ref` | str | correlación con el pedido |
| `id_ref` | `id_ref` | str | opaco, `^{prefijo}_[A-Za-z0-9_-]{22,}$` |
| `masked` | `mostrar` | str | enmascarado; revela ≤ últimos 4; no se persiste |

`RespuestaEmitir.conversacion_expira_en: int` — sin cambio.

### SolicitudResolver

| Campo | Antes | Tipo | Restricción |
|-------|-------|------|-------------|
| `type` | `tipo` | str | tipo de recurso |
| `tokens` | `tokens` | list[str] | 1–50 |

### RespuestaResolver → items[] (ItemResuelto)

| Campo | Antes | Tipo | Restricción |
|-------|-------|------|-------------|
| `token` | `token` | str | id_ref de entrada |
| `value` | `valor` | str | valor real; **uso interno**, nunca al agente |

**Regla**: cero ocurrencias de `tipo`/`valor`/`mostrar` en `models.py`, `server.py` (dicts JSON) y
`shared/tokenizacion_cliente.py` (cuerpo/lectura JSON). (SC-004 — contrato efectivo.)

## 2. ReglaMascara (motor de enmascarado)

`src/tokenizacion/enmascarado.py`.

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `patron` | `re.Pattern[str]` | compilado; captura en grupo(s) la parte revelada |
| `reemplazo` | `str` | plantilla `re.sub` con relleno de máscara + backreferences (`\1`) |

- `aplicar(normalizado: str) -> str`: `self.patron.sub(self.reemplazo, normalizado)`.
- Igualdad determinista: mismo `(patron, reemplazo, valor)` ⇒ mismo resultado (FR-010).

### Constantes del módulo

| Nombre | Valor | Rol |
|--------|-------|-----|
| `MAX_REVELADO` | `4` | tope duro de caracteres revelables (no configurable) — FR-005 |
| `_MASCARA_SEGURA` | `"***"` | salida fail-closed cuando una regla revelaría de más — FR-006 |
| `_CLAVE_POR_DEFECTO` | `"por_defecto"` | clave de la regla fallback — FR-003 |
| `MASCARAS_POR_DEFECTO` | `dict[str, ReglaMascara]` | defaults de código (espejo de `mascaras.yaml`) |

### Funciones

- `cargar_mascaras(ruta: str | Path | None) -> dict[str, ReglaMascara]` — parte de los defaults y
  sobrescribe por tipo con el YAML; fail-safe ante archivo ausente/inválido o regex inválido (FR-009).
- `enmascarar(tipo: str, valor: str, *, mascaras=None) -> str` — normaliza, elige regla (`tipo` →
  `por_defecto` → default de código), aplica, y **aplica el guardrail** (`_revela_de_mas`) degradando
  a `_MASCARA_SEGURA` si procede (FR-004/005/006).

## 3. mascaras.yaml (config de runtime)

`src/tokenizacion/mascaras.yaml`. Schema:

```yaml
mascaras:                 # mapa: tipo -> regla
  <tipo>:
    patron: <str regex>   # captura lo revelado en un grupo
    reemplazo: <str>      # plantilla re.sub (relleno + backreferences)
  por_defecto:            # obligatoria conceptualmente; si falta, el default de código cubre
    patron: <str regex>
    reemplazo: <str>
```

Restricciones:
- Una **propiedad por tipo** (FR-003). Tipos esperados hoy: `cuenta`, `tarjeta`, `cliente`,
  `por_defecto`.
- `patron` debe compilar; si no, esa entrada cae al default (FR-009).
- La config **no** define `MAX_REVELADO` (tope duro en código) — D2.
- No contiene PII (son patrones y relleno) — FR-011.

Valores iniciales (espejo de `MASCARAS_POR_DEFECTO`):

| tipo | patron | reemplazo | ejemplo |
|------|--------|-----------|---------|
| cuenta | `^.*(\d{4})$` | `*** \1` | `*** 8012` |
| tarjeta | `^.*(\d{4})$` | `**** ***** ***** \1` | `**** ***** ***** 1232` |
| cliente | `^.*(\d{4})$` | `*** \1` | `*** 4567` |
| por_defecto | `^.*(\d{4})$` | `*** \1` | `*** 0000` |

## 4. Campo cara-al-agente (consumidores)

Renombrado `mostrar → masked` (FR-001b), manteniendo el resto de la forma:

| Modelo | Campo antes | Campo ahora | Capa |
|--------|-------------|-------------|------|
| `ResumenCuenta` (`src/mcp_cuentas/models.py`) | `mostrar` | `masked` | MCP → agente |
| `ResumenTarjeta` (`src/mcp_tarjetas/models.py`) | `mostrar` | `masked` | MCP → agente |
| `datos.cuentas[].*` / `datos.tarjetas[].*` (salida de tool) | `mostrar` | `masked` | agente → LLM |

El DTO interno `Tokenizado` (`shared/tokenizacion_cliente.py`) y las dataclasses del vault
(`EntradaTok`/`SalidaTok`) son **internos**, no contrato: pueden conservar nombres en español; el
mapeo a `masked`/`type`/`value` ocurre en el borde (server/handler/cliente). Ver D5.

## 5. Inyección de la config

- `Config` (`src/shared/config.py`) suma `mascaras_path: str | None` (`MANUBANK_MASCARAS_PATH`,
  `None` ⇒ YAML empaquetado por defecto).
- `VaultTokenizacion.__init__(..., mascaras: dict[str, ReglaMascara] | None = None)` — default
  `MASCARAS_POR_DEFECTO` (pruebas no necesitan archivo); `server.py` pasa `cargar_mascaras(
  _config.mascaras_path)`.
