# Implementation Plan: `catalog-service` con R2DBC

**Branch**: `feature/LAB-140-catalog-service-r2dbc` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

## Summary

Los dos puertos del catálogo pasan a `Mono`/`Flux`, se añaden sus adaptadores R2DBC y los de hoy se conservan una release,
elegidos con `shoplab.persistence.mode`, siguiendo el
[patrón de LAB-136](../LAB-136-eval-service-r2dbc/contracts/migration-pattern.md). Lo propio del catálogo: el cambio de
firmas hasta los controladores y MCP ([research](research.md) D-1, D-2), la paginación con demanda (D-3), un servicio que
migra con la autoconfiguración de Flyway (D-4), que aún no tiene base de pruebas, BlockHound ni reglas reactivas
(D-7, D-8) y cuyo `requestId` no llegaría a los hilos del driver (D-9).

## Technical Context

**Language/Version**: Java 21, Spring Boot 4.1.2

**Primary Dependencies**: WebFlux, `spring-boot-starter-data-r2dbc`, `r2dbc-postgresql`, `r2dbc-pool`, `r2dbc-proxy`,
`spring-boot-starter-opentelemetry` (versiones del BOM), `scram` 3.3; JDBC y Flyway se conservan

**Storage**: PostgreSQL 16, base `catalog`, esquema `catalog`, sin cambios

**Testing**: JUnit, StepVerifier, Testcontainers, BlockHound, ArchUnit, Spring Cloud Contract

**Target Platform**: contenedor Linux (k3s en `dev`, Docker Compose en local)

**Project Type**: servicio web

**Performance Goals**: ninguno medido aquí (LAB-141)

**Constraints**: contratos REST y MCP sin cambios; sin cambios de esquema; `jdbc` en `dev`

**Scale/Scope**: dos puertos, cinco operaciones de lectura, ~32.951 productos, páginas de hasta 200

## Constitution Check

| Principio | Estado |
| --- | --- |
| II. Hexagonal | Pasa: los puertos siguen en `domain`; el dominio solo gana `reactor.core.publisher` (D-2) |
| III. Errores tipados | Pasa: mismos códigos y mismo `GlobalExceptionHandler` |
| IV. Pruebas primero, >= 80 % | Pasa: la batería de puertos se escribe antes que los adaptadores R2DBC |
| V. Evaluación RAG | No aplica: no cambian prompts, recuperación ni modelo |
| VI. Observabilidad | Pasa: span `r2dbc.query` sin valores de parámetros; OTLP apagado |
| VII. Simplicidad y ADR | Pasa: ADR-0041 ya decide; sin ADR nuevo |

Sin desviaciones; revisado de nuevo tras el diseño.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-140-catalog-service-r2dbc/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/persistence-contract.md
└── checklists/requirements.md
```

### Source Code

```text
shoplab-catalog-service/
├── pom.xml, README.md
├── src/main/resources/application.yml
├── src/main/java/com/shoplab/catalog/
│   ├── api/, mcp/, application/, domain/        # firmas reactivas
│   ├── config/                                  # PersistenceProperties, PersistenceConfig
│   ├── shared/config/ReactorContextConfig.java
│   ├── shared/filter/CorrelationFilter.java     # requestId por el contexto de Reactor
│   ├── shared/infrastructure/out/blocking/      # BlockingCalls (solo lo usa jdbc)
│   └── infrastructure/persistence/
│       ├── (SQL y filtro comunes)
│       ├── jdbc/                                # adaptadores de hoy y JdbcPersistenceConfig
│       └── r2dbc/                               # adaptadores nuevos
└── src/test/java/com/shoplab/catalog/
    ├── support/                                 # base de LAB-135
    ├── architecture/, blockhound/
    ├── persistence/                             # modo, arranque, readiness, trazas
    └── infrastructure/persistence/              # batería de puertos

shoplab-infra/apps/catalog-service/base/kustomization.yaml
shoplab-helpdesk/infra/docker-compose.yml
```

Se mantiene la carpeta `infrastructure/persistence/` del servicio (no `infrastructure/out/persistence/`): el patrón se
aplica por los subpaquetes `persistence.jdbc` y `persistence.r2dbc`.

## Orden de merge

0. PR de esta spec en `shoplab-helpdesk`.
1. `shoplab-infra`: `SHOPLAB_PERSISTENCE_MODE=jdbc` para el catálogo (PR propio; los PR de infra van de uno en uno).
2. `shoplab-catalog-service`: código y release `0.3.0`.
3. `shoplab-helpdesk`: compose con la imagen publicada y `R2DBC_URL`, y `validation.md`.

`shoplab-infra` y `shoplab-catalog-service` se trabajan con `git worktree add` desde `origin/main` bajo
`C:\Users\Leandro\orca\workspaces\<repo>\`. La activación en `dev` (orden `eval → catalog → chat → retrieval`) es de
LAB-142.

## Complexity Tracking

Sin desviaciones.
