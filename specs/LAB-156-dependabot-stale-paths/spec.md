# Feature Specification: Dependabot solo vigila lo que existe

**Feature Branch**: `fix/LAB-156-dependabot-stale-paths`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-156 (Error, prioridad baja): "Dependabot falla cada semana en shoplab-helpdesk: apunta a carpetas que
ya no existen". Seis actualizaciones fallan (`pip` en `/eval` y `/ingest`; `docker` en `/frontend`, `/infra` y
`/ingest`; `npm` en `/frontend`). Esas carpetas no existen y `infra/` no tiene Dockerfile.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Las ejecuciones semanales terminan en verde (Priority: P1)

Quien revisa el repositorio no ve fallos periódicos de dependencias.

**Why this priority**: el ruido semanal tapa fallos reales.

**Independent Test**: revisar las ejecuciones de `Dependabot Updates` de la semana siguiente.

**Acceptance Scenarios**:

1. **Given** la configuración corregida, **When** corre Dependabot, **Then** ninguna ejecución falla.
2. **Given** cada ecosistema declarado, **When** se revisa su carpeta, **Then** contiene archivos reales de ese tipo.

---

### User Story 2 - Nada queda sin vigilancia al quitar entradas (Priority: P2)

Las dependencias que se movieron a otros repositorios siguen vigiladas allí.

**Why this priority**: quitar entradas sin comprobarlo deja huecos silenciosos.

**Independent Test**: comparar las entradas retiradas con la configuración de cada repositorio destino.

**Acceptance Scenarios**:

1. **Given** las entradas retiradas, **When** se revisan `frontend`, `ingest` y `eval`, **Then** cada una tiene su
   equivalente, incluidas las imágenes base de sus Dockerfile.

### Edge Cases

- **Credencial huérfana**: el registro npm privado deja de usarse aquí; su secreto se anota para retirarlo.
- **PRs de Dependabot abiertos** sobre `infra/`: siguen siendo válidos y no se cierran.
- **Carpeta nueva con dependencias**: queda escrito dónde declararla.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: La configuración MUST declarar solo ecosistemas con archivos reales (`github-actions` en `/` y
  `docker-compose` en `/infra`, más lo que decida FR-003).
- **FR-002**: Las dependencias de `frontend`, `ingest` y `eval` MUST quedar vigiladas en sus repositorios.
- **FR-003**: Los proyectos Python que sí existen aquí (`ml/`, `notebooks/`, `data/olist`, `data/kb-tools`,
  `infra/litellm`) MUST NOT añadirse en este bug (decisión del responsable, 2026-12-07), para no sumar PRs
  semanales.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 ejecuciones `Dependabot Updates` fallidas en la semana siguiente.
- **SC-002**: 100 % de las entradas retiradas con equivalente en su repositorio o con su ausencia justificada.

## Assumptions

- Hay un recorte de `.github/dependabot.yml` preparado y sin commit en la copia principal; se reutiliza.
- **Hueco ya detectado**: `frontend` declara solo `npm` y `github-actions`, e `ingest` solo `pip` y `github-actions`;
  ninguno vigila `docker`. FR-002 exige añadirlo.
- Repositorios afectados: `shoplab-helpdesk`, `shoplab-frontend`, `shoplab-ingest` y quizá `shoplab-eval`.
- **Paralelo** con todos; con LAB-157 comparte repositorio, pero no archivos.
- No hay endpoints HTTP, así que no habrá `requests.http`.
