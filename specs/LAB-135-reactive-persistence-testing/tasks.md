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

- [x] T001 Crear la rama `feature/LAB-135-reactive-persistence-testing` desde `origin/main` en un worktree nuevo de `shoplab-service-template` (no tocar el checkout local si está en otra rama), ejecutar `./mvnw -B -ntp verify` sin cambios en `shoplab-service-template/pom.xml` y anotar pruebas y cobertura como línea base en `shoplab-helpdesk/specs/LAB-135-reactive-persistence-testing/validation.md`.
- [x] T002 Actualizar `shoplab-service-template/pom.xml`: añadir en ámbito `test` `org.springframework.boot:spring-boot-testcontainers`, `org.testcontainers:testcontainers-r2dbc` y `org.junit.platform:junit-platform-launcher` sin `<version>` (del BOM de Spring Boot; `junit-platform-launcher` es imprescindible para compilar T009), añadir `<blockhound.version>1.0.18.RELEASE</blockhound.version>` con `io.projectreactor.tools:blockhound` (`test`), y configurar `maven-surefire-plugin` con `<argLine>@{argLine} -XX:+AllowRedefinitionToAddDeleteMethods</argLine>` (preservando el agente de JaCoCo). Conservar la fijación `scram` 3.3 (LAB-134) y no subir ninguna versión ajena.

---

## Phase 2: `shoplab-service-template` — US1, base de integración con `@ServiceConnection` (P1) 🎯 MVP

**Goal**: una clase base reutilizable con `TestDatabase` (`pgvector/pgvector:0.8.7-pg16`) y `@ServiceConnection` para R2DBC y Flyway que conserva `search_path` (`template,public`), no expone ningún `DataSource` y no cierra el contenedor compartido al destruirse un contexto.

**Independent Test**: `./mvnw -B -ntp test` en verde con un único contenedor PostgreSQL por JVM, `SharedContainerSurvivalIntegrationTest` validando imagen y supervivencia tras `@DirtiesContext`, y `R2dbcPersistenceIntegrationTest` validando `search_path`, ausencia de `DataSource` y cotas del pool.

- [x] T003 [US1] Crear `shoplab-service-template/src/test/java/com/shoplab/template/support/TestDatabaseConfiguration.java` (`@TestConfiguration(proxyBeanMethods = false)`): declarar **únicamente** el bean `ConnectionFactoryOptionsBuilderCustomizer` que copie `R2dbcProperties.getProperties()` al `ConnectionFactoryOptions.Builder` para preservar `spring.r2dbc.properties.schema`. No declarar ningún bean `Startable` (ni siquiera con `destroyMethod = ""`, porque `TestcontainersLifecycleBeanPostProcessor` cerraría el contenedor al destruirse un contexto).
- [x] T004 [US1] Crear la clase base abstracta `shoplab-service-template/src/test/java/com/shoplab/template/support/ReactivePersistenceIntegrationTestBase.java` anotada con `@SpringBootTest` e `@Import(TestDatabaseConfiguration.class)` y con el campo estático `@ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class}) static final PostgreSQLContainer POSTGRES = TestDatabase.instance();`.
- [x] T005 [US1] Migrar las pruebas de integración estándar a `extends ReactivePersistenceIntegrationTestBase` eliminando su `@DynamicPropertySource` repetido: `shoplab-service-template/src/test/java/com/shoplab/template/ServiceSmokeTest.java`, `shoplab-service-template/src/test/java/com/shoplab/template/persistence/R2dbcPersistenceIntegrationTest.java`, `shoplab-service-template/src/test/java/com/shoplab/template/observability/DatabaseHealthAndMetricsTest.java` y `shoplab-service-template/src/test/java/com/shoplab/template/observability/DatabaseCorrelationTracingTest.java`. Conservar `TestDatabase.register` en `shoplab-service-template/src/test/java/com/shoplab/template/persistence/FlywayBeforePoolIntegrationTest.java` y `shoplab-service-template/src/test/java/com/shoplab/template/observability/DatabaseUnavailableReadinessTest.java` (sobrescriben URLs). Además crear `shoplab-service-template/src/test/java/com/shoplab/template/support/SharedContainerSurvivalIntegrationTest.java` (`extends ReactivePersistenceIntegrationTestBase`, `@TestMethodOrder(OrderAnnotation.class)`) que verifique: (a) US1-1: `TestDatabase.instance().getDockerImageName()` coincide con `pgvector/pgvector:0.8.7-pg16` **y** con la imagen `pgvector/pgvector` que declara `compose.yaml` de la plantilla (se lee el archivo, para detectar deriva respecto del compose en lugar de comparar dos literales; `infra/docker-compose.yml` de `shoplab-helpdesk` no es accesible desde la plantilla y lo cubre `validation.md`); (b) US1-3: `@Order(1)` con `@DirtiesContext(methodMode = MethodMode.AFTER_METHOD)` ejecuta una consulta y cierra el contexto, y `@Order(2)` comprueba en el contexto nuevo que `TestDatabase.instance().isRunning()` sigue siendo `true`, `getContainerId()` no cambió y una nueva consulta por `DatabaseClient` responde correctamente. Ejecutar `./mvnw -B -ntp test` y comprobar todo en verde.

**Checkpoint**: la clase base con `@ServiceConnection` funciona para toda la suite de integración existente y sobrevive al cierre de contextos.

---

## Phase 3: `shoplab-service-template` — US2, pruebas de adaptador con `StepVerifier` y rollback reactivo (P1)

**Goal**: demostrar con pruebas ejecutables en `src/test` el contrato de adaptadores R2DBC (`StepVerifier`: éxito, vacío, error tipado discriminado por `SQLState` sin `ResponseEntity`, cancelación a mitad de `Flux` con métricas de pool) y el rollback de una transacción reactiva multi-escritura con `TransactionalOperator`.

**Independent Test**: `./mvnw -B -ntp test -Dtest=ReactiveAdapterReferenceIntegrationTest,ReactiveTransactionRollbackIntegrationTest`.

- [x] T006 [US2] Crear el adaptador de referencia solo en pruebas `shoplab-service-template/src/test/java/com/shoplab/template/persistence/ReferenceServiceEntityAdapter.java` sobre `template.service_entity` (`V1__initial_schema.sql`), usando `DatabaseClient` y `TransactionalOperator`: métodos `insert(id, name, status)`, `findById(id)`, `findByStatus(status)`, `deleteByPrefix(prefix)`, `executeTechnicalFailureProbe()` (ejecuta `SELECT 1 FROM missing_relation` pasando por el traductor central de errores para probar fallos SQL técnicos) e `insertAllAtomically(List<ServiceEntityRow> rows, Supplier<Mono<Void>> afterFirstWrite)` (envuelve **toda** la cadena en un único `TransactionalOperator.transactional(...)`: primer `INSERT`, `afterFirstWrite` —solo después de completarse esa primera escritura— y el resto de los `INSERT`; la traducción de errores va fuera de la transacción, para que el rollback ocurra antes de traducir). El `INSERT` con `name = null` enlaza con `bindNull("name", String.class)`, porque `bind` con `null` lanza `IllegalArgumentException` síncrono antes de llegar a la base. Traducir errores mediante un único `translateError`: **solo** `DuplicateKeyException` o un `R2dbcException` con `SQLState` `"23505"` en la cadena de causas -> `BusinessException(ResponseCodeEnum.DUPLICATE_ENTITY, cause)`; cualquier otra `DataIntegrityViolationException` (p. ej. `NOT NULL`, `23502`), `DataAccessException` o `R2dbcException` -> `TechnicalException(ResponseCodeEnum.DATABASE_ERROR, cause)`. No importar ni devolver `ResponseEntity` ni añadir código ficticio en `shoplab-service-template/src/main/`.
- [x] T007 [P] [US2] Crear `shoplab-service-template/src/test/java/com/shoplab/template/persistence/ReactiveAdapterReferenceIntegrationTest.java` (`extends ReactivePersistenceIntegrationTestBase`, aislando cada prueba con `status` y prefijos de `id` propios, sin `.block()` en las cadenas probadas y usando plazos explícitos `verify(Duration.ofSeconds(10))`) que verifique con `StepVerifier`: (a) inserción y lectura con éxito (`Mono` y `Flux`); (b) búsqueda inexistente y listado vacío completan sin emitir ni fallar; (c) discriminación de errores: clave duplicada (`SQLState 23505`) -> `BusinessException` (`TMPL_DB_00002`), violación `NOT NULL` (`insert` con `name = null`, `SQLState 23502`) -> `TechnicalException` (`TMPL_DB_00001`, demostrando que no se clasifica como `DUPLICATE_ENTITY`), y fallo SQL técnico (`executeTechnicalFailureProbe()`) -> `TechnicalException` (`TMPL_DB_00001`), verificando además por reflexión que ningún método de `ReferenceServiceEntityAdapter` devuelve `ResponseEntity`; y (d) cancelación a mitad de un `Flux`: suscripción con `doOnCancel`/`doOnComplete` sobre al menos 5 filas, `expectNextCount(2).thenCancel().verify(Duration.ofSeconds(10))` confirmando `doOnCancel == true` y `doOnComplete == false`, repetida 15 veces (por encima de `max-size = 10`), comprobando con Awaitility que la métrica Micrometer `r2dbc.pool.acquired` vuelve a `0` y que una consulta posterior completa.
- [x] T008 [P] [US2] Crear `shoplab-service-template/src/test/java/com/shoplab/template/persistence/ReactiveTransactionRollbackIntegrationTest.java` (`extends ReactivePersistenceIntegrationTestBase`, aislando filas con prefijo/`status` únicos y usando `verify(Duration.ofSeconds(10))`) que verifique con `StepVerifier` sobre `TransactionalOperator`: (a) fallo inyectado vía `afterFirstWrite` tras confirmar que el primer `INSERT` realmente se ejecutó dentro de la transacción (lectura visible dentro del propio `afterFirstWrite` o contador atómico incrementado tras completar la primera escritura): el error se propaga y una consulta posterior devuelve vacío (rollback verificado); (b) fallo por clave duplicada en la segunda escritura: propaga `BusinessException` (`TMPL_DB_00002`) y una consulta posterior confirma que la primera escritura tampoco quedó persistida; y (c) confirmación (commit) cuando todas las escrituras completan con éxito.

---

## Phase 4: `shoplab-service-template` — US3, BlockHound activo sin excepciones JDBC (P1)

**Goal**: vigilar toda la suite con BlockHound sin permisos para JDBC ni comodines y demostrar con una prueba negativa que una llamada JDBC en un hilo no bloqueante hace fallar la suite.

**Independent Test**: `./mvnw -B -ntp test -Dtest=BlockHoundJdbcDetectionTest` y `./mvnw -B -ntp test` completo en verde con BlockHound instalado.

- [x] T009 [P] [US3] Crear `shoplab-service-template/src/test/java/com/shoplab/template/blockhound/TemplateBlockHoundIntegration.java` (implementando `BlockHoundIntegration` con cero excepciones JDBC y cero comodines), `shoplab-service-template/src/test/java/com/shoplab/template/blockhound/BlockHoundSessionListener.java` (instalando BlockHound una vez en `launcherSessionOpened`) y `shoplab-service-template/src/test/resources/META-INF/services/org.junit.platform.launcher.LauncherSessionListener`.
- [x] T010 [US3] Crear `shoplab-service-template/src/test/java/com/shoplab/template/blockhound/BlockHoundJdbcDetectionTest.java` (`extends ReactivePersistenceIntegrationTestBase`): (a) US3-2: prueba unitaria que invoca `new TemplateBlockHoundIntegration().applyTo(mockBuilder)` y verifica `verifyNoInteractions(mockBuilder)` (cero permisos JDBC y cero comodines); (b) prueba negativa que ejecuta una llamada JDBC real (`DriverManager.getConnection(...)` contra `TestDatabase.instance()`) en un hilo no bloqueante (`Schedulers.parallel()`) y verifica con `StepVerifier` (`verify(Duration.ofSeconds(10))`) que falla con `BlockingOperationError` en la cadena de causas; (c) prueba positiva que ejecuta una consulta R2DBC con `DatabaseClient` y completa sin errores de bloqueo. Ejecutar `./mvnw -B -ntp test` completo y comprobar que toda la suite pasa bajo BlockHound sin añadir ninguna excepción JDBC.

---

## Phase 5: `shoplab-service-template` — US4, regla ArchUnit contra JDBC y `BlockingCalls` fuera de Flyway (P2)

**Goal**: regla ArchUnit reutilizable (con `allowEmptyShould(true)`) que prohíbe `java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient` y `BlockingCalls` (dependencia y existencia) fuera de Flyway, activa sin excepciones transitorias en la plantilla y parametrizable para servicios en migración (`..jdbc..`, `..blocking..` y `DatabaseConfig`).

**Independent Test**: `./mvnw -B -ntp test -Dtest=ReactivePersistenceArchitectureTest`.

- [x] T011 [P] [US4] Crear `shoplab-service-template/src/test/java/com/shoplab/template/architecture/ReactivePersistenceArchitectureRules.java` con `noJdbcOutsideFlyway()` y `noJdbcOutsideFlyway(List<String> transitionalPackages, List<String> transitionalClassSimpleNames)` compuestas con `CompositeArchRule` y `.allowEmptyShould(true)`: (1) prohíbe en clases de producción cualquier dependencia a `java.sql..`, `javax.sql..`, `org.springframework.jdbc..` (`JdbcTemplate`, `JdbcClient`, etc.) y cualquier clase con nombre simple `BlockingCalls`, excluyendo únicamente `..flyway..`, `ModuleSchemaMigrator` y las exclusiones transitorias (paquetes y nombres de clase concretos como `DatabaseConfig`); (2) prohíbe la existencia de cualquier clase con nombre simple `BlockingCalls` fuera de las exclusiones transitorias.
- [x] T012 [P] [US4] Crear los fixtures de autoverificación bajo `shoplab-service-template/src/test/java/com/shoplab/template/architecture/violations/`: `BlockingCalls.java`, `UsesJavaSql.java`, `UsesJavaxSql.java`, `UsesJdbcTemplate.java`, `UsesJdbcClient.java`, `UsesBlockingCalls.java`, `ModuleSchemaMigrator.java`, `flyway/AllowedFlywayConfig.java`, `transitional/LegacyJdbcAdapter.java` y `transitional/DatabaseConfig.java`, usando cada tipo realmente en el cuerpo de los métodos. El cumplimiento de Checkstyle y PMD sobre estos fixtures se verifica efectivamente en la implementación (T015).
- [x] T013 [US4] Crear `shoplab-service-template/src/test/java/com/shoplab/template/architecture/ReactivePersistenceArchitectureTest.java` que verifique: (a) el código de producción (`ImportOption.Predefined.DO_NOT_INCLUDE_TESTS`) satisface `noJdbcOutsideFlyway()` sin exclusiones transitorias; (b) prueba parametrizada que confirma `AssertionError` para los seis casos prohibidos (`UsesJavaSql`, `UsesJavaxSql`, `UsesJdbcTemplate`, `UsesJdbcClient`, `UsesBlockingCalls` y la existencia aislada de `BlockingCalls`); (c) `flyway/AllowedFlywayConfig` y `ModuleSchemaMigrator` pasan `noJdbcOutsideFlyway()` (con `.allowEmptyShould(true)`), acompañados del control negativo equivalente (`UsesJavaxSql` usando el mismo `javax.sql.DataSource` fuera de Flyway falla); (d) `transitional/LegacyJdbcAdapter` y `transitional/DatabaseConfig` pasan con `noJdbcOutsideFlyway(List.of("..transitional.."), List.of("DatabaseConfig"))` y fallan bajo `noJdbcOutsideFlyway()` sin exclusiones transitorias; y (e) la exclusión por nombre y la exclusión por paquete son independientes: con `noJdbcOutsideFlyway(List.of(), List.of("DatabaseConfig"))` pasa `DatabaseConfig` y falla `LegacyJdbcAdapter` (que solo está en un paquete), con `noJdbcOutsideFlyway(List.of(), List.of())` fallan ambas, y con `noJdbcOutsideFlyway(List.of("..transitional.."), List.of())` pasa `LegacyJdbcAdapter`.

---

## Phase 6: `shoplab-service-template` — documentación y verificación final

- [x] T014 [P] Actualizar `shoplab-service-template/README.md`: documentar `ReactivePersistenceIntegrationTestBase` (campo estático `@ServiceConnection` para R2DBC y Flyway), los patrones de referencia (`StepVerifier` con discriminación de `SQLState` y rollback con `TransactionalOperator`), BlockHound activo sin excepciones JDBC y cómo activar `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(...)` durante la convivencia (subpaquete `..jdbc..`, `..blocking..` y `DatabaseConfig`) y tras retirar JDBC.
- [x] T015 Ejecutar en `shoplab-service-template`: `./mvnw -B -ntp verify` (confirmar pruebas en verde con Docker, BlockHound, ArchUnit, JaCoCo >= 80 %, y Checkstyle + PMD sin violaciones incluyendo todos los fixtures de `violations/`), `./mvnw -B -ntp dependency:tree -Dincludes='org.springframework.boot:spring-boot-testcontainers,org.testcontainers:testcontainers-r2dbc,org.junit.platform:junit-platform-launcher,io.projectreactor.tools:blockhound,com.ongres.scram:*'` (confirmar versiones del BOM y `scram` 3.3) y `git status`; anotar salidas y métricas en `shoplab-helpdesk/specs/LAB-135-reactive-persistence-testing/validation.md`.

---

## Phase 7: `shoplab-helpdesk` — documentación, evidencia y cierre

- [x] T016 En `shoplab-helpdesk`: una vez fusionado el PR previo de esta spec, recrear la rama de implementación desde `origin/main` (o continuar en la rama si sigue abierta) y actualizar `shoplab-helpdesk/docs/fases/F5-creacion-de-servicios-desde-plantilla.md` (sección de verificación local y pruebas de arquitectura) documentando `ReactivePersistenceIntegrationTestBase` con `@ServiceConnection`, las pruebas `StepVerifier` y rollback reactivo, BlockHound sin excepciones JDBC, la regla ArchUnit de persistencia reactiva (incluyendo la convención `..jdbc..` + `DatabaseConfig` en convivencia) y la nota de `scram` 3.3 para servicios que añadan `r2dbc-postgresql`.
- [x] T017 Completar `shoplab-helpdesk/specs/LAB-135-reactive-persistence-testing/validation.md` trazando cada criterio de aceptación de LAB-135 a su prueba/verificación (incluyendo US1-1, US1-3 y US3-2), confirmar que no hay cambios en `shoplab-eval-service`, `shoplab-catalog-service`, `shoplab-chat-service`, `shoplab-retrieval-service`, `shoplab-infra` ni `shoplab-contracts`, verificar `make up` funcionando en `shoplab-helpdesk` (sin pasadas extra) y marcar estas tareas.
- [x] T018 Con permiso del usuario, abrir los PR en orden `1) shoplab-service-template → 2) shoplab-helpdesk`, usando `test(persistence): [LAB-135] ...` en la plantilla (tipo `test` en lugar de `feat` para no disparar una release por un cambio solo de pruebas, según `CLAUDE.md` 5.2) y `docs(testing): [LAB-135] ...` en `shoplab-helpdesk` (Conventional Commits en inglés).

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
