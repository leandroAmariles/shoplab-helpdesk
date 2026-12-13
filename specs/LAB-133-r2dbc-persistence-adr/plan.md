# Implementation Plan: ADR de persistencia reactiva con R2DBC y prueba de concepto con pgvector

**Branch**: `docs/LAB-133-r2dbc-persistence-adr` | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-133-r2dbc-persistence-adr/spec.md`

## Summary

Primero una prueba de concepto que ejecuta la búsqueda vectorial e híbrida de `retrieval-service` con JDBC y con R2DBC
sobre los mismos datos; después el ADR-0041 con lo que la prueba demuestre, que sustituye a ADR-0011 en la persistencia.
La prueba vive solo en `src/test` de una rama que no se fusiona. Decisiones y hallazgos en [research.md](research.md).

## Technical Context

**Language/Version**: Java 21

**Primary Dependencies**: Spring Boot 4.1.2, Spring Framework 7 (`spring-r2dbc`), `r2dbc-postgresql` 1.1.3,
`r2dbc-pool` 1.0.2; las tres últimas solo en alcance `test`

**Storage**: PostgreSQL 16 con pgvector 0.8.7, base `retrieval`; sin cambios de esquema

**Testing**: JUnit 5, `StepVerifier`, Testcontainers; la paridad se ejecuta a mano contra el compose

**Target Platform**: desarrollo local (docker compose)

**Project Type**: decisión de arquitectura y prueba de concepto

**Performance Goals**: ninguno; el rendimiento se mide en LAB-141

**Constraints**: sin cambios de contratos, esquema ni código desplegado; solo lecturas sobre los datos del compose

**Scale/Scope**: 20 consultas, 2 modos, 24 documentos

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Resultado |
| --- | --- |
| I. Monolito primero | No aplica: los servicios ya están extraídos (ADR-0031) |
| II. Hexagonal | Cumple: los puertos no cambian y la prueba los implementa en `src/test` |
| III. Inglés y errores tipados | Cumple |
| IV. Pruebas y cobertura | Cumple: la prueba son pruebas; no hay código de producción |
| V. RAG guiado por evaluación | Cumple: nada cambia en `main`; recall y MRR se miden en LAB-139 |
| VI. Observabilidad y secretos | Cumple: la contraseña llega por variable de entorno |
| VII. Simplicidad y ADR | Cumple: el ADR es el entregable |

Revisión tras el diseño: sin cambios. Queda una incoherencia previa, ajena a esta historia: la constitución dice que la
búsqueda híbrida se resuelve en SQL y ADR-0038 la fusiona en la aplicación.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-133-r2dbc-persistence-adr/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/requirements.md
├── validation.md        # evidencia; lo crea la implementación
└── tasks.md             # /speckit-tasks
```

Sin `contracts/`: no se añade ni cambia ninguna interfaz.

### Source Code (repository root)

```text
shoplab-retrieval-service/            # rama chore/LAB-133-r2dbc-poc, desde main, no se fusiona
├── pom.xml                           # tres dependencias en alcance test
└── src/test/
    ├── java/com/shoplab/retrieval/infrastructure/out/persistence/
    │   ├── PocConnections.java               # conexiones R2DBC y JDBC de la prueba
    │   ├── R2dbcSearchAdapters.java          # vectorial y léxica con DatabaseClient
    │   ├── R2dbcSearchParityTests.java       # 40 comparaciones
    │   └── R2dbcPgvectorChecksTests.java     # vector, HNSW, cancelación, DataSource
    └── resources/poc/                        # consultas y vectores

shoplab-helpdesk/
├── docs/adr/0041-persistencia-reactiva-con-r2dbc.md
├── docs/adr/0011-web-reactiva-persistencia-jdbc.md   # solo la línea de estado
└── docs/adr/README.md
```

**Structure Decision**: el código de la prueba se queda en pruebas para que nada desplegable cambie y sirva de
referencia a LAB-139.

## Orden de trabajo

1. Rama de la prueba, dependencias y prueba de contexto del `DataSource`.
2. Comprobaciones aisladas: vector, `search_path`, parámetros de HNSW, cancelación y tiempo máximo.
3. Adaptadores R2DBC y paridad contra el compose, con y sin índice forzado.
4. `validation.md`, ADR-0041, índice y estado de ADR-0011.

## Complexity Tracking

Sin violaciones que justificar.
