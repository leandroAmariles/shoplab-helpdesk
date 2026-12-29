# Specification Quality Checklist: Activar R2DBC en `dev` y retirar JDBC

**Purpose**: validar la spec antes de planear
**Created**: 2026-12-29
**Feature**: [spec.md](../spec.md)

## Content Quality

- [ ] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [ ] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [ ] No implementation details leak into specification

## Notes

- Las tres casillas sin marcar son deliberadas: la historia es de plataforma y sus criterios de aceptación nombran
  R2DBC, JDBC, `BlockingCalls`, `shoplab.persistence.mode` y ArchUnit. Quitarlos haría la spec ambigua.
- `OBS_WINDOW_HOURS` no es un marcador pendiente: tiene valor (24) y el usuario lo confirma en la puerta G-B.
