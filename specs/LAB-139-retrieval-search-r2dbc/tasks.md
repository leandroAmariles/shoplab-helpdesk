# Tasks: Búsqueda vectorial e híbrida con pgvector sobre R2DBC en `retrieval-service`

**Input**: Design documents from `/specs/LAB-139-retrieval-search-r2dbc/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/persistence-contract.md](contracts/persistence-contract.md), [quickstart.md](quickstart.md)

**Tests**: obligatorias (Principio IV de la Constitución). Cada criterio de aceptación de LAB-139 se respalda con
pruebas automatizadas (`StepVerifier`, Testcontainers `pgvector/pgvector:0.8.7-pg16`, `EXPLAIN`, `pg_stat_activity`,
WireMock, BlockHound y ArchUnit) en `shoplab-retrieval-service`, más la comparación de métricas LAB-28 (`recall@k`,
`MRR`) en `shoplab-helpdesk/specs/LAB-139-retrieval-search-r2dbc/validation.md`.

**Organization**: agrupadas por repositorio, en orden de merge. Cada ruta empieza por el nombre del repositorio
(`shoplab-retrieval-service/...`, `shoplab-helpdesk/...`). `shoplab-infra` **no requiere cambios ni PR** (su commit
`65b52ed` de LAB-138 ya fija `SHOPLAB_PERSISTENCE_MODE=jdbc` y `R2DBC_URL` para `retrieval-service` en `dev`). Los
repositorios de servicio no están registrados en Orca: para implementar se crea un worktree con `git worktree add` bajo
`C:\Users\Leandro\orca\workspaces\shoplab-retrieval-service\`.

**Sin `requests.http`**: ninguna tarea añade ni modifica endpoints HTTP.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede ejecutarse en paralelo (archivos distintos, sin dependencias pendientes).

**Orden de merge**: `0) shoplab-helpdesk (este PR de spec)` → `1) shoplab-retrieval-service (+ publicación de release)`
→ `2) shoplab-helpdesk (compose + nota en ADR-0017 + validation.md con métricas LAB-28)`.

---

## Repositorio 1: `shoplab-retrieval-service`

### Phase 1: Línea base y configuración base (`PersistenceProperties`, `RetrievalSearchProperties`, `DatabaseConfig` / `JdbcPersistenceConfig`)

**Goal**: fijar la línea base en un worktree nuevo, añadir propiedades validadas de modo y `hnsw.ef_search`, pasar los
3 adaptadores JDBC de búsqueda a condicionales `mode=jdbc` y alinear `DatabaseConfig` + `JdbcPersistenceConfig` +
`readiness` al patrón de LAB-136 (sin bean `DataSource` en modo `r2dbc`).

**Independent Test**: pruebas unitarias de propiedades (`PersistencePropertiesTests`, `RetrievalSearchPropertiesTests`)
en verde y verificación del aislamiento de los 8 adaptadores JDBC bajo `shoplab.persistence.mode=jdbc`.

- [X] T001 Crear worktree y rama `feature/LAB-139-retrieval-search-r2dbc` desde `origin/main` en `C:\Users\Leandro\orca\workspaces\shoplab-retrieval-service\LAB-139-retrieval-search-r2dbc` (`git -C C:\Users\Leandro\IdeaProjects\shoplab-retrieval-service worktree add ...`), confirmar `SHOPLAB_PERSISTENCE_MODE=jdbc` en `shoplab-infra/apps/retrieval-service/base/kustomization.yaml` (solo lectura), ejecutar `./mvnw -B -ntp verify` como línea base en `shoplab-retrieval-service/pom.xml` y anotar el conteo de pruebas y cobertura JaCoCo para `shoplab-helpdesk/specs/LAB-139-retrieval-search-r2dbc/validation.md`.
- [X] T002 [P] [US5] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/config/PersistenceProperties.java` (patrón LAB-136: `shoplab.persistence.mode`, defecto `r2dbc`, case-insensitive, rechaza valores inválidos nombrando la propiedad; registrar el modo activo en el log de arranque), `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/config/RetrievalSearchProperties.java` (`shoplab.retrieval.search.hnsw-ef-search`, entero `1..1000`, defecto `40` igual al defecto de pgvector), registrarlas en `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/config/RetrievalEmbeddingConfig.java` y escribir `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/config/PersistencePropertiesTests.java` y `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/config/RetrievalSearchPropertiesTests.java`.
- [X] T003 [US5] Anotar los 3 adaptadores JDBC de búsqueda con `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")` en `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/JdbcKnowledgeVectorSearchAdapter.java`, `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/JdbcProductVectorSearchAdapter.java` y `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/JdbcLexicalSearchAdapter.java`, y añadir `shoplab.persistence.mode=jdbc` a sus pruebas directas (`shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/JdbcFilteredVectorStoreIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/JdbcHybridFilteredIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/JdbcLexicalSearchAdapterIntegrationTests.java`).

---

### Phase 2: US1 y US2 — Adaptadores R2DBC de búsqueda, filtros sin `spring-jdbc`, `SET LOCAL` y cancelación real en PostgreSQL (P1) 🎯 MVP

**Goal**: implementar `R2dbcChunkFilterSql`, `R2dbcSearchRowMapper`, `R2dbcCancellableSearch` (desenvolviendo
`PooledConnection → r2dbc-proxy → PostgresqlConnection` + `cancelRequest()` + cierre físico) y los 3 adaptadores R2DBC
de búsqueda con `Vector.of(float[])`, `SET LOCAL` aislado (`hnsw.ef_search`, `hnsw.iterative_scan`, `statement_timeout`),
planes `EXPLAIN` sobre HNSW/GIN y cancelación verificada en `pg_stat_activity`.

**Independent Test**: `./mvnw -B -ntp test -Dtest=R2dbcChunkFilterSqlTests,R2dbcKnowledgeVectorSearchAdapterIntegrationTests,R2dbcProductVectorSearchAdapterIntegrationTests,R2dbcLexicalSearchAdapterIntegrationTests,R2dbcVectorSearchPlanIntegrationTests,R2dbcSearchCancellationIntegrationTests`.

- [X] T004 [P] [US1] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcChunkFilterSql.java` (predicados ADR-0017 y LAB-36 con `source_type` insertado como literal `'KNOWLEDGE'`/`'PRODUCT'` desde el enum `ChunkSourceType` para asegurar el índice parcial HNSW, placeholders `$n` y `= ANY($n)` para `topics` como `String[]`, sin `org.springframework.jdbc..`) y `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcSearchRowMapper.java` (mapeo `Readable` → `SearchResult` con formato título/sección de producto y `ProductSearchResult`), junto con `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcChunkFilterSqlTests.java`.
- [X] T005 [US1] [US2] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcCancellableSearch.java`: adquirir conexión envuelta vía `Mono.usingWhen(Mono.from(connectionFactory.create()), ...)` (conservando `r2dbc-proxy` y spans `r2dbc.query`), abrir transacción, aplicar sentencias literales `SET LOCAL` formateadas únicamente desde enteros validados (`SET LOCAL hnsw.iterative_scan = relaxed_order`, `SET LOCAL hnsw.ef_search = <int>`, `SET LOCAL statement_timeout = <ms>`), ejecutar el `SELECT` con `Connection.createStatement`, hacer rollback + `close()` del envoltorio al completar o fallar, y al cancelar desenvolver en bucle `io.r2dbc.spi.Wrapped.unwrap()` (`PooledConnection → r2dbc-proxy → PostgresqlConnection`), invocar `pg.cancelRequest().timeout(Duration.ofSeconds(2)).onErrorComplete()`, `pg.close().timeout(Duration.ofSeconds(2)).onErrorComplete()` y `connection.close().onErrorComplete()` para que el pool invalide la conexión; envolver traducción de errores fuera con `R2dbcPersistenceErrors.translate(...)`.
- [X] T006 [P] [US1] [US2] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcKnowledgeVectorSearchAdapter.java` (`@Component`, `@DependsOn("moduleSchemaMigrator")`, `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`, `implements KnowledgeVectorSearchPort`): validación de 1 024 dimensiones (`EMBEDDING_DIMENSION_MISMATCH`), envío con `Vector.of(query)`, `R2dbcChunkFilterSql`, `R2dbcSearchRowMapper`, `R2dbcCancellableSearch` (con `hnsw.iterative_scan`, `hnsw.ef_search` y `statement_timeout`) y `hasChunksFromOtherModels` sobre `DatabaseClient`.
- [X] T007 [P] [US1] [US2] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcProductVectorSearchAdapter.java` (`@Component`, `@DependsOn("moduleSchemaMigrator")`, `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`, `implements ProductVectorSearchPort`): validación de 1 024 dimensiones, `Vector.of(queryVector)`, `R2dbcChunkFilterSql.appendProduct`, `R2dbcSearchRowMapper`, `R2dbcCancellableSearch` (con `hnsw.iterative_scan`, `hnsw.ef_search` y `statement_timeout`).
- [X] T008 [P] [US1] [US2] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcLexicalSearchAdapter.java` (`@Component`, `@DependsOn("moduleSchemaMigrator")`, `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`, `implements LexicalSearchPort`): SQL CTE `WITH q AS MATERIALIZED` sobre `retrieval.chunk_lexical` y `retrieval.shoplab_fts`/`retrieval.lexical_normalize`, truncado a `maxQueryChars`, `catalogIgnoredTerms`, `R2dbcChunkFilterSql`, `Vector.of(queryVector)` cuando hay vector y `CAST(0.0 AS double precision) AS score` cuando `queryVector == null` (modo híbrido degradado), ejecutado vía `R2dbcCancellableSearch` con `SET LOCAL statement_timeout`.
- [X] T009 [P] [US1] Crear pruebas de integración con `StepVerifier` (heredando `ReactivePersistenceIntegrationTestBase`): `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcKnowledgeVectorSearchAdapterIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcProductVectorSearchAdapterIntegrationTests.java` y `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcLexicalSearchAdapterIntegrationTests.java`, cubriendo todos los filtros de ADR-0017 y LAB-36 (incluido `sourceType=PRODUCT` sobre el adaptador de conocimiento), dimensión inválida, degradación `queryVector == null`, entradas hostiles léxicas, `SET LOCAL` (`hnsw.ef_search` configurado a valor distinto de `40`, `hnsw.iterative_scan` y `statement_timeout`) sin fugas en pool de tamaño `1` tras éxito/error/cancelación usando `current_setting(..., true)` (soporta sesiones nuevas tras descartar conexión), timeout de rama híbrida produciendo `LEXICAL_TIMEOUT` vía `HybridSearchExecutor` y timeout SQL en modo `VECTOR` produciendo `DATABASE_UNAVAILABLE`, y emisión de span `r2dbc.query` sin valores de parámetros.
- [X] T010 [P] [US1] Crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcVectorSearchPlanIntegrationTests.java` ejecutando `EXPLAIN (FORMAT TEXT)` sobre el SQL real de los adaptadores R2DBC con `Vector.of(...)` tras `VACUUM ANALYZE retrieval.chunk`: para HNSW, apagar `enable_seqscan`, `enable_bitmapscan` y `enable_sort` comprobando `Index Scan using chunk_knowledge_embedding_hnsw_idx` (rutas sin filtros y filtrada) e `Index Scan using chunk_product_embedding_hnsw_idx` (catálogo sin filtros, filtrado y `sourceType=PRODUCT` sobre el adaptador de conocimiento); para la rama léxica, apagar **únicamente** `enable_seqscan` (sin apagar `enable_bitmapscan`, porque GIN solo usa `Bitmap Index Scan`) y comprobar que el plan usa `chunk_lexical_tsv_gin_idx` (y no `chunk_lexical_pkey`).
- [X] T011 [US2] Crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcSearchCancellationIntegrationTests.java`: (a) comprobar que `Wrapped.unwrap()` llega a `PostgresqlConnection` bajo `r2dbc-pool` + `r2dbc-proxy`; (b) prueba determinista con `LOCK TABLE retrieval.chunk IN ACCESS EXCLUSIVE MODE` (y `retrieval.chunk_lexical`) comprobando aparición en `pg_stat_activity`, cancelación del suscriptor y desaparición `< 2 s` con el bloqueo aún puesto y `r2dbc.pool.acquired == 0`; (c) `>= 50` ciclos de cancelar y ejecutar otra búsqueda en un pool pequeño (`max-size = 1`/`2`) con `0` sentencias posteriores canceladas; y (d) corte de petición HTTP real `GET /api/knowledge/search` en modos `VECTOR` y `HYBRID` bajo bloqueo demostrando cancelación en PostgreSQL.

**Checkpoint**: búsqueda vectorial e híbrida R2DBC completa con filtros, índices HNSW/GIN verificados, `SET LOCAL` aislado y cancelación determinista demostrada en `pg_stat_activity`.

---

### Phase 3: US3 — Embeddings reactivos con `WebClient` sin `BlockingCalls` ni Spring AI (P1)

**Goal**: sustituir `SpringAiEmbeddingAdapter` por `WebClientEmbeddingAdapter` no bloqueante y cancelable, retirar
`spring-ai-starter-model-openai` y `spring-ai-bom` de `pom.xml` tras confirmar 0 usos restantes, y verificar
`ServiceHttpBehaviourTests` y BlockHound.

**Independent Test**: `./mvnw -B -ntp test -Dtest=WebClientEmbeddingAdapterTests,ServiceHttpBehaviourTests,BlockHoundDetectionTests`.

- [X] T012 [US3] Crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/config/OpenAiEmbeddingClientProperties.java` (`@ConfigurationProperties("spring.ai.openai")` conservando `base-url`, `api-key`, `timeout` y `embedding.model`), DTOs explícitos en `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/embedding/dto/` (`OpenAiEmbeddingRequest.java`, `OpenAiEmbeddingResponse.java`, `OpenAiEmbeddingData.java`, `OpenAiErrorEnvelope.java`, `OpenAiErrorDetail.java`), y `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/embedding/WebClientEmbeddingAdapter.java` (`implements EmbeddingPort`, sin `BlockingCalls` ni `Schedulers.boundedElastic()`) cableado desde `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/config/RetrievalEmbeddingConfig.java`: configurar `codecs.defaultCodecs().maxInMemorySize(16 * 1024 * 1024)` (16 MiB, mismo patrón que `RetrievalIngestConfig`, para soportar lotes de 64 × 1 024 floats ~800 KiB–1,2 MiB), timeout en `HttpClient.responseTimeout` **y** `.timeout(timeout)` total en el `Mono`, lista vacía → `Mono.just(List.of())` sin llamada HTTP, `Authorization: Bearer`, `x-shoplab-request-id` leído de `GatewayHeaders.REQUEST_ID_CONTEXT_KEY` (no de `RequestIdFilter.MDC_KEY`), `traceparent` única compatible con `ObjectProvider<Tracer>` de OTel, log `WARN` con `status`/`type`/`code` del gateway (sin texto ni cuerpo), validación 1 024 dimensiones y traducción de errores `EMBEDDING_BUDGET_EXCEEDED` / `EMBEDDING_SERVICE_UNAVAILABLE` / `EMBEDDING_SERVICE_FAILED`.
- [X] T013 [US3] Crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/embedding/WebClientEmbeddingAdapterTests.java` (con WireMock, `StepVerifier` y BlockHound: lista vacía sin llamada HTTP, orden por `index`, lote realista de **64 vectores × 1 024 decimales** probando que no salta `DataBufferLimitException`, `model`/`user`/`Authorization`/`x-shoplab-request-id` vía `GatewayHeaders.REQUEST_ID_CONTEXT_KEY`/única `traceparent`, `budget_exceeded`, HTTP `401`/`403`/`404`/`429`/`5xx`, fallo de red y timeout total `Mono.timeout`, dimensión `!= 1024`, log `WARN` con `status`/`type`/`code` sin texto secreto y cancelación de petición HTTP en vuelo); eliminar `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/embedding/SpringAiEmbeddingAdapter.java` y `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/embedding/SpringAiEmbeddingAdapterTests.java`.
- [X] T014 [US3] Verificar que ninguna otra clase de `src/main` ni `src/test` (incluida autoconfiguración) usa Spring AI ni `openai-java`, retirar `spring-ai-starter-model-openai`, `spring-ai-bom` y `<spring-ai.version>` de `shoplab-retrieval-service/pom.xml`, y comprobar si puede retirarse `JvmBuiltInsPackageFragmentProvider#findPackage` de `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/blockhound/HelpdeskBlockHoundIntegration.java` actualizando `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/blockhound/BlockHoundDetectionTests.java`.

---

### Phase 4: US4 y US5 — `DatabaseConfig` sin `DataSource` en `r2dbc`, paridad JDBC vs R2DBC, ArchUnit y puerta de calidad completa (P1)

**Goal**: alinear `DatabaseConfig` + `JdbcPersistenceConfig` + `readiness` al patrón LAB-136 (cero bean `DataSource` en
`r2dbc`), migrar las pruebas no-JDBC de `JdbcTemplate` a `DatabaseClient`, probar la paridad automatizada JDBC vs R2DBC,
cerrar la exclusión de `SpringAiEmbeddingAdapter` en ArchUnit y pasar `./mvnw -B -ntp verify`.

**Independent Test**: `./mvnw -B -ntp verify` en `shoplab-retrieval-service` en verde (todas las pruebas, contratos sin
cambios, BlockHound, ArchUnit, JaCoCo `>= 80 %`, Checkstyle y PMD).

- [X] T015 [US5] Alinear configuración de base de datos al patrón LAB-136: crear `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/JdbcPersistenceConfig.java` (`@Configuration`, `@ConditionalOnProperty(prefix = "shoplab.persistence", name = "mode", havingValue = "jdbc")`, declarando `HikariDataSource` con `ObjectProvider<JdbcConnectionDetails>` + `DataSourceProperties`, `JdbcTemplate`, `DataSourceTransactionManager` y `TransactionTemplate`); simplificar `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/shared/config/DatabaseConfig.java` para crear un `DriverManagerDataSource` privado sin pool dentro de `moduleSchemaMigrator(...)` y ejecutar `migrate()` sin exponer ningún bean `DataSource` en modo `r2dbc`; actualizar `shoplab-retrieval-service/src/main/resources/application.yml` (`management.endpoint.health.group.readiness.include: readinessState,r2dbc` y sección `shoplab.retrieval.search.hnsw-ef-search: ${SHOPLAB_RETRIEVAL_SEARCH_HNSW_EF_SEARCH:40}`); actualizar `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/ServiceHttpBehaviourTests.java` (`$.components.db.status` → `$.components.r2dbc.status`).
- [X] T016 [US5] Migrar las pruebas de integración no-JDBC que hoy inyectan `JdbcTemplate`/`DataSource` en modo `r2dbc` a `DatabaseClient` (o `DriverManagerDataSource` local no-bean para benchmark/esquema), asegurando que ningún contexto manual sin `@ServiceConnection` toque `localhost:5432`: `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/support/HybridCorpusFixtures.java` (añadir sobrecarga con `DatabaseClient` conservando la de `JdbcTemplate` para pruebas JDBC), `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/CatalogFlowIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/DocumentUploadIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/EmbeddingFlowIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/IndexingAcrossInstancesIntegrationTest.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/IngestDocumentFlowIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/FlywayBeforePoolIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/BatchVectorWriteComparisonIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcCatalogChunkStoreAdapterIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcDocumentCatalogAdapterIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcEmbeddingStoreAdapterIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcIndexingLockAdapterIntegrationTests.java`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/R2dbcKnowledgeBaseAdapterIntegrationTests.java`, y las pruebas bajo `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/schema/` que requieran `JdbcTemplate`.
- [X] T017 [P] [US4] Crear `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/SearchParityJdbcVsR2dbcIntegrationTests.java` comparando los resultados de `R2dbcKnowledgeVectorSearchAdapter`, `R2dbcProductVectorSearchAdapter` y `R2dbcLexicalSearchAdapter` frente a sus homólogos JDBC (instanciados con un `DriverManagerDataSource` local sobre `SharedPostgres.instance()`) para búsquedas `VECTOR` (rutas sin filtros, filtradas con todos los filtros LAB-36 y `sourceType=PRODUCT` sobre el adaptador de conocimiento) e `HYBRID` (conocimiento y productos, incluida degradación), afirmando igualdad de fragmentos, orden, puntuaciones coseno/RRF y `branches`.
- [X] T018 [P] [US5] Actualizar `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/PersistenceModeRollbackIntegrationTests.java` (en `JdbcMode`: comprobar los **8** adaptadores JDBC incluidos los 3 de búsqueda + ciclo completo incluyendo búsqueda vectorial e híbrida; en `ProductionWiring` sin `@ServiceConnection`: comprobar **cero** bean `DataSource`, presencia de los **8** adaptadores R2DBC y `readiness` con `r2dbc` `UP`) y actualizar `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/ArchitectureTests.java` retirando `"SpringAiEmbeddingAdapter"` de `noJdbcOutsideFlyway(...)` (dejando solo `..infrastructure.out.persistence.jdbc..`, `..shared.infrastructure.out.blocking..` y `DatabaseConfig`) y añadiendo la prohibición de `reactor.core.scheduler.Schedulers` en adaptadores R2DBC y en `..infrastructure.out.embedding..`.
- [ ] T019 [US5] Actualizar `shoplab-retrieval-service/README.md` (modo `jdbc|r2dbc`, `shoplab.retrieval.search.hnsw-ef-search` y vuelta atrás), verificar `git diff origin/main -- src/test/resources/contracts src/test/java/com/shoplab/retrieval/infrastructure/in/rest/RetrievalContractBase.java` vacío, ejecutar `./mvnw -B -ntp verify` y `./mvnw -B -ntp dependency:tree -Dincludes='org.springframework.ai:*,com.openai:*,com.ongres.scram:*,io.r2dbc:r2dbc-proxy,org.springframework.boot:spring-boot-starter-opentelemetry'` en `shoplab-retrieval-service/pom.xml`, abrir PR `feat(search): [LAB-139] migrate vector, hybrid search and embeddings to r2dbc and webclient` en `shoplab-retrieval-service`, fusionarlo y publicar la nueva release (`v0.6.0` o `v0.7.0` según si LAB-138 ya cortó release sobre `v0.5.1`).

---

## Repositorio 2: `shoplab-helpdesk` (PR de cierre tras la release de `shoplab-retrieval-service`)

### Phase 5: Compose local, nota en ADR-0017, comparación LAB-28 (`recall@k`/`MRR`) y verificación de entorno

**Goal**: actualizar el compose local a la release de LAB-139, añadir la nota breve y datada en ADR-0017, ejecutar y
registrar la comparación de métricas LAB-28 (`jdbc` vs `r2dbc` + baseline previo sobre Ollama + `bge-m3`) en
`validation.md` dentro del mismo PR, y comprobar `make up-all` y `make up` funcionando sin pasadas extra.

**Independent Test**: `make up-all` levanta sano con `retrieval-service` en `r2dbc`, las métricas de `shoplab-eval
retrieval` (`vector` y `hybrid` en `golden.jsonl` y `golden-lexical.jsonl --focused`, con `0` búsquedas degradadas) no
bajan respecto a `jdbc`/baseline, y `make up` levanta el clúster sano con `retrieval-service` en `jdbc`.

- [X] T020 [P] [US3] Añadir una nota breve y datada en `shoplab-helpdesk/docs/adr/0017-embeddings-solo-en-retrieval.md` (sin reescribir el ADR) indicando que desde LAB-139 `EmbeddingPort` en `retrieval-service` llama al mismo endpoint OpenAI-compatible del gateway de modelos mediante `WebClient` reactivo en lugar de `Spring AI EmbeddingModel` síncrono.
- [X] T021 [US5] Comprobar si el PR de cierre de LAB-138 ya añadió `R2DBC_URL` en `shoplab-helpdesk/infra/docker-compose.yml` para evitar cruces, y actualizar `shoplab-helpdesk/infra/docker-compose.yml` subiendo `RETRIEVAL_IMAGE` al tag publicado por T019 y asegurando `R2DBC_URL: r2dbc:postgresql://postgres:5432/retrieval` y `SHOPLAB_PERSISTENCE_MODE: ${SHOPLAB_RETRIEVAL_PERSISTENCE_MODE:-r2dbc}` en `services.retrieval-service.environment`.
- [X] T022 [US4] Ejecutar la comparación de métricas de recuperación de LAB-28 en local con Ollama y `bge-m3` sobre el mismo corpus indexado de `data/kb` (sin reindexar entre pasadas), ejecutando `shoplab-eval retrieval --base-url http://localhost:8082 --kb ../shoplab-helpdesk/data/kb --k 1,3,5 --depth 50 --no-save` para los cuatro conjuntos (`golden.jsonl` en `vector` y `hybrid`, más `golden-lexical.jsonl --focused` en `vector` y `hybrid`) en: (a) la imagen baseline previa a LAB-139 (`SpringAiEmbeddingAdapter` + `jdbc`), (b) la release de LAB-139 con `SHOPLAB_RETRIEVAL_PERSISTENCE_MODE=jdbc`, y (c) la release de LAB-139 con `SHOPLAB_RETRIEVAL_PERSISTENCE_MODE=r2dbc`; comprobar en `/actuator/prometheus` que `retrieval_search_hybrid_degraded_total` es `0` (o ausente) en cada pasada híbrida, comparar `retrieval-summary.csv` y ejecutar `diff` sobre `retrieval-detail.csv` verificando `recall@1/3/5`, `hit@k` y `MRR` con `delta >= 0.0000`, y registrar tablas, diff, comandos y fecha en `shoplab-helpdesk/specs/LAB-139-retrieval-search-r2dbc/validation.md`.
- [ ] T023 [US5] Completar `shoplab-helpdesk/specs/LAB-139-retrieval-search-r2dbc/validation.md` trazando todos los criterios de aceptación de LAB-139 (incluyendo: evidencia `EXPLAIN` HNSW/GIN, evidencia `SET LOCAL` sin fuga, evidencia `pg_stat_activity` + ciclos de reutilización, retirada de `spring-ai-starter-model-openai`, ArchUnit sin `SpringAiEmbeddingAdapter`, criterio MCP = N/A, ausencia de cambios en `shoplab-infra` porque `65b52ed` ya fija `jdbc`, y comprobación de `make up-all` y `make up` funcionando sin pasadas extra), marcar las tareas completadas en `shoplab-helpdesk/specs/LAB-139-retrieval-search-r2dbc/tasks.md` y abrir PR `feat(compose): [LAB-139] update retrieval-service image, record LAB-28 metrics and validation` en `shoplab-helpdesk`.

---

## Dependencies & Execution Order

### Orden de merge entre repositorios

0. **`shoplab-helpdesk`** *(este PR de spec)*: se revisa y fusiona primero (solo documentación).
1. **`shoplab-retrieval-service`** (`T001`–`T019`): código, pruebas y publicación de la nueva release. No necesita PR
   previo en `shoplab-infra` porque `shoplab-infra` `65b52ed` (LAB-138) ya fija `SHOPLAB_PERSISTENCE_MODE=jdbc` y
   `R2DBC_URL` en `dev`.
2. **`shoplab-helpdesk`** (`T020`–`T023`): PR de cierre tras publicarse la release de `T019`, con `docker-compose.yml`,
   nota en `ADR-0017`, métricas LAB-28 en `validation.md` y cierre de `tasks.md`.

### Dependencias internas en `shoplab-retrieval-service`

- **Phase 1 (`T001 → T002 → T003`)**: prepara propiedades y marca los 3 adaptadores JDBC de búsqueda como condicionales.
- **Phase 2 (`T004 → T005 → T006/T007/T008 → T009/T010/T011`)**: núcleo de búsqueda R2DBC + cancelación real; bloquea
  `T015`–`T019`.
- **Phase 3 (`T012 → T013 → T014`)**: `WebClientEmbeddingAdapter` y retirada de Spring AI; independiente de Phase 2 tras
  `T001`, se integra antes de `T018` (ArchUnit) y `T019`.
- **Phase 4 (`T015 → T016 → T017/T018 → T019`)**: eliminación del bean `DataSource` en `r2dbc`, migración de pruebas,
  paridad JDBC vs R2DBC, ArchUnit y puerta de calidad `./mvnw -B -ntp verify`.

## Parallel Opportunities

- En Phase 2: `T006`, `T007` y `T008` (los 3 adaptadores R2DBC de búsqueda) en paralelo tras `T004` y `T005`; luego
  `T009` y `T010` en paralelo.
- Phase 3 (`T012`–`T014`, embeddings reactivos) puede desarrollarse en paralelo a Phase 2 (`T004`–`T011`, búsqueda R2DBC).
- En Phase 4: `T017` (paridad JDBC vs R2DBC) y `T018` (rollback + ArchUnit) en paralelo tras `T016`.
- En Phase 5 (`shoplab-helpdesk`): `T020` (nota ADR-0017) en paralelo a `T021` (compose).

## Implementation Strategy

1. **Propiedades y adaptadores JDBC condicionales (Phase 1)**: aislar los 3 adaptadores JDBC de búsqueda detrás de
   `shoplab.persistence.mode=jdbc` y añadir `PersistenceProperties` + `RetrievalSearchProperties` (`hnsw-ef-search=40`).
2. **MVP de búsqueda R2DBC + cancelación real (Phase 2)**: `R2dbcChunkFilterSql`, `R2dbcSearchRowMapper`,
   `R2dbcCancellableSearch`, los 3 adaptadores R2DBC y sus pruebas (`EXPLAIN` HNSW/GIN, `SET LOCAL` aislado,
   `pg_stat_activity` y corte HTTP `VECTOR`/`HYBRID`).
3. **Embeddings reactivos sin `BlockingCalls` (Phase 3)**: `WebClientEmbeddingAdapter`, retirada verificada de
   `spring-ai-starter-model-openai` y revisión de BlockHound.
4. **Cierre de `DatabaseConfig`, paridad y guardias (Phase 4)**: eliminar bean `DataSource` en `r2dbc`, actualizar
   `readinessState,r2dbc`, migrar pruebas de `JdbcTemplate` a `DatabaseClient`, paridad JDBC vs R2DBC, ArchUnit sin
   `SpringAiEmbeddingAdapter`, `./mvnw -B -ntp verify` y release.
5. **Validación RAG y entorno local (Phase 5)**: nota datada en `ADR-0017`, bump de imagen en `docker-compose.yml`,
   comparación de `recall@k` y `MRR` (LAB-28) entre `jdbc` y `r2dbc` en `validation.md` en el mismo PR, y comprobación
   de `make up-all` y `make up`.
