# Specification Quality Checklist: Búsqueda vectorial e híbrida con pgvector sobre R2DBC en `retrieval-service`

**Purpose**: Validar que la especificación de LAB-139 está completa, acotada y trazable antes de pasar a la fase de diseño y desglose de tareas
**Created**: 2026-12-29
**Feature**: [spec.md](../spec.md)

## Content Quality

- [ ] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [ ] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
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

- Los tres puntos sin marcar son deliberados: LAB-139 es una historia técnica de migración de persistencia cuyos criterios de aceptación nombran explícitamente R2DBC, `DatabaseClient`, `pgvector`, `EXPLAIN` sobre índices HNSW parciales, `SET LOCAL` (`hnsw.ef_search`, `hnsw.iterative_scan`, `statement_timeout`), `pg_stat_activity`, `cancelRequest()`, `shoplab.persistence.mode`, `WebClient` en reemplazo de `SpringAiEmbeddingAdapter`, `ChunkFilterSql` y métricas LAB-28 (`recall@k`, `MRR`).
- Las cinco decisiones de diseño y alcance (`WebClientEmbeddingAdapter` y retirada condicionada de `spring-ai-starter-model-openai` con nota en ADR-0017; criterio MCP = N/A; exclusiones ArchUnit alineadas con `eval-service`; `DatabaseConfig` sin bean `DataSource` en `r2dbc` + `readinessState,r2dbc` + sin PR en `shoplab-infra`; `SET LOCAL hnsw.ef_search` configurable con defecto 40) fueron confirmadas por el coordinador y figuran en `Clarifications` de `spec.md` y en `research.md`.
