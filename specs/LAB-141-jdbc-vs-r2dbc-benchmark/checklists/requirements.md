# Specification Quality Checklist: Comparativa de rendimiento JDBC frente a R2DBC bajo carga

**Purpose**: Validar que la especificación de LAB-141 está completa, acotada, aislada y trazable antes de pasar al plan de implementación y al desglose de tareas.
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

- Los tres elementos sin marcar son deliberados: LAB-141 es una historia de rendimiento y observabilidad de plataforma cuyos criterios de aceptación de Jira nombran explícitamente `shoplab.persistence.mode=jdbc|r2dbc`, `chat-service`, `retrieval-service`, `jvm_threads_live`, `boundedElastic`, `r2dbc_pool_*`, `max_connections` de PostgreSQL, k6 de LAB-97, Grafana, `PrometheusRule` y `shoplab-service-template`.
- Las cuatro decisiones de alcance y diseño (medir `boundedElastic-*` en los JAR `v0.7.0` sin tocar repos Java mediante `/actuator/threaddump` solo en el compose de benchmark; dashboard dedicado `r2dbc-pool.json` sin tocar `jvm.json`; diseño de dos niveles con stub OpenAI-compatible aislado en su propio Postgres efímero + comprobación opcional `<= 6 VUs` con Ollama real marcada `A comprobar` y `ask` obligatorio antes de cualquier carga pesada; informe en `docs/rendimiento-jdbc-vs-r2dbc.md` y ajuste del pool en `shoplab-service-template` + `SPRING_R2DBC_POOL_*` en `shoplab-infra`/compose sin forzar releases Java) fueron confirmadas por el coordinador (`msg_cd4da0980818`) y constan en `Clarifications` de `spec.md`.
- Los detalles verificables solo en ejecución viva (nombres exactos de series `r2dbc_pool_*`/`hikaricp_connections_*` en `chat-service:v0.7.0` y `retrieval-service:v0.7.0`, `SHOW max_connections`, tamaño exacto del lote de E3 y pasada opcional de Nivel 2 con Ollama real) quedan explícitamente marcados como `A comprobar`.
