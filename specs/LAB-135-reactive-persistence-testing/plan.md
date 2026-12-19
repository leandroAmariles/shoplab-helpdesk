# Implementation Plan: Pruebas de persistencia reactiva con Testcontainers, StepVerifier y reglas de arquitectura

**Branch**: `feature/LAB-135-reactive-persistence-testing` | **Date**: 2026-12-19 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-135-reactive-persistence-testing/spec.md`

## Summary

Sobre la configuración R2DBC y `TestDatabase` dejados por LAB-134 en `shoplab-service-template`, esta historia entrega
la base común de pruebas de persistencia reactiva: una clase base abstracta con Testcontainers
(`pgvector/pgvector:0.8.7-pg16`) y `@ServiceConnection` acotado a R2DBC y Flyway (preservando `search_path` vía
`ConnectionFactoryOptionsBuilderCustomizer`), pruebas de referencia en `src/test` con `StepVerifier` (éxito, vacío,
error traducido a excepción tipada sin `ResponseEntity`, cancelación de `Flux`) y rollback transaccional reactivo
(`TransactionalOperator`), BlockHound activo en toda la suite sin excepciones JDBC con prueba negativa sobre el bucle de
eventos, y una regla ArchUnit reutilizable contra `java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient` y
`BlockingCalls` fuera de la configuración de Flyway. `shoplab-helpdesk` actualiza la guía de creación de servicios y la
evidencia de validación. Todas las decisiones técnicas verificadas están en [research.md](research.md).

## Technical Context

**Language/Version**: Java 21 (plantilla); Markdown (documentación y spec).

**Primary Dependencies**: Spring Boot 4.1.2 (WebFlux, Data R2DBC, Flyway, Actuator, OpenTelemetry); `r2dbc-postgresql`
1.1.3 (`scram-client`/`scram-common` 3.3 por CVE-2026-53712, desviación de LAB-134). Nuevas dependencias de pruebas:
`spring-boot-testcontainers` (BOM 4.1.2), `testcontainers-r2dbc` (BOM 2.0.5),
`org.junit.platform:junit-platform-launcher` (BOM) e `io.projectreactor.tools:blockhound:1.0.18.RELEASE` (`test`). Ya
presentes: `reactor-test`, `testcontainers-postgresql`, `archunit-junit5` 1.4.1.

**Storage**: PostgreSQL 16 con pgvector (`pgvector/pgvector:0.8.7-pg16`); reutiliza `template.service_entity` (`V1`),
sin cambios de esquema.

**Testing**: JUnit 5, `StepVerifier`, Testcontainers (`@ServiceConnection`), BlockHound (`LauncherSessionListener`),
ArchUnit; JaCoCo >= 80 %, Checkstyle y PMD (main y test).

**Target Platform**: ejecución local (`./mvnw verify` con Docker) y CI de `shoplab-ci` (`java-service.yml@v1`).

**Project Type**: infraestructura de pruebas y reglas de arquitectura en la plantilla de microservicio reactivo +
documentación en `shoplab-helpdesk`.

**Performance Goals**: ninguno en esta historia (LAB-141); reutilizar el contenedor único de `TestDatabase` para no
penalizar el tiempo de suite.

**Constraints**: cero código ficticio en `src/main`; cero excepciones JDBC en BlockHound; sin tocar servicios existentes
(`eval`, `catalog`, `chat`, `retrieval`), `shoplab-infra` ni `shoplab-contracts`; sin subir versiones ajenas.

**Scale/Scope**: dos repositorios (`shoplab-service-template` y `shoplab-helpdesk`); sin endpoints HTTP nuevos.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Resultado |
| --- | --- |
| I. Monolito modular primero | N/A: extracción a servicios ya decidida (ADR-0031) |
| II. Hexagonal y dominio puro | PASS: no añade código de dominio ni producción; refuerza fronteras con ArchUnit |
| III. Identificadores en inglés y errores tipados | PASS: todos los identificadores Java en inglés; el adaptador de referencia traduce a `BusinessException`/`TechnicalException` con `ResponseCodeEnum` y sin `ResponseEntity` |
| IV. Pruebas primero y cobertura (NON-NEGOTIABLE) | PASS: toda la historia endurece la disciplina de pruebas reactivas, BlockHound, ArchUnit y mantiene JaCoCo >= 80 % |
| V. Evaluación RAG | N/A: no toca recuperación, prompts ni modelos |
| VI. Observabilidad y secretos | PASS: las pruebas de trazas y métricas de LAB-134 migran a la clase base sin regresiones; cero secretos nuevos |
| VII. Simplicidad y decisiones documentadas | PASS: reutiliza `TestDatabase` y sigue ADR-0041 sin introducir librerías Maven compartidas ni código ficticio en `src/main` |
| Arranque local (`make up`) | PASS: sin cambios en compose ni `shoplab-infra` |

**Re-check tras el diseño**: sin cambios. No hay desviaciones de la constitución que justificar.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-135-reactive-persistence-testing/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── testing-contract.md
├── checklists/
│   └── requirements.md
├── tasks.md
└── validation.md          # lo crea la implementación
```

No hay `requests.http`: la historia no añade ni modifica endpoints HTTP.

### Source Code (dos repositorios)

```text
shoplab-service-template/
├── pom.xml                                                                                 # +spring-boot-testcontainers, +testcontainers-r2dbc, +junit-platform-launcher, +blockhound, surefire argLine
├── README.md                                                                               # documenta base de pruebas, BlockHound y ArchUnit
└── src/test/
    ├── resources/
    │   └── META-INF/services/
    │       └── org.junit.platform.launcher.LauncherSessionListener                         # nuevo: instala BlockHound
    └── java/com/shoplab/template/
        ├── ServiceSmokeTest.java                                                           # migra a la clase base
        ├── support/
        │   ├── TestDatabase.java                                                           # existente: singleton pgvector + register() para URLs a medida
        │   ├── TestDatabaseConfiguration.java                                              # nuevo: customizer search_path (sin bean Startable)
        │   ├── ReactivePersistenceIntegrationTestBase.java                                 # nuevo: clase base abstracta con campo estático @ServiceConnection (R2DBC + Flyway)
        │   └── SharedContainerSurvivalIntegrationTest.java                                 # nuevo: verifica imagen pgvector y supervivencia tras @DirtiesContext
        ├── persistence/
        │   ├── R2dbcPersistenceIntegrationTest.java                                        # migra a la clase base
        │   ├── FlywayBeforePoolIntegrationTest.java                                        # conserva TestDatabase.register (base vacía ad hoc)
        │   ├── ReferenceServiceEntityAdapter.java                                          # nuevo (solo test): molde R2DBC + errores discriminados por SQLState + transacciones
        │   ├── ReactiveAdapterReferenceIntegrationTest.java                                # nuevo: StepVerifier (éxito, vacío, 23505 vs 23502/SQL, cancelación de Flux + pool)
        │   └── ReactiveTransactionRollbackIntegrationTest.java                             # nuevo: rollback multi-escritura verificado y commit con TransactionalOperator
        ├── observability/
        │   ├── DatabaseHealthAndMetricsTest.java                                           # migra a la clase base
        │   ├── DatabaseCorrelationTracingTest.java                                         # migra a la clase base
        │   └── DatabaseUnavailableReadinessTest.java                                       # conserva TestDatabase.register (puerto R2DBC cerrado)
        ├── blockhound/
        │   ├── BlockHoundSessionListener.java                                              # nuevo
        │   ├── TemplateBlockHoundIntegration.java                                          # nuevo: cero excepciones JDBC ni comodines
        │   └── BlockHoundJdbcDetectionTest.java                                            # nuevo: prueba negativa JDBC, positiva R2DBC y cero permisos en integración
        └── architecture/
            ├── HexagonalArchitectureTest.java                                              # existente sin cambios de alcance
            ├── ReactivePersistenceArchitectureRules.java                                   # nuevo: CompositeArchRule con allowEmptyShould(true) + sobrecarga transitoria
            ├── ReactivePersistenceArchitectureTest.java                                    # nuevo: producción + autoverificación con fixtures y controles negativos
            └── violations/                                                                 # nuevo: fixtures negativos y positivos (excluidos de producción)
                ├── BlockingCalls.java
                ├── UsesJavaSql.java
                ├── UsesJavaxSql.java
                ├── UsesJdbcTemplate.java
                ├── UsesJdbcClient.java
                ├── UsesBlockingCalls.java
                ├── ModuleSchemaMigrator.java
                ├── flyway/AllowedFlywayConfig.java
                └── transitional/
                    ├── LegacyJdbcAdapter.java
                    └── DatabaseConfig.java

shoplab-helpdesk/
├── docs/fases/F5-creacion-de-servicios-desde-plantilla.md                                  # actualiza sección de verificación, BlockHound y ArchUnit
└── specs/LAB-135-reactive-persistence-testing/
```

**Structure Decision**: toda la base de pruebas vive en `shoplab-service-template/src/test` siguiendo los paquetes
existentes (`support`, `persistence`, `observability`, `architecture`) más `blockhound` (mismo nombre de paquete que en
`eval`, `chat` y `retrieval`). Ningún archivo de `src/main` cambia.

## Repositorios, contratos y orden de merge

| Orden | Repositorio | Qué entrega | Efecto al fusionar |
| --- | --- | --- | --- |
| 1 | `shoplab-service-template` | Dependencias de prueba, clase base `@ServiceConnection`, pruebas de referencia (`StepVerifier` + rollback), BlockHound y regla ArchUnit | Ninguno en `dev`: la plantilla no publica imagen ni cambia servicios en marcha |
| 2 | `shoplab-helpdesk` | Guía `F5` actualizada y `validation.md` / tareas cerradas (tras fusionar la spec en su PR previo) | Solo documentación |

Esta spec se revisa primero en su propio PR de `shoplab-helpdesk`; la implementación se abre después en el orden
`1) shoplab-service-template → 2) shoplab-helpdesk`.

**Contratos compartidos afectados**: [contracts/testing-contract.md](contracts/testing-contract.md) (heredado por
LAB-136 a LAB-140). No cambian contratos HTTP, eventos, `shoplab-contracts` ni `shoplab-infra`.

## Riesgos

| Riesgo | Qué se hace |
| --- | --- |
| `@ServiceConnection` borra `spring.r2dbc.properties.schema` | `TestDatabaseConfiguration` registra un `ConnectionFactoryOptionsBuilderCustomizer` que copia `R2dbcProperties.getProperties()`; `R2dbcPersistenceIntegrationTest` lo verifica contra `SHOW search_path` y consulta sin esquema |
| Spring cierra el contenedor singleton entre clases con contextos distintos | Declarar `@ServiceConnection` en un campo `static final PostgreSQLContainer` de la clase base (sin bean `Startable`, ya que `TestcontainersLifecycleBeanPostProcessor` cerraría incluso un `@Bean(destroyMethod = "")`); `SharedContainerSurvivalIntegrationTest` lo verifica cerrando un contexto con `@DirtiesContext` |
| BlockHound detecta un bloqueo inesperado de Spring Boot 4.1.2 / OpenTelemetry / Logstash en la plantilla | Ejecutar toda la suite existente al activar BlockHound; si aparece un bloqueo ajeno a JDBC, aislar clase y método exactos y documentar el motivo; **nunca** permitir JDBC ni comodines |
| Checkstyle o PMD fallan en fixtures de ArchUnit (imports intencionales o parámetros sin uso) | Escribir los fixtures con usos reales de cada tipo prohibido (sin imports sin usar ni parámetros muertos) y verificar Checkstyle y PMD efectivamente en la implementación mediante `./mvnw -B -ntp verify` |
| Trivy falla por una dependencia nueva | Comprobar `dependency:tree` y la CI del PR; mantener `scram` 3.3 (LAB-134) y recordar esa desviación para LAB-136 a LAB-140 |

## Complexity Tracking

Sin violaciones de la constitución.
