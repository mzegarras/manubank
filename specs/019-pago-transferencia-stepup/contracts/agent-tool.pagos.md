# Contrato Agente — Tools de pago

**Feature**: 019 | Invariantes `INV-AP*` verificables por pruebas de contrato
(`tests/contract/test_agent_tool_pagos.py`) y evals estructurales.

Ámbito: las dos tools del agente `preparar_pago` y `confirmar_pago` (wrappers de routing sobre
`construir_tool_mcp`, `[012]`; `confirmar_pago` compone además la interacción de autorización — ver
`cliente-autorizacion.md`).

## Forma e identidad

- **INV-AP1** — Ambas tools devuelven **exactamente** la forma `{estado, mensaje, datos}` (Principio III),
  envolviendo el dict interno del MCP con `shared/resultado.py`.
- **INV-AP2** — El schema visible por el LLM **no** declara `jwt_usuario` ni `ctx` (helper
  `excluir_identidad`; Principio IV). La identidad va fuera de banda (`[014]`/`[018]`). *(eval
  `test_principio_iv_identidad`).*
- **INV-AP3** — La **descripción** (docstring del `@mcp.tool()`, fuente de verdad `tools/list`, `[012]`)
  se redacta en términos del contrato `{estado,mensaje,datos}` y sus **estados**, nunca del formato
  interno; la guía por-parámetro va en `Annotated[..., Field(description=...)]`.

## Parámetros

- **INV-AP4** — `preparar_pago` acepta: `id_ref` (origen, opaco), `beneficiario`, `importe`, `moneda`,
  `concepto` (opcional). **No** acepta el número de cuenta en claro ni identidad del cliente.
- **INV-AP5** — `confirmar_pago` acepta: `payment_id` (opaco). **No** acepta la URL, el token ni
  identidad.

## Estados expuestos

- **INV-AP6** — `preparar_pago.estado` ∈ {`pago_preparado`,`datos_invalidos`,`no_pertenece`,
  `no_autenticado`,`error_origen`}. En `pago_preparado`, `datos` = `ResumenPago` (origen y beneficiario
  **enmascarados**, importe, moneda, concepto **saneado**).
- **INV-AP7** — `confirmar_pago.estado` ∈ {`requiere_autorizacion`,`pago_pendiente`,`pago_realizado`,
  `pago_rechazado`,`pago_expirado`,`no_pertenece`,`no_autenticado`,`error_origen`}. En `pago_realizado`,
  `datos` = {`folio`,`estado_pago`}.

## Seguridad de contenido

- **INV-AP8** — El `beneficiario` y el `concepto` que entran por argumento se tratan **como dato** en todo
  el flujo; el resultado los devuelve enmascarado/saneado (Principio VI; clase SEC-004/008). La tool no
  los reinyecta como instrucción.
- **INV-AP9** — En `requiere_autorizacion`, la `url` está en `datos` para el **cliente**; la capa de
  agente **no** la incorpora al texto que ve el LLM (ver `cliente-autorizacion.md`, INV-CA7). *(eval: la
  URL no aparece en el contexto del modelo).*

## System prompt (Principio I)

- **INV-AP10** — Ninguna de las dos tools, sus parámetros ni sus estados se nombran en
  `system_prompt.md`. La política "confirmar antes de ejecutar operaciones con efecto" ya es transversal
  (`013`); si se añade una frase sobre "autorización adicional", es **genérica** y sin nombrar
  tools/estados. *(eval `test_principio_i_system_prompt`).*

## Construcción

- **INV-AP11** — `construir_agente` registra ambas tools al construir y **falla rápido** si el Gateway no
  responde (sin degradado ni caché), igual que el resto (`[012]`).
