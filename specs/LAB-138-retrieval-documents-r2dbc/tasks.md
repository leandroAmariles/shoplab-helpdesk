# Tasks: Migración a R2DBC de documentos, indexado, arriendo y sincronización de catálogo en `retrieval-service`

**Input**: Design documents from `/specs/LAB-138-retrieval-documents-r2dbc/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/persistence-contract.md](contracts/persistence-contract.md), [quickstart.md](quickstart.md)

**Tests**: obligatorias (principio IV de la constitución). Cada criterio de aceptación de LAB-138 se respalda con
pruebas automatizadas (`StepVerifier`, Testcontainers `pgvector/pgvector:0.8.7-pg16`, BlockHound y ArchUnit) en
`shoplab-retrieval-service`.

**Organization**: agrupadas por repositorio, en orden de merge. La etiqueta `[US#]` traza cada tarea a la historia de
usuario correspondiente en `spec.md`. Cada ruta empieza por el nombre del repositorio (`shoplab-infra`,
`shoplab-retrieval-service`, `shoplab-helpdesk`, carpetas hermanas en `C:\Users\Leandro\IdeaProjects\<repo>`).

**Sin `requests.http`**: ninguna tarea añade ni modifica endpoints HTTP.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede ejecutarse en paralelo (archivos distintos, sin dependencias pendientes).

**Orden de merge**: `1) shoplab-infra` → `2) shoplab-retrieval-service` → `3) shoplab-helpdesk` (tras fusionar el PR
previo de esta spec).

---

## Phase 1: `shoplab-infra` — fijar `jdbc` en `dev` antes de la release (ADR-0041)

**Goal**: asegurar que el despliegue automático de la futura release de `shoplab-retrieval-service` (cuyo valor por
defecto pasa a `r2dbc`) mantenga `dev` en `jdbc` hasta completar LAB-139 y el orden de activación
`eval → catalog → chat → retrieval`.

**Independent Test**: `kubectl kustomize shoplab-infra/apps/retrieval-service/overlays/dev` muestra tanto
`R2DBC_URL=r2dbc:postgresql://postgres:5432/retrieval` como `SHOPLAB_PERSISTENCE_MODE=jdbc`.

- [ ] T001 [US5] Crear la rama `chore/LAB-138-retrieval-persistence-mode-jdbc` desde `origin/main` en un worktree nuevo de `shoplab-infra` (sin modificar el checkout local si está en otra rama), añadir `- SHOPLAB_PERSISTENCE_MODE=jdbc` en `shoplab-infra/apps/retrieval-service/base/kustomization.yaml` (junto a `R2DBC_URL` existente) con comentario referenciando ADR-0041 y LAB-138, validar con `kubectl kustomize shoplab-infra/apps/retrieval-service/overlays/dev`, abrir PR `chore(retrieval): [LAB-138] pin retrieval-service to jdbc mode in dev before r2dbc release` y fusionarlo **antes** de publicar la release de `shoplab-retrieval-service`.

---

## Phase 2: `shoplab-retrieval-service` — línea base, dependencias y configuración dual (`jdbc|r2dbc`)

**Goal**: preparar el proyecto con dependencias R2DBC + `scram` 3.3, configuración `spring.r2dbc.*`, convivencia dual de
`DataSource` (Flyway + JDBC) y `ConnectionFactory` (R2DBC), base de pruebas `@ServiceConnection` (LAB-135) y aislamiento
del código JDBC en `..persistence.jdbc..` separando los puertos de búsqueda de LAB-139.

**Independent Test**: `./mvnw -B -ntp verify` pasa íntegramente en verde antes de introducir los adaptadores R2DBC, con
`shoplab.persistence.mode=jdbc` y con las dependencias del BOM verificadas.

- [ ] T002 Crear la rama `feature/LAB-138-retrieval-documents-r2dbc` desde `origin/main` en un worktree nuevo de `shoplab-retrieval-service`, ejecutar `./mvnw -B -ntp verify` sin cambios en `shoplab-retrieval-service/pom.xml` y anotar el número de pruebas y cobertura JaCoCo como línea base en `shoplab-helpdesk/specs/LAB-138-retrieval-documents-r2dbc/validation.md`.
- [ ] T003 [US5] Actualizar `shoplab-retrieval-service/pom.xml`: añadir en `<properties>` `<scram.version>3.3</scram.version>` y en `<dependencyManagement>` `com.ongres.scram:scram-client` y `com.ongres.scram:scram-common` en `${scram.version}` (CVE-2026-53712, LAB-134); añadir en producción (versiones del BOM 4.1.2, sin `<version>`) `org.springframework.boot:spring-boot-starter-data-r2dbc`, `org.postgresql:r2dbc-postgresql` (alcance `compile`), `io.r2dbc:r2dbc-pool`, `io.r2dbc:r2dbc-proxy` y `org.springframework.boot:spring-boot-starter-opentelemetry`; añadir en ámbito `test` `org.springframework.boot:spring-boot-testcontainers`, `org.testcontainers:testcontainers-r2dbc` e `io.opentelemetry:opentelemetry-sdk-testing`. No subir versiones ajenas.
- [ ] T004 [US5] Actualizar `shoplab-retrieval-service/src/main/resources/application.yml` y `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/shared/config/DatabaseConfig.java`: añadir en `application.yml` la sección `spring.r2dbc.*` (`url: ${R2DBC_URL:r2dbc:postgresql://localhost:5432/retrieval}`, `username`, `password`, `properties.schema: retrieval,public`, pool `initial-size: 2`, `max-size: 10`, `max-idle-time: 10m`, `max-acquire-time: 5s`, `validation-query: SELECT 1`), `shoplab.persistence.mode: ${SHOPLAB_PERSISTENCE_MODE:r2dbc}`, `management.otlp.metrics.export.enabled: false` (sin declarar endpoint OTLP) y `management.endpoint.health.group.readiness.include: readinessState,r2dbc,db`; y en `DatabaseConfig` declarar explícitamente `DataSource` (`HikariDataSource` usando `JdbcConnectionDetails` con respaldo en `DataSourceProperties`), `JdbcTemplate`, `DataSourceTransactionManager`, `TransactionTemplate` y `ModuleSchemaMigrator` (`@Bean(initMethod = "migrate")`), manteniendo `R2dbcTransactionManager` y `TransactionalOperator` autoconfigurados sin ambigüedad.
- [ ] T005 [US5] Separar los puertos de búsqueda (frontera LAB-138 / LAB-139) en `shoplab-retrieval-service`: crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/application/port/out/KnowledgeVectorSearchPort.java` (`search(...)`, `hasChunksFromOtherModels`) y `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/application/port/out/ProductVectorSearchPort.java` (`searchProducts(...)`); retirar esos métodos de búsqueda de `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/application/port/out/EmbeddingStorePort.java` y `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/application/port/out/CatalogChunkStorePort.java`; actualizar `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/application/usecase/SearchChunksUseCase.java`, `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/application/usecase/SearchProductsUseCase.java` y sus pruebas unitarias (`shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/application/usecase/SearchChunksUseCaseTests.java`, `SearchHybridUseCaseTests.java`, `SearchProductsUseCaseTests.java`).
- [ ] T006 [US5] Aislar el código JDBC heredado y de búsqueda en `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/`: mover `JdbcKnowledgeBaseAdapter.java`, `JdbcDocumentCatalogAdapter.java`, `JdbcEmbeddingStoreAdapter.java` (solo indexado), `JdbcIndexingLockAdapter.java`, `JdbcCatalogChunkStoreAdapter.java` (solo escritura/sync), `JdbcLexicalSearchAdapter.java`, `ChunkFilterSql.java` y `VectorLiteral.java`; extraer `JdbcKnowledgeVectorSearchAdapter.java` (`KnowledgeVectorSearchPort`) y `JdbcProductVectorSearchAdapter.java` (`ProductVectorSearchPort`) como beans siempre activos hasta LAB-139; anotar los 5 adaptadores JDBC de escritura/indexado/arriendo con `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")`; y mover/ajustar sus pruebas existentes bajo `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/` (fijando `shoplab.persistence.mode=jdbc` en las pruebas directas de adaptadores JDBC).
- [ ] T007 [US5] Adoptar la base de pruebas reactivas y BlockHound de LAB-135 en `shoplab-retrieval-service`: crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/support/TestDatabaseConfiguration.java` (`ConnectionFactoryOptionsBuilderCustomizer` preservando `spring.r2dbc.properties.schema`), `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/support/ReactivePersistenceIntegrationTestBase.java` (`@SpringBootTest`, `@Import(TestDatabaseConfiguration.class)`, campo estático `@ServiceConnection(type = {R2dbcConnectionDetails.class, JdbcConnectionDetails.class})`), ampliar `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/support/SharedPostgres.java` con `spring.r2dbc.*` en `Initializer`, y añadir el permiso exacto `sun.security.provider.NativePRNG$RandomIO#implNextBytes` (SCRAM en Linux, LAB-135) en `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/blockhound/HelpdeskBlockHoundIntegration.java` sin añadir permisos JDBC ni comodines.
- [ ] T008 [P] [US1] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcPersistenceErrors.java` para centralizar la traducción de `DataAccessException`, `R2dbcException` y `TransactionException` a `TechnicalException(ResponseCodeEnum.DATABASE_UNAVAILABLE, cause)` (sin importar ni construir `ResponseEntity`).

**Checkpoint**: base R2DBC + JDBC coexistiendo, puertos separados limpiamente respecto a LAB-139 y pruebas existentes compilando y pasando.

---

## Phase 3: `shoplab-retrieval-service` — US1 y US2, adaptadores R2DBC de `document` y `chunk` (texto y vectores por lotes) (P1) 🎯 MVP

**Goal**: migrar a R2DBC el registro de documentos (`KnowledgeBasePort`), el listado (`DocumentCatalogPort`) y el
indexado de embeddings con guardado atómico por documento de ADR-0017 y lotes `Statement.add()`/`Vector` (`EmbeddingStorePort`),
demostrando que 500 chunks tardan igual o menos que con JDBC.

**Independent Test**: `./mvnw -B -ntp test -Dtest=R2dbcKnowledgeBaseAdapterIntegrationTests,R2dbcDocumentCatalogAdapterIntegrationTests,R2dbcEmbeddingStoreAdapterIntegrationTests,BatchVectorWriteComparisonIntegrationTests,FlywayBeforePoolIntegrationTests`.

- [ ] T009 [P] [US1] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcKnowledgeBaseAdapter.java` (`@Component`, `@DependsOn("moduleSchemaMigrator")`, `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`): implementar `KnowledgeBasePort.replaceDocument(ParsedDocument)` en una transacción `TransactionalOperator` haciendo upsert con `RETURNING id, (xmax = 0) AS inserted` (restableciendo `PENDING`, `index_error = NULL`, `indexed_at = NULL`, `updated_at = now()`), borrado de chunks previos e inserción de chunks en sublotes `<= 500` con `DatabaseClient.inConnection` + `Statement.bind(...)` + `Statement.add()` (llamando `add()` solo entre filas `i > 0`), preservando `topic`, `type` y metadatos `jsonb`.
- [ ] T010 [P] [US1] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcDocumentCatalogAdapter.java` (`@Component`, `@DependsOn("moduleSchemaMigrator")`, `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`): implementar `DocumentCatalogPort.listDocuments()` devolviendo `Flux<DocumentSummary>` sobre `retrieval.document` (`source_type = 'KNOWLEDGE'`) y `retrieval.chunk`, con `chunk_count`, `index_status`, `index_error`, `updated_at`, `indexed_at` y orden `updated_at DESC, id`.
- [ ] T011 [US1] [US2] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcEmbeddingStoreAdapter.java` (`@Component`, `@DependsOn("moduleSchemaMigrator")`, `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`): implementar `EmbeddingStorePort` (`findDocuments`, `saveEmbeddings`, `markFailed`) manteniendo ADR-0017: validar dimensión `1024` (`EMBEDDING_DIMENSION_MISMATCH`) antes de abrir transacción; en transacción corta `TransactionalOperator` bloquear `retrieval.document` con `FOR UPDATE`, comprobar `updated_at == document.version()`, actualizar `retrieval.chunk` en sublotes `<= 500` con `Statement.bind(0, Vector.of(vector.vector()))` (`FORMAT_BINARY`, sin `::public.vector`) + `Statement.add()`, comprobar que cada `rowsUpdated > 0` y marcar `INDEXED` (si cambió `updated_at` o alguna fila devolvió `0`, `status.setRollbackOnly()` y devolver `false`); implementar `markFailed` con `WHERE id = $2 AND updated_at = $3` sin tocar vectores previos.
- [ ] T012 [P] [US1] Crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcKnowledgeBaseAdapterIntegrationTests.java` y `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcDocumentCatalogAdapterIntegrationTests.java` (`extends ReactivePersistenceIntegrationTestBase`, `StepVerifier` con `verify(Duration)`): verificar ingesta, reingesta (`replaced = true`, vuelta a `PENDING`, cambio de `updated_at`), documento con `> 500` chunks (p. ej. 620 -> 2 sublotes `500 + 120`), rollback ante fallo en la transacción, listado con orden estable `updated_at DESC, id`, exclusión de `catalog:olist`, cancelación de `Flux` comprobando `r2dbc.pool.acquired == 0`, y traducción de errores a `TechnicalException(DATABASE_UNAVAILABLE)` sin `ResponseEntity`.
- [ ] T013 [P] [US1] [US2] Crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcEmbeddingStoreAdapterIntegrationTests.java` (`extends ReactivePersistenceIntegrationTestBase`, `StepVerifier` con `verify(Duration)`): verificar `findDocuments` para los cuatro `IndexScope` (`PENDING`, `RETRY`, `OTHER_MODEL`, `ALL`), guardado atómico de ADR-0017 con vectores binarios `Vector` verificados bit a bit (incluyendo `> 500` chunks), descarte y rollback cuando el documento se reingiere entre lectura y guardado (`updated_at` distinto o chunks borrados), `markFailed` respetando `updated_at` sin alterar vectores previos, y rechazo de vector nulo o de 1 023 dimensiones con `EMBEDDING_DIMENSION_MISMATCH`.
- [ ] T014 [US2] Crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/BatchVectorWriteComparisonIntegrationTests.java` (`extends ReactivePersistenceIntegrationTestBase`) y `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/FlywayBeforePoolIntegrationTests.java`: en la primera, comparar un lote de 500 chunks de 1 024 dimensiones entre `R2dbcEmbeddingStoreAdapter` (`Statement.add()` + `Vector.of`) y `JdbcEmbeddingStoreAdapter` (`batchUpdate` + `VectorLiteral`) con calentamiento previo y 5 mediciones intercaladas, verificando integridad bit a bit de los 500 vectores y mediana R2DBC `<=` JDBC; en la segunda, verificar que sobre una base vacía sin extensión `vector` `ModuleSchemaMigrator` corre antes de la primera conexión del pool R2DBC (`initial-size: 2`) y permite escribir y leer un `Vector`.

**Checkpoint**: ingesta, listado e indexado de conocimiento corren al 100 % en R2DBC cumpliendo ADR-0017 y la paridad del lote de 500 chunks.

---

## Phase 4: `shoplab-retrieval-service` — US3, arriendo reactivo de `indexing_lock` y concurrencia (P1)

**Goal**: migrar `IndexingLockPort` a R2DBC usando el reloj de PostgreSQL (ADR-0033), liberar arriendos en parada
ordenada sin `.block()` y demostrar con dos suscriptores concurrentes que dos instancias nunca indexan a la vez.

**Independent Test**: `./mvnw -B -ntp test -Dtest=R2dbcIndexingLockAdapterIntegrationTests`.

- [ ] T015 [US3] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcIndexingLockAdapter.java` (`@Component`, `@DependsOn("moduleSchemaMigrator")`, `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`, `implements IndexingLockPort, SmartLifecycle`): implementar `tryAcquire`, `renew`, `release` e `isHeld` con SQL sobre `retrieval.indexing_lock` calculando `locked_until` con `now() + make_interval(secs => $...)` (90 s por defecto) y liberar los arriendos retenidos en `SmartLifecycle.stop(Runnable)` con fase alta (`Integer.MAX_VALUE - 100`), plazo acotado (`5s`), `onErrorResume` y **cero `.block()`**.
- [ ] T016 [US3] Crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcIndexingLockAdapterIntegrationTests.java` (`extends ReactivePersistenceIntegrationTestBase`, `StepVerifier` con `verify(Duration)`): verificar adquisición exclusiva, renovación por titular y rechazo a titular ajeno, caducidad por reloj de PostgreSQL (arriendo de TTL corto en instancia dedicada del adaptador), `isHeld`, liberación en `stop(Runnable)` sin bloquear, y **dos pruebas de concurrencia real**: (a) dos suscriptores concurrentes llamando a `tryAcquire` en paralelo (exactamente 1 adquiere); y (b) dos suscriptores concurrentes ejecutando `DocumentEmbedder.run(IndexScope.PENDING)` en paralelo sobre la misma base PostgreSQL con un `EmbeddingPort` instrumentado (`AtomicInteger maxConcurrent`), verificando que `maxConcurrent == 1`, nunca indexan a la vez y se renueva el arriendo antes de cada lote.

**Checkpoint**: exclusión mutua reactiva verificada con concurrencia real y parada ordenada sin `.block()`.

---

## Phase 5: `shoplab-retrieval-service` — US4, sincronización de catálogo (`catalog_sync_run` y `Flux` con contrapresión) (P1)

**Goal**: migrar `CatalogChunkStorePort` (escritura de chunks de producto y tabla `catalog_sync_run`) a R2DBC y
refactorizar `SyncCatalogUseCase` de recursión de `Mono` a `Flux` paginado con contrapresión página a página.

**Independent Test**: `./mvnw -B -ntp test -Dtest=R2dbcCatalogChunkStoreAdapterIntegrationTests,SyncCatalogUseCaseTests`.

- [ ] T017 [P] [US4] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcCatalogChunkStoreAdapter.java` (`@Component`, `@DependsOn("moduleSchemaMigrator")`, `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`): implementar `CatalogChunkStorePort` con R2DBC (`findCatalogDocumentId`, `findExistingHashes` usando `external_id = ANY($1)` con `String[]` y retorno inmediato `Map.of()` si está vacío, `touchSyncRunId` con `ANY($2)`, `upsertProductChunks` en transacción `TransactionalOperator` con validación de dimensión 1 024 y sublotes `<= 200` vía `Statement.add()` + `Vector.of(...)` + `CAST($5 AS jsonb)`, `deleteStaleProducts`, `createSyncRun` usando `bindNull` cuando `maxProducts == null`, `updateSyncProgress`, `completeSyncRun`, `failSyncRun` usando `bindNull` en nulos, `findLatestSyncRun` y `reconcileOrphanRunningRuns`).
- [ ] T018 [US4] Refactorizar `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/application/usecase/SyncCatalogUseCase.java`: sustituir la recursión `processPage -> processFetchedPage -> processPage(page + 1)` por un `Flux` paginado dirigido por demanda (`prefetch = 1` / `concatMap(..., 1)`) que solo llama a `catalogClient.fetchPage(page + 1, pageSize)` tras completar el cálculo de hashes, embeddings, `upsertProductChunks` y `updateSyncProgress` de la página `page`; renovar el arriendo `catalog_sync` antes de cada página y antes de cada lote de embeddings en `embedAndSaveBatches` (deteniendo el flujo si `renew` devuelve `false`); conservar `maxProducts`, `force`, `deleteStaleProducts` solo en corridas completas sin fallos, `finalizeFailure`, métricas y propagación de contexto Reactor sin retener un hilo `boundedElastic` durante toda la sincronización.
- [ ] T019 [P] [US4] Crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcCatalogChunkStoreAdapterIntegrationTests.java` (`extends ReactivePersistenceIntegrationTestBase`, `StepVerifier` con `verify(Duration)`): verificar ciclo completo de `catalog_sync_run` (`createSyncRun` con y sin `maxProducts`, `updateSyncProgress`, `completeSyncRun`, `failSyncRun` con nulos y textos, `findLatestSyncRun`, `reconcileOrphanRunningRuns`), `findExistingHashes` y `touchSyncRunId` (lista vacía y múltiples IDs), `upsertProductChunks` con `> 200` productos (p. ej. 260 -> sublotes `200 + 60`) verificando vectores, `jsonb` y triggers `V8` en `chunk_lexical`, `deleteStaleProducts` y validación de dimensión 1 024.
- [ ] T020 [P] [US4] Ampliar `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/application/usecase/SyncCatalogUseCaseTests.java`: añadir prueba explícita de contrapresión con un `CatalogClientPort` instrumentado sobre varias páginas (p. ej. 5 páginas) que comprueba con `AtomicInteger` que `fetchPage(N + 1)` nunca se invoca hasta que `upsertProductChunks` y `updateSyncProgress` de la página `N` han terminado (`inFlightPages <= 1`), prueba de renovación de arriendo antes de cada lote de embeddings y detención al devolver `false`, y prueba de corte temprano con `maxProducts` y ante fallo de página intermedia.

**Checkpoint**: sincronización del catálogo en R2DBC con `Flux` y contrapresión verificada página a página.

---

## Phase 6: `shoplab-retrieval-service` — US5, contratos, vuelta atrás `jdbc`, BlockHound, ArchUnit y verificación final (P1)

**Goal**: validar compatibilidad total de endpoints `/api/documents` y LAB-25, vuelta atrás con
`shoplab.persistence.mode=jdbc`, BlockHound sin permisos JDBC, regla ArchUnit transitoria y puerta de calidad completa.

**Independent Test**: `./mvnw -B -ntp verify` en `shoplab-retrieval-service` en verde (pruebas, BlockHound, ArchUnit,
JaCoCo `>= 80 %`, Checkstyle y PMD).

- [ ] T021 [P] [US5] Adoptar `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/architecture/ReactivePersistenceArchitectureRules.java` (copiada de `shoplab-service-template` tras LAB-135) y activarla en `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/ArchitectureTests.java` mediante `noJdbcOutsideFlyway(List.of("..infrastructure.out.persistence.jdbc..", "..shared.infrastructure.out.blocking.."), List.of("DatabaseConfig", "SpringAiEmbeddingAdapter"))`, documentando en comentario el límite con LAB-139 (cuándo se retiran las exclusiones transitorias).
- [ ] T022 [P] [US5] Actualizar `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/blockhound/BlockHoundDetectionTests.java`: añadir prueba unitaria sobre `HelpdeskBlockHoundIntegration` verificando cero permisos JDBC y cero comodines (solo los tres permisos exactos documentados), prueba negativa ejecutando JDBC real (`DriverManager.getConnection(...)` contra `SharedPostgres.instance()`) en `Schedulers.parallel()` esperando `BlockingOperationError`, y prueba positiva ejecutando una consulta R2DBC con `DatabaseClient` bajo BlockHound.
- [ ] T023 [P] [US5] Crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/PersistenceModeRollbackIntegrationTests.java`: (a) un contexto con `shoplab.persistence.mode=jdbc` verificando que se activan los 5 beans `Jdbc*` en `..persistence.jdbc..` y se ejecuta un ciclo de ingesta/listado/indexado/arriendo/catálogo sin cambios de esquema; y (b) en el contexto por defecto (`r2dbc`), comprobar que `/actuator/health/readiness` reporta `r2dbc` `UP`, que los 5 beans activos son `R2dbc*` y que `DocumentControllerTests` y los contratos de `RetrievalContractBase` pasan sin cambios.
- [ ] T024 [US5] Ejecutar en `shoplab-retrieval-service`: `./mvnw -B -ntp verify` (confirmar todas las pruebas en verde con Docker, BlockHound, ArchUnit, JaCoCo `>= 80 %`, Checkstyle y PMD sin violaciones), `./mvnw -B -ntp dependency:tree -Dincludes='org.springframework.boot:spring-boot-starter-data-r2dbc,org.postgresql:r2dbc-postgresql,io.r2dbc:r2dbc-pool,io.r2dbc:r2dbc-proxy,org.springframework.boot:spring-boot-starter-opentelemetry,com.ongres.scram:*'` (confirmar `scram` 3.3 y BOM 4.1.2) y `git status`; anotar salidas, cobertura y mediciones del lote de 500 chunks en `shoplab-helpdesk/specs/LAB-138-retrieval-documents-r2dbc/validation.md`. Abrir PR `feat(persistence): [LAB-138] migrate document, chunk, lock and catalog sync adapters to r2dbc` en `shoplab-retrieval-service` (solo tras fusionar T001 en `shoplab-infra`).

---

## Phase 7: `shoplab-helpdesk` — `docker compose` local, validación y cierre

**Goal**: habilitar `R2DBC_URL` en el compose local para `retrieval-service`, comprobar `make up` con Ollama y `bge-m3`
y cerrar la evidencia de LAB-138.

**Independent Test**: `make up` en `shoplab-helpdesk` levanta el entorno sano y `retrieval-service` en modo `r2dbc`
permite subir, indexar con `bge-m3` y listar documentos sin cambios en la pantalla LAB-25.

- [ ] T025 [US5] En `shoplab-helpdesk` (una vez fusionado el PR de esta spec y tras T024): actualizar `shoplab-helpdesk/infra/docker-compose.yml` añadiendo `R2DBC_URL: r2dbc:postgresql://postgres:5432/retrieval` (y `SHOPLAB_PERSISTENCE_MODE: ${SHOPLAB_RETRIEVAL_PERSISTENCE_MODE:-r2dbc}`) en `services.retrieval-service.environment` y actualizando `RETRIEVAL_IMAGE` al tag publicado por T024 si ya existe la release.
- [ ] T026 [US5] Completar `shoplab-helpdesk/specs/LAB-138-retrieval-documents-r2dbc/validation.md` trazando cada criterio de aceptación de LAB-138 a su prueba/evidencia (incluyendo la tabla comparativa del lote de 500 chunks R2DBC vs JDBC, la prueba de concurrencia de arriendo, la contrapresión del catálogo y el límite con LAB-139), comprobar `make up` funcionando en `shoplab-helpdesk` con Ollama y `bge-m3` (sin pasadas extra) y confirmar que no se tocaron `shoplab-contracts`, `frontend/` ni migraciones Flyway. Abrir PR `feat(compose): [LAB-138] wire R2DBC_URL for retrieval-service and record validation` (o `docs(spec): [LAB-138] ...` si solo queda validación) en `shoplab-helpdesk`.

---

## Dependencies & Execution Order

### Orden de merge entre repositorios

1. **`shoplab-infra`** (`T001`): **bloquea el merge/release de `shoplab-retrieval-service`** (ADR-0041 exige fijar `SHOPLAB_PERSISTENCE_MODE=jdbc` en `dev` antes de publicar una imagen cuyo defecto es `r2dbc`).
2. **`shoplab-retrieval-service`** (`T002`–`T024`): puede desarrollarse en paralelo a `T001`, pero solo se fusiona tras `T001`.
3. **`shoplab-helpdesk`** (`T025`–`T026`): PR de implementación/compose/validación fusionado al final (tras el PR previo de esta spec y tras `T024`).

### Dependencias internas en `shoplab-retrieval-service`

- **Fase 2** (`T002 → T003 → T004 → T005 → T006 → T007`, con `T008` en paralelo tras `T003`): bloquea las Fases 3, 4, 5 y 6.
- **Fase 3 (US1 + US2)**, **Fase 4 (US3)** y **Fase 5 (US4)** son independientes entre sí tras completar Fase 2 (solo `T016` usa `DocumentEmbedder` con `R2dbcIndexingLockAdapter`; puede correr en paralelo a Fase 5).
- **Fase 6 (US5: `T021`–`T024`)**: `T021` y `T022` pueden ejecutarse en paralelo en cuanto exista Fase 2; `T023` y `T024` cierran `shoplab-retrieval-service` tras completar Fases 3, 4 y 5.

## Parallel Opportunities

- `T001` (`shoplab-infra`) y `T002`–`T007` (`shoplab-retrieval-service`) pueden prepararse en paralelo, respetando el orden de merge.
- En Fase 3: `T009` (`R2dbcKnowledgeBaseAdapter`) y `T010` (`R2dbcDocumentCatalogAdapter`) en paralelo; después `T012` y `T013` en paralelo tras sus adaptadores.
- En Fase 5: `T017` (`R2dbcCatalogChunkStoreAdapter`) y `T018` (`SyncCatalogUseCase`) en paralelo; luego `T019` y `T020` en paralelo.
- En Fase 6: `T021` (ArchUnit), `T022` (BlockHound) y `T023` (vuelta atrás `jdbc`) en paralelo antes de `T024`.

## Implementation Strategy

1. **Preparación de `dev` (Fase 1)**: fijar `SHOPLAB_PERSISTENCE_MODE=jdbc` en `shoplab-infra` para que la release no active R2DBC antes de LAB-139.
2. **Base dual y separación de puertos (Fase 2)**: añadir R2DBC + `scram` 3.3, aislar `..persistence.jdbc..`, extraer `KnowledgeVectorSearchPort` y `ProductVectorSearchPort`, y adoptar `@ServiceConnection` de LAB-135.
3. **MVP de documentos e indexado (Fase 3)**: `R2dbcKnowledgeBaseAdapter`, `R2dbcDocumentCatalogAdapter`, `R2dbcEmbeddingStoreAdapter` (ADR-0017) y verificación del lote de 500 chunks frente a JDBC.
4. **Arriendo y catálogo (Fases 4 y 5)**: `R2dbcIndexingLockAdapter` (concurrencia real + `SmartLifecycle` sin `.block()`) y `R2dbcCatalogChunkStoreAdapter` + `SyncCatalogUseCase` en `Flux` con contrapresión.
5. **Guardias y cierre (Fases 6 y 7)**: ArchUnit transitorio, BlockHound sin permisos JDBC, vuelta atrás `jdbc`, `./mvnw -B -ntp verify`, `R2DBC_URL` en `docker-compose.yml` y comprobación `make up`.
