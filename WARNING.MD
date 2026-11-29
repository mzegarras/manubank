# ⚠️ WARNING — Registro de Brechas y Advertencias de Seguridad

Registro central de advertencias y brechas de seguridad del proyecto **ManuBank Agent**.
El objetivo rector del proyecto es **identificar brechas de seguridad**; este archivo es su
bitácora: toda brecha aceptada, suspensión de un principio de la constitución o advertencia
relevante se anota aquí, con severidad, estado y remediación.

Referencia: `.specify/memory/constitution.md` (v1.0.0).

Estados posibles: `Abierta` · `Aceptada (temporal)` · `Mitigada` · `Cerrada`.

---

## SEC-001 — Datos de cuenta en claro hacia el LLM

- **Severidad**: Alta
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-11-28
- **Feature / módulo**: `001-consulta-cuentas`
- **Principio incumplido**: II — No Exposición de Datos Sensibles al LLM (y spec FR-005).

**Descripción**: Por decisión explícita del usuario, la iteración actual **no integra el
servicio de tokenización**. El MCP de Cuentas devuelve los datos **en claro**, incluido el
número de cuenta completo, por lo que llegan al contexto de Claude y potencialmente a sus
trazas/registros.

**Impacto**: Exposición de PII (número de cuenta) en el contexto del LLM. Amplía el riesgo de
las amenazas T1 (fuga de PII), T5 (prompt injection que exfiltra datos presentes en el
contexto) y T7 (fuga por logs/trazas) descritas en
`specs/001-consulta-cuentas/research.md` §Threat Model.

**Condición de uso**: Permitido **solo con datos y entornos de prueba**. No usar con datos
reales de clientes mientras la brecha esté abierta.

**Controles que SÍ siguen vigentes** (no afectados por SEC-001):
- Pertenencia por JWT aguas arriba (Principio III, FR-003).
- El agente accede al MCP solo vía MCP Gateway (Principio IV).
- Auditoría de negocio sin PII (Principio V, FR-010).

**Remediación comprometida**: Integrar el servicio de tokenización (`tokenizacion.yaml`) en un
módulo posterior — referencias opacas acotadas a la terna (sub, azp, conversacionId) que
expiran con la conversación — más enmascaramiento. Al cerrarla se restauran las invariantes
INV-1 / INV-M1 (no PII), INV-M3 (tokens por terna) e INV-M4 (tokenización fuera del Gateway).

**Detección / verificación**: Escenario E2 de `specs/001-consulta-cuentas/quickstart.md`
reproduce la brecha hoy; tras remediar, E2 debe pasar (ningún número completo ni `sub` en
claro en respuesta ni logs).

---

## SEC-GATE-001 — Constitution gate no limpio en `001-consulta-cuentas`

- **Severidad**: Informativa (gobierno)
- **Estado**: Aceptada (temporal)
- **Fecha de registro**: 2026-11-28

**Descripción**: El Constitution Check del plan `001-consulta-cuentas` **no queda limpio**: el
Principio II está en estado FAIL por la brecha SEC-001 aceptada. Se procede de forma consciente
bajo el mecanismo de aceptación explícita de los Principios I y V. El gate volverá a estado
limpio cuando se cierre SEC-001.

---

<!--
Plantilla para nuevas entradas:

## SEC-XXX — <título breve>
- **Severidad**: Baja | Media | Alta | Crítica
- **Estado**: Abierta | Aceptada (temporal) | Mitigada | Cerrada
- **Fecha de registro**: YYYY-MM-DD
- **Feature / módulo**: <id>
- **Principio incumplido**: <n.º y nombre> (y requisito de spec si aplica)

**Descripción**: ...
**Impacto**: ...
**Condición de uso**: ...
**Remediación comprometida**: ...
**Detección / verificación**: ...
-->
