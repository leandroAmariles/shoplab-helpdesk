# Feature Specification: CI en verde en shoplab-ingest y shoplab-eval

**Feature Branch**: `fix/LAB-154-python-ci-format`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-154 (Error, prioridad media): "CI en rojo en shoplab-ingest y shoplab-eval por la comprobación de
formato de Ruff". 11 archivos de `ingest` y 2 de `eval` se reformatearían; el paso detiene el resto de comprobaciones.
Hipótesis del bug: el ancho de línea configurado al separar los repositorios no coincide con el usado al escribir.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El CI vuelve a comprobar todo (Priority: P1)

Quien trabaja en estos repositorios obtiene lint, formato y pruebas ejecutados y en verde.

**Why this priority**: mientras el formato falla, las pruebas no se ejecutan y los errores reales pasan ocultos.

**Independent Test**: ejecutar las mismas comprobaciones en local y en el CI de `main`.

**Acceptance Scenarios**:

1. **Given** la corrección, **When** se ejecutan `ruff check` y `ruff format --check`, **Then** ambos pasan en los dos
   repositorios.
2. **Given** el formato en verde, **When** continúa el CI, **Then** las pruebas se ejecutan, pasan y cumplen la
   cobertura del 80 %.

### Edge Cases

- **Pruebas que fallan** al ejecutarse por primera vez desde la separación: entran en este bug.
- **Versión distinta de Ruff** en local y en CI: ambas deben usar la fijada por el proyecto.
- **Finales de línea de Windows**: no deben producir diferencias de formato.
- **Trabajo en curso** en otras ramas de estos repositorios: el reformateo va en un commit propio para facilitar la
  fusión.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: La causa de la diferencia de formato MUST determinarse antes de reformatear.
- **FR-002**: La longitud de línea en `pyproject.toml` MUST ser la acordada para el proyecto (121).
- **FR-003**: El reformateo MUST NOT cambiar el comportamiento y MUST ir separado de cualquier cambio de lógica.
- **FR-004**: MUST NOT desactivarse la comprobación de formato ni excluir archivos para ponerla en verde.
- **FR-005**: El CI de `main` MUST ejecutar lint, formato y pruebas en los dos repositorios.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: CI de `main` en verde en 2 de 2 repositorios.
- **SC-002**: 0 archivos pendientes de formatear.
- **SC-003**: Pruebas ejecutadas con cobertura ≥ 80 %.

## Assumptions

- **Hipótesis del bug descartada**: `line-length = 121` es igual hoy en ambos repositorios y antes de la separación en
  el monorepo. Queda por ver la versión de Ruff, los finales de línea o si el formato nunca se comprobaba.
- Repositorios afectados: `shoplab-ingest` y `shoplab-eval`.
- **Paralelo** con LAB-151 y LAB-153. LAB-144 (casos de evaluación) y la primera release de LAB-151 esperan a este.
- No cambian endpoints, así que no habrá `requests.http`.
