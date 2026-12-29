# Implementation Plan: `chat-service` con R2DBC (memoria y feedback)

**Branch**: `feature/LAB-137-chat-service-r2dbc` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

## Summary

Se añade un par de adaptadores R2DBC junto a los JDBC, elegidos con `shoplab.persistence.mode`, siguiendo el
[patrón de LAB-136](../LAB-136-eval-service-r2dbc/contracts/migration-pattern.md). Lo propio del chat: cancelar en
PostgreSQL la lectura de memoria descartando su conexión ([research](research.md) D-3), feedback transaccional con la
misma concurrencia (D-5), SSE idéntico (D-7) y observación de consultas sin tocar el trazado de Langfuse (D-8).

## Technical Context

**Language/Version**: Java 21, Spring Boot 4.1.2

**Primary Dependencies**: WebFlux, `spring-boot-starter-data-r2dbc`, `r2dbc-postgresql` 1.1.3, `r2dbc-pool`,
`r2dbc-proxy` (versiones del BOM), `scram` 3.3; JDBC y Flyway se conservan; sin
`spring-boot-starter-opentelemetry` (D-8)

**Storage**: PostgreSQL 16, esquema `chat`, sin cambios

**Testing**: JUnit, StepVerifier, Testcontainers, BlockHound, ArchUnit, pruebas de contrato

**Target Platform**: contenedor Linux (k3s en `dev`, Docker Compose en local)

**Project Type**: servicio web

**Performance Goals**: ninguno medido aquí (LAB-141)

**Constraints**: SSE byte a byte; sin cambios de contrato ni de esquema; `jdbc` en `dev`

**Scale/Scope**: dos puertos, cinco operaciones

## Constitution Check

| Principio | Estado |
| --- | --- |
| II. Hexagonal | Pasa: solo infraestructura y configuración; puertos, dominio y casos de uso sin cambios |
| III. Errores tipados | Pasa: mismas excepciones y códigos |
| IV. Pruebas primero, >= 80 % | Pasa: la batería de puertos se escribe antes que los adaptadores R2DBC |
| V. Evaluación RAG | No aplica: no cambian prompts, recuperación ni modelo |
| VI. Observabilidad | Pasa: métrica de consultas sin parámetros; las trazas de Langfuse no cambian (FR-011) |
| VII. Simplicidad y ADR | Pasa: ADR-0041 ya decide; sin ADR nuevo |

Sin desviaciones; revisado de nuevo tras el diseño.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-137-chat-service-r2dbc/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/persistence-contract.md
└── checklists/requirements.md
```

### Source Code

```text
shoplab-chat-service/
├── pom.xml, README.md
├── src/main/resources/application.yml
├── src/main/java/com/shoplab/chat/
│   ├── config/                      # PersistenceProperties, ChatConfig
│   ├── shared/config/DatabaseConfig.java
│   └── infrastructure/out/persistence/
│       ├── (componente común de filas y listado)
│       ├── jdbc/                    # adaptadores de hoy y JdbcPersistenceConfig
│       └── r2dbc/                   # adaptadores nuevos
└── src/test/java/com/shoplab/chat/
    ├── support/                     # base de LAB-135
    ├── architecture/persistence/
    ├── persistence/                 # modo, arranque, readiness
    └── infrastructure/out/persistence/

shoplab-infra/apps/chat-service/base/kustomization.yaml
shoplab-helpdesk/infra/docker-compose.yml
```

## Orden de merge

0. PR de esta spec en `shoplab-helpdesk` (#270).
1. `shoplab-infra`: `SHOPLAB_PERSISTENCE_MODE=jdbc` para el chat (PR propio).
2. `shoplab-chat-service`: código y release `0.7.0`.
3. `shoplab-helpdesk`: compose con la imagen publicada y `R2DBC_URL`.

Decidido por el coordinador: la release del chat no espera a `catalog-service`; el orden de ADR-0041 es el de
activación en `dev`.

`shoplab-infra` y `shoplab-chat-service` se trabajan con `git worktree add` desde `origin/main` en
`C:\Users\Leandro\orca\workspaces\<repo>\`.

## Complexity Tracking

Sin desviaciones.
