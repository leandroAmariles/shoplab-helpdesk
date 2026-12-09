# Validación: LAB-152

Estado: **parcial**. Código preparado y regla simulada; los PR, los ajustes de GitHub y las pruebas con PR reales están pendientes.

| Criterio | Estado |
|---|---|
| Causa determinada (PR #7 con título correcto; `COMMIT_OR_PR_TITLE` dejó el mensaje del commit en `main`) | ✅ `research.md` |
| FR-001 / SC-001: check de título en los 5 repos | ⏳ workflow escrito en los 5 (T004); falta fusionar y que sea obligatorio (T009, T010) |
| FR-002: check obligatorio en `main` | ⏳ T010 (requiere confirmación) |
| FR-003 / SC-002: `LAB-35 feat(history): x` en rojo | ✅ simulado; ⏳ prueba con PR real (T011) |
| FR-005: PR de release y de Dependabot siguen fusionables | ✅ simulado (abajo) y patrón `[LAB-100]` corregido en 4 repos; ⏳ T013 |
| FR-006 / SC-004: el squash deja el título del PR | ⏳ T010, T012 |
| FR-004 / SC-003: `eval-service` publica LAB-35 y dev lo despliega | ✅ de hecho: `v0.1.1` contiene `1366dcd` y dev corre `v0.1.1`; ❌ el changelog no lo menciona (T014, decisión pendiente) |
| Sin reescribir `main` | ✅ no se toca el historial |

## Simulación de la regla del check (cabecera `^(\w*)(?:\((.*)\))?(!)?: (.*)$`, tipos del workflow, asunto `^\[LAB-\d+\] .+$`)

| Título | Resultado | Caso |
|---|---|---|
| `LAB-35 feat(history): x` | rojo (no se reconoce el tipo) | US1-1, FR-003 |
| `feat(history): [LAB-35] x` | verde | US1-2 |
| `feat(api)!: [LAB-35] x` | verde | cambio rompedor |
| `feat(history): LAB-35 x` | rojo (el asunto no empieza por `[LAB-n]`) | clave sin corchetes |
| `chore(main): [LAB-100] release 0.1.2` | verde | PR de release, patrón nuevo |
| `chore(main): release 0.1.2` | rojo | PR de release con el patrón antiguo: por eso se cambia |
| `chore(deps): bump checkstyle from 14.4.0 to 14.5.0` | verde si lo abre Dependabot (paso sin patrón); rojo si lo abre una persona | FR-005 |

Es una simulación con el mismo análisis de cabecera que usa la acción, no la acción real: la prueba definitiva son los PR de T011.

## Notas

- Las comprobaciones de `eval-service` (versiones, contenido de `v0.1.1`, versión en dev) se hicieron el 2026-12-09 con `git`, `gh` y
  `kubectl`. No se probó en dev que una ejecución guarde el modo de búsqueda (exige token y escribe en la base).
- El aviso del bug («dev sigue en `v0.1.0`») está desfasado: dev corre `v0.1.1`.
