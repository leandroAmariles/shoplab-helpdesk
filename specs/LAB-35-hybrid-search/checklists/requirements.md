# Specification Quality Checklist: LAB-35 Búsqueda híbrida (vectorial + texto completo)

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-12-02
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs) — se mencionan `tsvector`/GIN, RRF y `pgvector` porque el alcance de la historia y ADR-0002 los fijan; el mecanismo concreto (configuración de idioma, constantes) se difiere a `plan.md`
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders — con el vocabulario de dominio del repositorio, igual que LAB-34 y LAB-36
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded (FR-023, FR-024)
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- Contrastado con Jira el 2026-12-02: los 3 criterios de aceptación de LAB-35 (`tsvector`/GIN, RRF, comparación con métricas de F2) y sus dependencias (LAB-21, LAB-28) están cubiertos por FR-001..FR-005, FR-017 y SC-001. El alcance adicional (FR-008..FR-016, FR-018..FR-022) proviene de LAB-34/LAB-36, ADR-0002 y `docs/mapa-servicios.md`, no de Jira.
- Umbral de SC-002 (30 %) es una hipótesis inicial; `research.md` debe confirmarlo con el corpus curado.
