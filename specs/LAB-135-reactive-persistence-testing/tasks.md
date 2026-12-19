# Tasks: Pruebas de persistencia reactiva con Testcontainers, StepVerifier y reglas de arquitectura

**Input**: Design documents from `/specs/LAB-135-reactive-persistence-testing/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/testing-contract.md](contracts/testing-contract.md), [quickstart.md](quickstart.md)

**Tests**: obligatorias (principio IV de la constitución). Cada criterio de aceptación de LAB-135 se respalda con su
prueba automatizada en `shoplab-service-template` sin añadir código ficticio en `src/main`.

**Organization**: agrupadas por repositorio, en orden de merge. La etiqueta `[US#]` indica la historia de usuario de la
spec. Cada ruta empieza por el nombre del repositorio; ambos son carpetas hermanas
(`C:\Users\Leandro\IdeaProjects\<repo>`).

**Sin `requests.http`**: ninguna tarea añade ni modifica endpoints HTTP.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: se puede hacer en paralelo (archivos distintos, sin dependencias pendientes).

**Orden de merge**: 1) `shoplab-service-template` → 2) `shoplab-helpdesk` (tras el PR previo de esta spec).

---

## Phase 1: `shoplab-service-template` — base y dependencias

- [ ] T001 Crear la rama `feature/LAB-135-reactive-persistence-testing` desde `origin/main` en un worktree nuevo de `shoplab-service-template` (no tocar el checkout local si está en otra rama), ejecutar `./mvnw -B -ntp verify` sin cambios en `shoplab-service-template/pom.xml` y anotar pruebas y cobertura como línea base en `shoplab-helpdesk/specs/LAB-135-reactive-persistence-testing/validation.md`.
- [ ] T002 Actualizar `shoplab-service-template/pom.xml`: añadir en ámbito `test` `org.springframework.boot:spring-boot-testcontainers` y `org.testcontainers:testcontainers-r2dbc` sin `<version>` (del BOM de Spring Boot), añadir `<blockhound.version>1.0.18.RELEASE</blockhound.version>` con `io.projectreactor.tools:blockhound` (`test`), y configurar `maven-surefire-plugin` con `<argLine>@{argLine} -XX:+AllowRedefinitionToAddDeleteMethods</argLine>` (preservando el agente de JaCoCo). Conservar la fijación `scram` 3.3 (LAB-134) y no subir ninguna versión ajena.

---

## Phase 2: `shoplab-service-template` — US1, base de integración con `@ServiceConnection` (P1) 🎯 MVP

**Goal**: una clase base reutilizable con `TestDatabase` (`pgvector/pgvector:0.8.7-pg16`) y `@ServiceConnection` para R2DBC y Flyway que conserva `search_path` (`template,public`) y no expone ningún `DataSource`.

**Independent Test**: `./mvnw -B -ntp test` en verde con un único contenedor PostgreSQL por JVM y `R2dbcPersistenceIntegrationTest` validando `search_path`, ausencia de `DataSource` y cotas del pool.

- [ ] T003 [US1] Crear `shoplab-service-template/src/test/java/com/shoplab/template/support/TestDatabaseConfiguration.java` (`@TestConfiguration(proxyBeanMethods = false)`): declarar `@Bean(destroyMethod = "") @ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class})` devolviendo `TestDatabase.instance()` (sin duplicar contenedor ni detenerlo al cerrar contextos) y un bean `ConnectionFactoryOptionsBuilderCustomizer` que copie `R2dbcProperties.getProperties()` al `ConnectionFactoryOptions.Builder` para preservar `spring.r2dbc.properties.schema`.
- [ ] T004 [US1] Crear la clase base abstracta `shoplab-service-template/src/test/java/com/shoplab/template/support/ReactivePersistenceIntegrationTestBase.java` anotada con `@SpringBootTest` e `@Import(TestDatabaseConfiguration.class)`.
- [ ] T005 [US1] Migrar las pruebas de integración estándar a `extends ReactivePersistenceIntegrationTestBase` eliminando su `@DynamicPropertySource` repetido: `shoplab-service-template/src/test/java/com/shoplab/template/ServiceSmokeTest.java`, `shoplab-service-template/src/test/java/com/shoplab/template/persistence/R2dbcPersistenceIntegrationTest.java`, `shoplab-service-template/src/test/java/com/shoplab/template/observability/DatabaseHealthAndMetricsTest.java` y `shoplab-service-template/src/test/java/com/shoplab/template/observability/DatabaseCorrelationTracingTest.java`. Conservar `TestDatabase.register` en `shoplab-service-template/src/test/java/com/shoplab/template/persistence/FlywayBeforePoolIntegrationTest.java` y `shoplab-service-template/src/test/java/com/shoplab/template/observability/DatabaseUnavailableReadinessTest.java` (sobrescriben URLs). Ejecutar `./mvnw -B -ntp test` y comprobar todo en verde.

**Checkpoint**: la clase base con `@ServiceConnection` funciona para toda la suite de integración existente.

---

## Phase 3: `shoplab-service-template` — US2, pruebas de adaptador con `StepVerifier` y rollback reactivo (P1)

**Goal**: demostrar con pruebas ejecutables en `src/test` el contrato de adaptadores R2DBC (`StepVerifier`: éxito, vacío, error tipado sin `ResponseEntity`, cancelación a mitad de `Flux`) y el rollback de una transacción reactiva multi-escritura con `TransactionalOperator`.

**Independent Test**: `./mvnw -B -ntp test -Dtest=ReactiveAdapterReferenceIntegrationTest,ReactiveTransactionRollbackIntegrationTest`.

- [ ] T006 [US2] Crear el adaptador de referencia solo en pruebas `shoplab-service-template/src/test/java/com/shoplab/template/persistence/ReferenceServiceEntityAdapter.java` sobre `template.service_entity` (`V1__initial_schema.sql`), usando `DatabaseClient` y `TransactionalOperator`: métodos `insert`, `findById`, `findByStatus`, `deleteByPrefix` y `insertAllAtomically`, traduciendo `DuplicateKeyException`/`DataIntegrityViolationException` a `BusinessException(ResponseCodeEnum.DUPLICATE_ENTITY, cause)` y otros `DataAccessException`/`R2dbcException` a `TechnicalException(ResponseCodeEnum.DATABASE_ERROR, cause)`, sin importar ni devolver `ResponseEntity`. No añadir código ficticio en `shoplab-service-template/src/main/`.
- [ ] T007 [P] [US2] Crear `shoplab-service-template/src/test/java/com/shoplab/template/persistence/ReactiveAdapterReferenceIntegrationTest.java` (`extends ReactivePersistenceIntegrationTestBase`, usando `StepVerifier` sin `.block()` en las cadenas probadas) que verifique: (a) inserción y lectura con éxito (`Mono` y `Flux`); (b) búsqueda inexistente y listado vacío completan sin emitir ni fallar; (c) error de clave duplicada traducido a `BusinessException` (`TMPL_DB_00002`) y error SQL técnico traducido a `TechnicalException` (`TMPL_DB_00001`), comprobando además que ningún método del adaptador devuelve `ResponseEntity`; y (d) cancelación a mitad de un `Flux` (`expectNextCount(2).thenCancel().verify()`) seguida de una consulta nueva que confirma que el pool sigue devolviendo conexiones.
- [ ] T008 [P] [US2] Crear `shoplab-service-template/src/test/java/com/shoplab/template/persistence/ReactiveTransactionRollbackIntegrationTest.java` (`extends ReactivePersistenceIntegrationTestBase`) que verifique con `StepVerifier` sobre `TransactionalOperator`: (a) fallo intermedio tras la primera escritura (excepción simulada tras insertar la primera fila y fallo de clave duplicada en la segunda escritura) propaga el error y una consulta posterior devuelve vacío (rollback completo verificado); y (b) confirmación (commit) cuando todas las escrituras de la transacción completan con éxito.

---

## Phase 4: `shoplab-service-template` — US3, BlockHound activo sin excepciones JDBC (P1)

**Goal**: vigilar toda la suite con BlockHound sin permisos para JDBC y demostrar con una prueba negativa que una llamada JDBC en un hilo no bloqueante hace fallar la suite.

**Independent Test**: `./mvnw -B -ntp test -Dtest=BlockHoundJdbcDetectionTest` y `./mvnw -B -ntp test` completo en verde con BlockHound instalado.

- [ ] T009 [P] [US3] Crear `shoplab-service-template/src/test/java/com/shoplab/template/blockhound/TemplateBlockHoundIntegration.java` (implementando `BlockHoundIntegration` con cero excepciones JDBC y cero comodines), `shoplab-service-template/src/test/java/com/shoplab/template/blockhound/BlockHoundSessionListener.java` (instalando BlockHound una vez en `launcherSessionOpened`) y `shoplab-service-template/src/test/resources/META-INF/services/org.junit.platform.launcher.LauncherSessionListener`.
- [ ] T010 [US3] Crear `shoplab-service-template/src/test/java/com/shoplab/template/blockhound/BlockHoundJdbcDetectionTest.java` (`extends ReactivePersistenceIntegrationTestBase`): (a) prueba negativa que ejecuta una llamada JDBC real (`DriverManager.getConnection(...)` contra `TestDatabase.instance()`) en un hilo no bloqueante (`Schedulers.parallel()`) y verifica con `StepVerifier` que falla con `BlockingOperationError` en la cadena de causas; (b) prueba positiva que ejecuta una consulta R2DBC con `DatabaseClient` y completa sin errores de bloqueo. Ejecutar `./mvnw -B -ntp test` completo y comprobar que toda la suite pasa bajo BlockHound sin añadir ninguna excepción JDBC (si apareciera un bloqueo ajeno a JDBC de infraestructura de Spring/OpenTelemetry, permitir solo clase y método exactos documentando el motivo).

---

## Phase 5: `shoplab-service-template` — US4, regla ArchUnit contra JDBC y `BlockingCalls` fuera de Flyway (P2)

**Goal**: regla ArchUnit reutilizable que prohíbe `java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient` y `BlockingCalls` fuera de Flyway, activa sin excepciones transitorias en la plantilla y parametrizable para servicios en migración.

**Independent Test**: `./mvnw -B -ntp test -Dtest=ReactivePersistenceArchitectureTest`.

- [ ] T011 [P] [US4] Crear `shoplab-service-template/src/test/java/com/shoplab/template/architecture/ReactivePersistenceArchitectureRules.java` con `noJdbcOutsideFlyway()` y `noJdbcOutsideFlyway(String... transitionalJdbcPackages)`: prohíbe en clases de producción cualquier dependencia a `java.sql..`, `javax.sql..`, `org.springframework.jdbc..` (`JdbcTemplate`, `JdbcClient`, etc.) y cualquier clase con nombre simple `BlockingCalls`, excluyendo únicamente `..flyway..`, `ModuleSchemaMigrator` y los paquetes transitorios recibidos por parámetro.
- [ ] T012 [P] [US4] Crear los fixtures de autoverificación bajo `shoplab-service-template/src/test/java/com/shoplab/template/architecture/violations/`: `BlockingCalls.java`, `UsesJavaSql.java`, `UsesJavaxSql.java`, `UsesJdbcTemplate.java`, `UsesJdbcClient.java`, `UsesBlockingCalls.java`, `ModuleSchemaMigrator.java`, `flyway/AllowedFlywayConfig.java` y `transitional/LegacyJdbcAdapter.java`, usando cada tipo realmente en el cuerpo de los métodos para pasar Checkstyle y PMD sin violaciones.
- [ ] T013 [US4] Crear `shoplab-service-template/src/test/java/com/shoplab/template/architecture/ReactivePersistenceArchitectureTest.java` que verifique: (a) el código de producción (`ImportOption.Predefined.DO_NOT_INCLUDE_TESTS`) satisface `noJdbcOutsideFlyway()` sin exclusiones transitorias; (b) prueba parametrizada que confirma `AssertionError` para cada uno de los cinco fixtures prohibidos (`UsesJavaSql`, `UsesJavaxSql`, `UsesJdbcTemplate`, `UsesJdbcClient`, `UsesBlockingCalls`); (c) `flyway/AllowedFlywayConfig` y `ModuleSchemaMigrator` pasan la regla; y (d) `transitional/LegacyJdbcAdapter` pasa con `noJdbcOutsideFlyway("..transitional..")` y falla con `noJdbcOutsideFlyway()`.

---

## Phase 6: `shoplab-service-template` — documentación y verificación final

- [ ] T014 [P] Actualizar `shoplab-service-template/README.md`: documentar `ReactivePersistenceIntegrationTestBase` (`@ServiceConnection` para R2DBC y Flyway), los patrones de referencia (`StepVerifier` y rollback con `TransactionalOperator`), BlockHound activo sin excepciones JDBC y cómo activar `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(...)` durante y después de la migración de un servicio.
- [ ] T015 Ejecutar en `shoplab-service-template`: `./mvnw -B -ntp verify` (confirmar pruebas en verde con Docker, BlockHound, ArchUnit, JaCoCo >= 80 %, Checkstyle y PMD sin violaciones), `./mvnw -B -ntp dependency:tree -Dincludes='org.springframework.boot:spring-boot-testcontainers,org.testcontainers:testcontainers-r2dbc,io.projectreactor.tools:blockhound,com.ongres.scram:*'` (confirmar versiones del BOM y `scram` 3.3) y `git status`; anotar salidas y métricas en `shoplab-helpdesk/specs/LAB-135-reactive-persistence-testing/validation.md`.

---

## Phase 7: `shoplab-helpdesk` — documentación, evidencia y cierre

- [ ] T016 En `shoplab-helpdesk`: una vez fusionado el PR previo de esta spec, recrear la rama de implementación desde `origin/main` (o continuar en la rama si sigue abierta) y actualizar `shoplab-helpdesk/docs/fases/F5-creacion-de-servicios-desde-plantilla.md` (sección de verificación local y pruebas de arquitectura) documentando `ReactivePersistenceIntegrationTestBase` con `@ServiceConnection`, las pruebas `StepVerifier` y rollback reactivo, BlockHound sin excepciones JDBC, la regla ArchUnit de persistencia reactiva y la nota de `scram` 3.3 para servicios que añadan `r2dbc-postgresql`.
- [ ] T017 Completar `shoplab-helpdesk/specs/LAB-135-reactive-persistence-testing/validation.md` trazando cada criterio de aceptación de LAB-135 a su prueba/verificación, confirmar que no hay cambios en `shoplab-eval-service`, `shoplab-catalog-service`, `shoplab-chat-service`, `shoplab-retrieval-service`, `shoplab-infra` ni `shoplab-contracts`, verificar `make up` funcionando en `shoplab-helpdesk` (sin pasadas extra) y marcar estas tareas.
- [ ] T018 Con permiso del usuario, abrir los PR en orden `1) shoplab-service-template → 2) shoplab-helpdesk`, con título `feat(testing): [LAB-135] ...` en la plantilla y `docs(testing): [LAB-135] ...` en `shoplab-helpdesk` (Conventional Commits en inglés).

---

## Dependencies & Execution Order

- **Fase 1** (`T001 → T002`) bloquea todas las fases de `shoplab-service-template`.
- **US1 (Fase 2: `T003 → T004 → T005`)** bloquea **US2 (Fase 3)** y **US3 (Fase 4)** porque sus pruebas heredan de `ReactivePersistenceIntegrationTestBase`.
- **US2 (Fase 3)**, **US3 (Fase 4)** y **US4 (Fase 5)** son independientes entre sí una vez completa Fase 2 (y Fase 5 solo depende de Fase 1).
- **Fase 6 (`T014`, `T015`)** cierra `shoplab-service-template` antes de abrir el PR 1.
- **Fase 7 (`T016 → T017 → T018`)** actualiza `shoplab-helpdesk` y se fusiona en segundo lugar tras `shoplab-service-template`.

## Parallel Opportunities

- En Fase 3: `T007` y `T008` en paralelo tras `T006`.
- En Fase 5: `T011` y `T012` en paralelo antes de `T013`; toda la Fase 5 puede avanzar en paralelo con Fases 3 y 4.
- `T014` (`shoplab-service-template/README.md`) y `T016` (`shoplab-helpdesk/docs/fases/...`) se pueden redactar en paralelo una vez fijados los nombres finales de clase.

## Implementation Strategy

1. **MVP (Fases 1 y 2)**: dependencias y clase base `@ServiceConnection` funcionando para toda la suite actual.
2. **Patrones y guardias (Fases 3, 4 y 5)**: pruebas de adaptador con `StepVerifier`, rollback transaccional, BlockHound sin excepciones JDBC y regla ArchUnit autoverificada.
3. **Cierre (Fases 6 y 7)**: `./mvnw verify` con JaCoCo >= 80 %, documentación en ambos repos, comprobación de `make up` y PR en orden `shoplab-service-template → shoplab-helpdesk`.
