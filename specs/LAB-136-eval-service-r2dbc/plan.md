# Implementation Plan: `eval-service` lee y guarda el historial de evaluación con R2DBC

**Branch**: `feature/LAB-136-eval-service-r2dbc` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-136-eval-service-r2dbc/spec.md`

## Summary

`eval-service` gana adaptadores R2DBC (`DatabaseClient`, `TransactionalOperator`) para `EvalRunStorePort` y
`EvalHistoryPort`; los puertos, el dominio, los casos de uso y los controladores no cambian. Los adaptadores JDBC se
conservan una release en su propio subpaquete y se eligen con `shoplab.persistence.mode=jdbc|r2dbc` (defecto `r2dbc`).
El servicio adopta la base de pruebas y la regla de arquitectura de LAB-135, con una batería de pruebas que se ejecuta
contra los dos adaptadores, y el stack R2DBC estándar de la plantilla (incluidos `r2dbc-proxy` y el starter de OpenTelemetry con OTLP apagado). `shoplab-infra` fija `jdbc` en `dev` antes de la release y `shoplab-helpdesk` sube la imagen
del compose local y documenta el patrón para LAB-137, LAB-139 y LAB-140. Las decisiones están en
[research.md](research.md); el patrón reutilizable, en [contracts/migration-pattern.md](contracts/migration-pattern.md).

## Technical Context

**Language/Version**: Java 21; YAML de Kustomize y compose.

**Primary Dependencies**: Spring Boot 4.1.2 (WebFlux, Actuator); nuevas, con versión del BOM:
`spring-boot-starter-data-r2dbc`, `r2dbc-postgresql` 1.1.3 (alcance `compile`), `r2dbc-pool` 1.0.2, `r2dbc-proxy` 1.1.7,
`spring-boot-starter-opentelemetry`; en pruebas `spring-boot-testcontainers`, `testcontainers-r2dbc` y
`opentelemetry-sdk-testing`; `scram-client`/`scram-common` fijadas a 3.3. Se conservan `spring-boot-starter-jdbc`,
`org.postgresql:postgresql` y Flyway.

**Storage**: PostgreSQL 16 con pgvector; esquema `eval`; sin cambios de esquema.

**Testing**: JUnit 5, Testcontainers (`pgvector/pgvector:0.8.7-pg16`, `@ServiceConnection`), `StepVerifier`, BlockHound,
ArchUnit, Spring Cloud Contract; JaCoCo >= 80 %.

**Target Platform**: contenedor Linux; k3s local (`dev`) y Docker compose.

**Project Type**: microservicio web reactivo (arquitectura hexagonal) más manifiestos y compose.

**Performance Goals**: ninguno en esta historia (LAB-141).

**Constraints**: contratos HTTP y esquema intactos; `dev` sigue en JDBC; ninguna variable de `dev` cambia; sin versiones
ajenas nuevas.

**Scale/Scope**: tres repositorios; dos adaptadores nuevos, uno por puerto; sin endpoints nuevos ni cambiados.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Resultado |
| --- | --- |
| I. Monolito modular primero | N/A: la extracción ya está decidida (ADR-0031, ADR-0035) |
| II. Hexagonal y dominio puro | PASS: solo cambia `infrastructure/out/persistence` y configuración; puertos, casos de uso y dominio intactos; los adaptadores resuelven la base y mapean con un componente explícito |
| III. Identificadores en inglés y errores tipados | PASS: mismas excepciones tipadas; el `GlobalExceptionHandler` sigue siendo el único mapeo a HTTP |
| IV. Pruebas primero y cobertura | PASS: cada comportamiento tiene su prueba antes del cambio; Testcontainers con base real; cobertura >= 80 % |
| V. Evaluación RAG | N/A: no cambia recuperación, prompts ni modelos; es el historial de las mediciones, no su cálculo |
| VI. Observabilidad y secretos | PASS: métricas del pool, spans `r2dbc.query` y `requestId` y `traceId` en los logs (OTLP apagado); contraseñas por entorno; ningún texto de negocio en errores |
| VII. Simplicidad y decisiones documentadas | PASS: ADR-0041 cubre la persistencia; sin `offset`/cursor, destino de trazas ni escritura por lotes; sin ADR nuevo |
| Arranque local de `shoplab-helpdesk` | PASS: `make up` se comprueba al cerrar |

**Re-check tras el diseño**: sin cambios. Complejidad añadida y justificada: dos modos coexisten una release por exigencia de
ADR-0041 (ver Complexity Tracking).

## Project Structure

### Documentation (this feature)

```text
specs/LAB-136-eval-service-r2dbc/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/migration-pattern.md
├── checklists/requirements.md
├── tasks.md
└── validation.md          # lo crea la implementación
```

No hay `requests.http`: la historia no añade ni cambia endpoints HTTP.

### Source Code (tres repositorios)

```text
shoplab-eval-service/
├── pom.xml                                                    # stack R2DBC estándar y scram 3.3
├── README.md                                                  # modos, variables, vuelta atrás
├── src/main/resources/application.yml                         # spring.r2dbc.*, readiness, OTLP apagado
├── src/main/java/com/shoplab/eval/
│   ├── config/PersistenceProperties.java                      # nuevo: shoplab.persistence.mode (valida); se registra en EvalConfig
│   ├── shared/config/DatabaseConfig.java                      # DataSource privado sin pool para Flyway; DataSource con pool solo en jdbc
│   ├── infrastructure/out/persistence/
│   │   ├── EvalRowConverter.java (común, sin JDBC)            # nuevo: conversión de jsonb y filas
│   │   ├── jdbc/JdbcEvalRunStoreAdapter.java                  # movido, condicionado a mode=jdbc
│   │   ├── jdbc/JdbcEvalHistoryAdapter.java                   # movido, condicionado a mode=jdbc
│   │   └── r2dbc/{R2dbcEvalRunStoreAdapter,R2dbcEvalHistoryAdapter}.java   # nuevos
│   └── shared/infrastructure/out/blocking/BlockingCalls.java  # sin cambios; solo lo usa el paquete jdbc
└── src/test/
    ├── java/com/shoplab/eval/support/{ReactivePersistenceIntegrationTestBase,TestDatabase,TestDatabaseConfiguration,SqlFixtures}.java
    ├── java/com/shoplab/eval/infrastructure/out/persistence/{EvalPersistencePortContractTests (abstracta),R2dbc…Tests,Jdbc…Tests,CrossModeTests}.java
    ├── java/com/shoplab/eval/persistence/{PersistenceModeTests,R2dbcTypesTests,FlywayBeforePoolTests}.java
    ├── java/com/shoplab/eval/architecture/persistence/{ReactivePersistenceArchitectureRules,ReactivePersistenceArchitectureTests}.java + violations/
    ├── java/com/shoplab/eval/observability/R2dbcQueryTracingTests.java   # span r2dbc.query, requestId y traceId
    └── java/com/shoplab/eval/blockhound/…                      # permisos sin JDBC, prueba negativa

shoplab-infra/
└── apps/eval-service/base/kustomization.yaml                  # SHOPLAB_PERSISTENCE_MODE=jdbc (dev)

shoplab-helpdesk/
├── infra/docker-compose.yml                                   # eval-service: R2DBC_URL e imagen de la release
├── docs/fases/F5-creacion-de-servicios-desde-plantilla.md     # sección: migrar un servicio existente
└── specs/LAB-136-eval-service-r2dbc/
```

**Structure Decision**: se conserva la estructura hexagonal del servicio. Lo nuevo va en `infrastructure/out/persistence`
(adaptadores y conversión común), `config` (propiedad) y `shared/config` (fuente de datos), como en la plantilla.

## Repositorios, contratos y orden de merge

| Orden | Repositorio | Qué entrega | Efecto al fusionar |
| --- | --- | --- | --- |
| 0 | `shoplab-helpdesk` | Esta spec (solo documentación, PR propio) | Ninguno |
| 1 | `shoplab-infra` | `SHOPLAB_PERSISTENCE_MODE=jdbc` para `eval-service` en `dev` | El `ConfigMap` cambia de nombre y reinicia `eval-service` (`maxSurge: 0`); la imagen actual ignora la variable |
| 2 | `shoplab-eval-service` | Adaptadores R2DBC, modo, pruebas, guardas y `README` | Release-please abre su PR de release; al fusionarlo se publica `v0.2.0` y **el job de despliegue sube la imagen de `dev`**, que arranca en JDBC por el paso 1 |
| 3 | `shoplab-helpdesk` | `R2DBC_URL` e imagen en el compose, guía F5, `validation.md` | El compose local (`make up-all`) pasa a `r2dbc`; `make up` (clúster de `dev`) es la comprobación de entorno |

El orden 1 → 2 es obligatorio por el job de despliegue (ADR-0041, punto 2). La fusión 3 espera a que la imagen de la
release exista en GHCR, porque el compose la fija por versión.

**Contratos compartidos afectados**: la propiedad `shoplab.persistence.mode` (nueva) y el patrón de
[contracts/migration-pattern.md](contracts/migration-pattern.md). No cambian contratos HTTP, `shoplab-contracts`, eventos,
gateway ni frontend.

## Riesgos

| Riesgo | Qué se hace |
| --- | --- |
| La release sale antes de fijar `jdbc` en `dev` y `dev` arranca en `r2dbc` | Orden de merge 1 → 2; la tarea de infra exige verificar la fusión antes de abrir el PR de release. Vuelta atrás: `SHOPLAB_PERSISTENCE_MODE=jdbc` |
| `jsonb` o `text[]` se escriben distinto con el driver reactivo | Prueba de tipos en los dos sentidos antes de escribir los adaptadores (D-6) |
| El guardado deja una ejecución a medias si la transacción no envuelve toda la cadena o se cancela | Prueba de fallo inyectado y de cancelación con el contador del pool (FR-003, FR-018) |
| `scram` 3.3 rompe la autenticación del driver JDBC | Se prueba el adaptador JDBC y Flyway tras fijarlo (D-11); si falla, se deja la fijación solo para el driver reactivo y se anota |
| Readiness depende de la URL reactiva en modo `jdbc` | `R2DBC_URL` ya está en `dev` (LAB-134); documentado en el `README` (D-12) |
| Las pruebas existentes dependen de `JdbcTemplate` y fallan sin `DataSource` | Se migran a `DatabaseClient` antes de cambiar el modo por defecto (D-9) |
| `r2dbc-proxy` y OpenTelemetry no conviven con el pool, la transacción, BlockHound o `scram` 3.3 | Es lo que `eval` valida primero (decisión del coordinador): prueba con `opentelemetry-sdk-testing` y `HelpdeskBlockHoundIntegration` con el permiso de `NativePRNG` desde el principio |
| Añadir las dependencias R2DBC rompe el contexto actual (sin `ConnectionFactory`→`DataSource`) | La declaración explícita del `DataSource` entra en el mismo paso que el `pom.xml` (T005); no se ejecutan pruebas antes |
| El pool por defecto agota PostgreSQL en una suite con muchos contextos | Se conserva `max_connections` alto en el contenedor de pruebas; `initial-size` 2 |

## Complexity Tracking

| Desviación | Por qué hace falta | Alternativa más simple descartada |
| --- | --- | --- |
| Dos adaptadores por puerto durante una release | ADR-0041 exige vuelta atrás por propiedad y retirar JDBC después | Migrar sin vuelta atrás: sin forma de revertir en `dev` sin una release |
| Batería de pruebas que corre contra los dos | Garantiza la equivalencia que pide el criterio y evita dos copias | Duplicar las pruebas por adaptador: divergen |
