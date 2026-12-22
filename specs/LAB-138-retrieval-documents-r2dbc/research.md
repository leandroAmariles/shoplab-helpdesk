# Research: LAB-138

Comprobado el 2026-12-21 contra `origin/main` de `shoplab-retrieval-service` (`820bfa0`, Spring Boot 4.1.2, versión
`0.5.1`), `shoplab-service-template` (`5094189`, tras LAB-134 y LAB-135), `shoplab-infra` (`c0bb8e1`, `R2DBC_URL` ya
declarada en `apps/retrieval-service/base/kustomization.yaml`), `shoplab-helpdesk` (`760ea61`) y el bytecode de
`org.postgresql:r2dbc-postgresql:1.1.3.RELEASE` en caché local.

## D-1. Frontera exacta entre LAB-138 y LAB-139 (separación de puertos)

- **Hallazgo en `shoplab-retrieval-service` (`origin/main`)**:
  - `EmbeddingStorePort` mezcla dos responsabilidades sin ningún solapamiento de llamadores:
    - Escritura e indexado (`findDocuments`, `saveEmbeddings`, `markFailed`), invocado **únicamente** por
      `DocumentEmbedder` (LAB-138).
    - Búsqueda vectorial (`search(float[], String, int)`, `search(float[], String, int, MetadataFilterCriteria)` y
      `hasChunksFromOtherModels`), invocado **únicamente** por `SearchChunksUseCase` (LAB-139).
  - `CatalogChunkStorePort` repite la misma situación sin solapamiento:
    - Escritura y seguimiento de sincronización (`findCatalogDocumentId`, `findExistingHashes`, `touchSyncRunId`,
      `upsertProductChunks`, `deleteStaleProducts`, `createSyncRun`, `updateSyncProgress`, `completeSyncRun`,
      `failSyncRun`, `findLatestSyncRun`, `reconcileOrphanRunningRuns`), invocado **únicamente** por
      `SyncCatalogUseCase` y `GetCatalogSyncStatusUseCase` (LAB-138).
    - Búsqueda vectorial de productos (`searchProducts(float[], String, int)` y
      `searchProducts(float[], String, int, MetadataFilterCriteria)`), invocado **únicamente** por
      `SearchProductsUseCase` (LAB-139).
  - Además, `JdbcLexicalSearchAdapter` (`LexicalSearchPort`) y `ChunkFilterSql` (que depende de
    `org.springframework.jdbc.core.namedparam.MapSqlParameterSource`) sirven únicamente a búsqueda (LAB-139), y
    `SpringAiEmbeddingAdapter` usa `BlockingCalls` porque `EmbeddingModel` de Spring AI 2.0 es síncrono (LAB-139).
- **Decisión autónoma**:
  - Separar los puertos de búsqueda en LAB-138:
    - Extraer `KnowledgeVectorSearchPort` (`search(...)` + `hasChunksFromOtherModels`) consumido por
      `SearchChunksUseCase`.
    - Extraer `ProductVectorSearchPort` (`searchProducts(...)`) consumido por `SearchProductsUseCase`.
    - Conservar `EmbeddingStorePort` únicamente con las operaciones de indexado (`DocumentEmbedder`) y
      `CatalogChunkStorePort` únicamente con las operaciones de escritura y `catalog_sync_run` (`SyncCatalogUseCase` y
      `GetCatalogSyncStatusUseCase`).
  - Mover todos los adaptadores JDBC existentes, los nuevos adaptadores JDBC de búsqueda
    (`JdbcKnowledgeVectorSearchAdapter`, `JdbcProductVectorSearchAdapter`), `JdbcLexicalSearchAdapter`, `ChunkFilterSql`
    y `VectorLiteral` al subpaquete aislado `com.shoplab.retrieval.infrastructure.out.persistence.jdbc`.
  - Crear los 5 adaptadores R2DBC de LAB-138 directamente en `com.shoplab.retrieval.infrastructure.out.persistence`
    (sin ninguna dependencia JDBC ni `BlockingCalls`):
    1. `R2dbcKnowledgeBaseAdapter` (`KnowledgeBasePort`)
    2. `R2dbcDocumentCatalogAdapter` (`DocumentCatalogPort`)
    3. `R2dbcEmbeddingStoreAdapter` (`EmbeddingStorePort`)
    4. `R2dbcIndexingLockAdapter` (`IndexingLockPort`)
    5. `R2dbcCatalogChunkStoreAdapter` (`CatalogChunkStorePort`)
- **Motivo**: permite que los 5 adaptadores R2DBC de LAB-138 tengan cero dependencias JDBC, queden protegidos por la
  regla ArchUnit desde ya, y que LAB-139 solo añada los 3 adaptadores R2DBC de búsqueda (`KnowledgeVectorSearchPort`,
  `ProductVectorSearchPort`, `LexicalSearchPort`) y resuelva `ChunkFilterSql` / `SpringAiEmbeddingAdapter` sin tocar
  ningún adaptador de LAB-138.
- **Límite explícito con LAB-139**: quedan fuera de LAB-138 y anotados para LAB-139:
  - Migración a R2DBC de `KnowledgeVectorSearchPort`, `ProductVectorSearchPort` y `LexicalSearchPort` (incluidos
    `SET LOCAL hnsw.iterative_scan`, `SET LOCAL statement_timeout`, `PostgresqlConnection.cancelRequest()` y la prueba
    de plan HNSW).
  - Reemplazo de `ChunkFilterSql` basado en `MapSqlParameterSource` (`spring-jdbc`).
  - Revisión o migración de `SpringAiEmbeddingAdapter` (uso de `BlockingCalls` para la llamada síncrona de Spring AI
    `EmbeddingModel`).
  - Activación de `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway()` sin exclusiones transitorias (solo
    posible tras LAB-139 y la retirada de los adaptadores JDBC de convivencia).

## D-2. Codificación de pgvector y escritura por lotes (`Statement.add()` / `bind`) en `r2dbc-postgresql` 1.1.3

- **Hallazgo verificado en el bytecode de `r2dbc-postgresql-1.1.3.RELEASE.jar`**:
  - `io.r2dbc.postgresql.codec.VectorCodec` implementa `Codec<Vector>`:
    - `canEncode(Object)` devuelve `true` para `io.r2dbc.postgresql.codec.Vector` (`Vector.of(float[])`).
    - `canEncodeNull(Class<?>)` devuelve `true` para `Vector.class`, `float[].class` y `Float[].class`.
    - `encode(Object, int)` usa **`Format.FORMAT_BINARY`** (`VectorCodec.encodeBinary(ByteBuf, float[])`): envía
      4 100 bytes binarios para 1 024 floats (cabecera de 4 bytes + 1 024 × 4 bytes IEEE 754) con el OID real del tipo
      `vector`, evitando construir y analizar cadenas de ~10 KB como hacía `VectorLiteral` + `::public.vector`.
  - `io.r2dbc.postgresql.codec.VectorFloatCodec` codifica `float[]` también en binario, pero `canEncodeNull` devuelve
    `false`. Usar `Vector.of(float[])` (y `bindNull(idx, Vector.class)` cuando aplique) selecciona de forma inequívoca
    `VectorCodec` sin ambigüedad con `FloatArrayCodec` (`real[]`) y sin cast explícito `::public.vector` en SQL.
  - `io.r2dbc.postgresql.PostgresqlStatement#add()` valida el `Binding` actual y añade un nuevo `Binding` vacío a la
    cola `ArrayDeque<Binding>`. Por tanto, en un bucle sobre `batch`:
    - Para cada fila `i` (`0 .. batch.size() - 1`): si `i > 0`, invocar `statement.add()` **antes** de enlazar los
      parámetros de la fila `i` (nunca dejar un `add()` colgando tras la última fila).
    - El `Statement` se crea con placeholders posicionales de PostgreSQL (`$1`, `$2`, ...) sobre la conexión activa de
      la transacción mediante `databaseClient.inConnectionMany(connection -> ...)` (o `inConnection`), de modo que
      participa en la transacción de `TransactionalOperator`.
    - Al ejecutar `Flux.from(statement.execute()).flatMap(result -> Mono.from(result.getRowsUpdated()))`, PostgreSQL
      pipelina todos los `Bind`/`Execute` del sublote sobre una sola conexión y devuelve un `Result` (con su
      `rowsUpdated`) por cada fila enlazada.
- **Tamaños de lote (invariantes conservados)**:
  - `R2dbcKnowledgeBaseAdapter.BATCH_SIZE = 500` (inserción de chunks de texto en `retrieval.chunk`).
  - `R2dbcEmbeddingStoreAdapter.BATCH_SIZE = 500` (actualización de vectores en `retrieval.chunk`).
  - `R2dbcCatalogChunkStoreAdapter.BATCH_SIZE = 200` (upsert de chunks de producto en `retrieval.chunk`).
  - Cualquier entrada superior al tamaño de lote se particiona en sublotes secuenciales (`Flux.fromIterable(batches).concatMap(...)`)
    de tamaño `<= BATCH_SIZE` dentro de la misma transacción.
- **Verificación de rendimiento del lote de 500 chunks frente a JDBC**:
  - Se incluye una prueba de integración comparativa (`BatchVectorWriteComparisonIntegrationTests`) contra la misma
    instancia Testcontainers (`pgvector/pgvector:0.8.7-pg16`) y un documento con 500 chunks de 1 024 dimensiones:
    - Calentamiento previo (p. ej. 2 ejecuciones descartadas por adaptador para calentar JIT, caché de sentencias
      preparadas del driver y buffers Netty/Hikari).
    - 5 mediciones intercaladas (`R2DBC`, `JDBC`, `R2DBC`, `JDBC`, ...) sobre documentos/lotes equivalentes de 500
      chunks de 1 024 floats deterministas, calculando la mediana de duración en milisegundos.
    - Aserciones: (1) los 500 vectores almacenados por R2DBC coinciden bit a bit con los enviados y el documento queda
      `INDEXED`; (2) la mediana de R2DBC es `<=` a la mediana de JDBC; (3) se registra el resultado medido en
      `validation.md` (nota: en CI con variabilidad de CPU, si se añade tolerancia o se valida como prueba dedicada, la
      prueba comprueba directamente la condición del criterio de aceptación y registra los tiempos en consola).

## D-3. Guardado atómico por documento (ADR-0017) con `TransactionalOperator`

- **Flujo en `DocumentEmbedder` + `R2dbcEmbeddingStoreAdapter`**:
  - `DocumentEmbedder.run(scope)` sigue sin abrir ninguna transacción: lee `PendingDocument` vía
    `store.findDocuments(scope, model)`, calcula los vectores en lotes (`properties.batchSize()`, por defecto 16)
    renovando el arriendo antes de cada lote, y solo al tener todos los vectores del documento invoca
    `store.saveEmbeddings(document, vectors, model)`.
  - `R2dbcEmbeddingStoreAdapter.saveEmbeddings`:
    1. Valida `requireExpectedSize(vectors)` (1 024 dimensiones) **antes** de adquirir conexión ni abrir transacción;
       si falla, emite `TechnicalException(EMBEDDING_DIMENSION_MISMATCH)`.
    2. Abre una transacción corta con `transactionalOperator.execute(status -> ...)`:
       - `SELECT updated_at FROM retrieval.document WHERE id = $1 FOR UPDATE` -> si está vacío o
         `!current.toInstant().equals(document.version())`, llama a `status.setRollbackOnly()` y devuelve `Mono.just(false)`.
       - Actualiza `retrieval.chunk` en sublotes `<= 500` con `UPDATE retrieval.chunk SET embedding = $1, embedding_model = $2 WHERE id = $3`
         usando `Statement.bind(0, Vector.of(vector.vector()))`, `bind(1, model)`, `bind(2, vector.chunkId())` y
         `Statement.add()`.
       - Comprueba que cada `rowsUpdated` del lote es `> 0` (si algún chunk desapareció, llama a
         `status.setRollbackOnly()` y devuelve `Mono.just(false)`).
       - Ejecuta `UPDATE retrieval.document SET index_status = 'INDEXED', index_error = NULL, indexed_at = now() WHERE id = $1`
         y devuelve `Mono.just(true)`.
    3. Fuera de `transactionalOperator.execute(...)` (para que cualquier error técnico haga rollback antes de traducir),
       traduce `DataAccessException`, `R2dbcException` y `TransactionException` a
       `TechnicalException(ResponseCodeEnum.DATABASE_UNAVAILABLE, error)`.
  - `R2dbcEmbeddingStoreAdapter.markFailed(document, reason)`:
    - Ejecuta `UPDATE retrieval.document SET index_status = 'ERROR', index_error = $1, indexed_at = NULL WHERE id = $2 AND updated_at = $3`
      enlazando `OffsetDateTime.ofInstant(document.version(), ZoneOffset.UTC)`. No toca `retrieval.chunk`.

## D-4. Arriendo de `indexing_lock` (ADR-0033) y liberación ordenada sin `.block()`

- **SQL sobre `retrieval.indexing_lock` (reloj exclusivo de PostgreSQL)**:
  - `ACQUIRE`:
    ```sql
    INSERT INTO retrieval.indexing_lock AS held (name, owner, locked_until)
    VALUES ($1, $2, now() + make_interval(secs => $3))
    ON CONFLICT (name) DO UPDATE SET owner = excluded.owner, locked_until = excluded.locked_until
    WHERE held.locked_until < now()
    ```
    (Nota: `rowsUpdated == 1L` indica adquisición exitosa; `0L` indica que otro titular mantiene un arriendo vigente.)
  - `RENEW`:
    ```sql
    UPDATE retrieval.indexing_lock SET locked_until = now() + make_interval(secs => $1)
    WHERE name = $2 AND owner = $3
    ```
  - `RELEASE`:
    ```sql
    DELETE FROM retrieval.indexing_lock WHERE name = $1 AND owner = $2
    ```
  - `IS_HELD`:
    ```sql
    SELECT EXISTS (SELECT 1 FROM retrieval.indexing_lock WHERE name = $1 AND locked_until >= now())
    ```
- **Liberación en parada ordenada sin `.block()`**:
  - `JdbcIndexingLockAdapter` usaba `@PreDestroy` síncrono. En R2DBC no se permite `.block()` en producción
    (`reactive-programming.md`), y lanzar `.subscribe()` dentro de `@PreDestroy` competiría con el cierre del
    `ConnectionPool`.
  - **Decisión**: `R2dbcIndexingLockAdapter` implementa `SmartLifecycle`:
    - `getPhase()` devuelve un valor alto (p. ej. `Integer.MAX_VALUE - 100`) para detenerse **antes** de que Spring
      destruya `ConnectionFactory` / `ConnectionPool`.
    - `stop(Runnable callback)` libera de forma reactiva todos los `HeldLock` en `held` con un plazo acotado
      (`timeout(Duration.ofSeconds(5))`), absorbiendo errores (`onErrorResume`) y llamando siempre a `callback.run()` en
      `doFinally`, sin usar `.block()` en ningún momento.
    - Si un error impide borrar la fila, ADR-0033 garantiza que el arriendo caduca por sí solo a los 90 s.
- **Prueba de concurrencia con dos suscriptores paralelos**:
  - Dos pruebas en `R2dbcIndexingLockAdapterIntegrationTests`:
    1. Nivel adaptador: dos `Mono<String>` de `tryAcquire` lanzados en paralelo (`Mono.zip` / `Flux.merge` con barrera o
       suscripción simultánea en `Schedulers.parallel()`) -> exactamente 1 obtiene token y el otro completa vacío.
    2. Nivel flujo de indexado (`DocumentEmbedder`): dos suscriptores concurrentes sobre `DocumentEmbedder.run(PENDING)`
       con un `EmbeddingPort` que pausa brevemente (p. ej. `Mono.delay` o `Sinks.One`) mientras registra concurrencia
       activa con `AtomicInteger` (`maxConcurrent`) -> `maxConcurrent` es siempre `1`, uno indexa los documentos y el
       otro devuelve `IndexingSummary.skippedRun()`.

## D-5. Sincronización del catálogo con `Flux` y contrapresión (`SyncCatalogUseCase` + `R2dbcCatalogChunkStoreAdapter`)

- **Problema del código actual (`SyncCatalogUseCase`)**:
  - `processPage(state, page)` encadena recursivamente `flatMap(updatedState -> processPage(updatedState, page + 1))`.
    Para ~33 000 productos a 200 por página (~165 páginas), crea una cadena recursiva de `MonoFlatMap` en lugar de un
    `Flux` regulado por demanda.
  - Además, solo renueva el arriendo `catalog_sync` una vez por página (`processPage`), no antes de cada lote de
    embeddings (`embeddingBatchSize = 64`).
- **Decisión**:
  - Modelar la lectura y procesamiento del catálogo como un `Flux` paginado con contrapresión estricta (`prefetch = 1`):
    - Generar la secuencia de páginas bajo demanda (`Flux.generate` o `Flux.defer` + `Flux.expand` / `concatMap(..., 1)`
      con estado por página) donde `catalogClient.fetchPage(page, pageSize)` **solo se suscribe** cuando `concatMap`
      pide el siguiente elemento tras haber completado `findExistingHashes` -> `touchSyncRunId` ->
      `embedAndSaveBatches` -> `updateSyncProgress` de la página anterior.
    - Renovar el arriendo `catalog_sync` antes de cada página **y** antes de cada lote de embeddings en
      `embedAndSaveBatches`; si `renew` devuelve `false`, abortar con error de pérdida de arriendo sin guardar más
      chunks.
    - Respetar el tope `maxProducts` (`takeUntil` cuando `completedAllPages || reachedCap`) y el corte limpio en caso de
      error de página (cancelación inmediata de páginas posteriores, `failSyncRun` y liberación del arriendo).
    - `startBackgroundRun` lanza `executeSync(...)` con `deferContextual` + `contextWrite(ctx)` y `onErrorResume`; ya
      no necesita `subscribeOn(Schedulers.boundedElastic())` para persistencia R2DBC (mantiene `Schedulers.boundedElastic()`
      únicamente si `SpringAiEmbeddingAdapter` o `startBackgroundRun` lo requiere por hilo de disparo, o mejor aún:
      `SpringAiEmbeddingAdapter` ya aísla su propia llamada bloqueante en `BlockingCalls`, así que el flujo de
      `executeSync` corre en hilos no bloqueantes sin retener un hilo `boundedElastic` durante toda la corrida).
- **SQL específico de `R2dbcCatalogChunkStoreAdapter`**:
  - `findExistingHashes(List<String> productIds, String embeddingModel)`: si `productIds.isEmpty()` devuelve
    `Mono.just(Map.of())`. Usa `WHERE source_type = 'PRODUCT' AND external_id = ANY($1) AND embedding IS NOT NULL AND embedding_model = $2`
    enlazando `productIds.toArray(String[]::new)` (array nativo PostgreSQL, evitando SQL dinámico `IN (...)`).
  - `touchSyncRunId(List<String> productIds, UUID runId)`: si `productIds.isEmpty()` devuelve `Mono.just(0)`. Usa
    `UPDATE retrieval.chunk SET sync_run_id = $1 WHERE source_type = 'PRODUCT' AND external_id = ANY($2)`.
  - `upsertProductChunks`: si `chunks.isEmpty()` devuelve `Mono.just(0)`. Valida `requireExpectedDimensions(chunks)`
    antes de abrir transacción. Dentro de `transactionalOperator`, particiona en sublotes `<= 200` y ejecuta
    `UPSERT_PRODUCT_CHUNK` con `Statement.bind(...)` + `Statement.add()`, enlazando el vector como
    `Vector.of(item.vector())` (sin `::public.vector`) y `metadata` como `String` con `CAST($5 AS jsonb)`.
  - `createSyncRun`: `max_products` puede ser `null` -> enlazar con `bindNull("maxProducts", Integer.class)` cuando sea
    nulo (lección de LAB-135: `DatabaseClient.bind` con `null` lanza `IllegalArgumentException` síncrono).
  - `failSyncRun`: `error_code` y `error_detail` pueden ser `null` -> usar `bindNull(..., String.class)` si son nulos.

## D-6. Convivencia dual `shoplab.persistence.mode=jdbc|r2dbc`, `DatabaseConfig` y Flyway

- **Hallazgo (LAB-133 y LAB-134)**:
  - Al añadir `spring-boot-starter-data-r2dbc` + `r2dbc-postgresql`, aparece un bean `ConnectionFactory` y Spring Boot
    desactiva `DataSourceAutoConfiguration` (`@ConditionalOnMissingBean(type = "io.r2dbc.spi.ConnectionFactory")`).
  - En `shoplab-retrieval-service`, mientras convivan `shoplab.persistence.mode=jdbc` (1 release, ADR-0041) y los
    adaptadores JDBC de búsqueda (hasta LAB-139), el contexto necesita **ambos**:
    - Lado R2DBC (autoconfigurado por Spring Boot): `ConnectionFactory` (con `r2dbc-pool` y `r2dbc-proxy`),
      `DatabaseClient`, `R2dbcTransactionManager` (`ReactiveTransactionManager`) y `TransactionalOperator`.
    - Lado JDBC (declarado explícitamente en `DatabaseConfig`): `DataSource` (`HikariDataSource` desde
      `DataSourceProperties`, usando `spring.datasource.*`), `JdbcTemplate`, `DataSourceTransactionManager`
      (`PlatformTransactionManager`) y `TransactionTemplate`, además de `ModuleSchemaMigrator` (`@Bean(initMethod = "migrate")`).
  - **Coexistencia de gestores de transacción**:
    - `R2dbcTransactionManager` implementa `ReactiveTransactionManager`; `DataSourceTransactionManager` implementa
      `PlatformTransactionManager`. `TransactionTemplate` inyecta `PlatformTransactionManager` y `TransactionalOperator`
      inyecta `ReactiveTransactionManager`: no colisionan entre sí siempre que los adaptadores usen `TransactionalOperator`
      (R2DBC) o `TransactionTemplate` (JDBC) por constructor y **no** `@Transactional` sin calificador.
  - **Orden Flyway antes del pool R2DBC**:
    - `ModuleSchemaMigrator` ejecuta `migrate()` durante la inicialización del bean (`initMethod = "migrate"`), antes de
      que el servidor Netty abra el puerto o `IndexOnStartupRunner` (`ApplicationRunner`) ejecute consultas.
    - Los adaptadores R2DBC declaran `@DependsOn("moduleSchemaMigrator")` igual que los JDBC, y `r2dbc-pool` no abre
      conexiones hasta la primera adquisición (verificado en LAB-134 D-3).
    - Se añade una prueba equivalente a `FlywayBeforePoolIntegrationTest` de LAB-134 que parte de una base vacía sin
      extensión `vector`, deja que `ModuleSchemaMigrator` la cree y escribe un `Vector` por R2DBC con `initial-size: 2`.
- **Selección de modo (`shoplab.persistence.mode`)**:
  - Adaptadores R2DBC (`R2dbcKnowledgeBaseAdapter`, `R2dbcDocumentCatalogAdapter`, `R2dbcEmbeddingStoreAdapter`,
    `R2dbcIndexingLockAdapter`, `R2dbcCatalogChunkStoreAdapter`):
    `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`
  - Adaptadores JDBC equivalentes en `..persistence.jdbc..` (`JdbcKnowledgeBaseAdapter`, `JdbcDocumentCatalogAdapter`,
    `JdbcEmbeddingStoreAdapter`, `JdbcIndexingLockAdapter`, `JdbcCatalogChunkStoreAdapter`):
    `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")`
  - Adaptadores JDBC de búsqueda en `..persistence.jdbc..` (`JdbcKnowledgeVectorSearchAdapter`,
    `JdbcProductVectorSearchAdapter`, `JdbcLexicalSearchAdapter`): siempre activos (sin `@ConditionalOnProperty`) hasta
    LAB-139.
- **Salud (`readiness`)**:
  - Con `ConnectionFactory` y `DataSource` presentes, ambos contribuidores de salud (`r2dbc` y `db`) existen en
    Actuator. `management.endpoint.health.group.readiness.include: readinessState,r2dbc,db` verifica ambos durante la
    convivencia (pasará a `readinessState,r2dbc` al retirar JDBC tras LAB-139).

## D-7. Dependencias, CVE `scram` 3.3, BlockHound y ArchUnit (LAB-134 + LAB-135)

- **Dependencias en `shoplab-retrieval-service/pom.xml`**:
  - Producción (del BOM de Spring Boot 4.1.2, sin `<version>`):
    - `org.springframework.boot:spring-boot-starter-data-r2dbc`
    - `org.postgresql:r2dbc-postgresql` (alcance `compile`: necesario para `io.r2dbc.postgresql.codec.Vector` en LAB-138
      y `PostgresqlConnection.cancelRequest()` en LAB-139)
    - `io.r2dbc:r2dbc-pool`
    - `io.r2dbc:r2dbc-proxy`
    - `org.springframework.boot:spring-boot-starter-opentelemetry` (métricas OTLP apagadas con
      `management.otlp.metrics.export.enabled: false`; sin declarar endpoint OTLP para no exportar trazas por defecto)
  - Fijación de seguridad (desviación LAB-134, `dependencyManagement`):
    - `com.ongres.scram:scram-client` y `com.ongres.scram:scram-common` en `<scram.version>3.3</scram.version>` por
      `CVE-2026-53712` (HIGH en Trivy).
  - Pruebas (del BOM de Spring Boot 4.1.2, ámbito `test`):
    - `org.springframework.boot:spring-boot-testcontainers`
    - `org.testcontainers:testcontainers-r2dbc`
    - `io.opentelemetry:opentelemetry-sdk-testing` (si se verifica trazado R2DBC `r2dbc.query`)
- **Base de pruebas reactivas (LAB-135)**:
  - `SharedPostgres` sigue siendo el contenedor singleton (`pgvector/pgvector:0.8.7-pg16`, `max_connections=600`).
  - `SharedPostgres.Initializer` se amplía para inyectar también `spring.r2dbc.url`, `spring.r2dbc.username` y
    `spring.r2dbc.password` para las pruebas existentes anotadas con `@PostgresTest`, y se introduce además la base
    estándar de LAB-135 (`TestDatabaseConfiguration` con `ConnectionFactoryOptionsBuilderCustomizer` preservando
    `spring.r2dbc.properties.schema: retrieval,public` + `ReactivePersistenceIntegrationTestBase` con
    `@ServiceConnection(type = {R2dbcConnectionDetails.class, JdbcConnectionDetails.class})` — o `R2dbcConnectionDetails`
    + `JdbcConnectionDetails` porque `DatabaseConfig` construye el `DataSource` desde `JdbcConnectionDetails` /
    `DataSourceProperties` y `ModuleSchemaMigrator` usa ese `DataSource`, sin `FlywayAutoConfiguration` ya que
    `spring.flyway.enabled=false`).
  - **Detalle clave verificado**: en `shoplab-retrieval-service`, `spring.flyway.enabled` es `false` porque migra
    `ModuleSchemaMigrator` sobre el `DataSource`. Por tanto, en `ReactivePersistenceIntegrationTestBase` el campo
    `@ServiceConnection` debe cubrir `R2dbcConnectionDetails` y `JdbcConnectionDetails` (este último alimenta el
    `DataSource` usado por `ModuleSchemaMigrator` y por los adaptadores JDBC de búsqueda/convivencia), mientras
    `DatabaseConfig` construye el `DataSource` a partir de `JdbcConnectionDetails` (con respaldo en
    `DataSourceProperties`). Así ninguna prueba nueva repite `@DynamicPropertySource`.
- **BlockHound**:
  - `HelpdeskBlockHoundIntegration` conserva sus dos permisos no JDBC existentes
    (`org.springframework.util.MimeTypeUtils#generateMultipartBoundary`,
    `kotlin.reflect.jvm.internal.impl.builtins.jvm.JvmBuiltInsPackageFragmentProvider#findPackage`) y añade únicamente el
    permiso documentado en LAB-135 para Linux:
    `sun.security.provider.NativePRNG$RandomIO#implNextBytes` (lectura de `/dev/urandom` en autenticación SCRAM de
    `r2dbc-postgresql` sobre el bucle de eventos).
  - Cero permisos JDBC y cero comodines, verificado con prueba unitaria sobre `HelpdeskBlockHoundIntegration` y prueba
    negativa de llamada JDBC real en `Schedulers.parallel()` (`BlockingOperationError`) + prueba positiva R2DBC.
- **ArchUnit (`ReactivePersistenceArchitectureRules`)**:
  - Se copia `ReactivePersistenceArchitectureRules` desde `shoplab-service-template` (LAB-135) a
    `com.shoplab.retrieval.architecture` y se invoca en `ArchitectureTests` con la sobrecarga transitoria:
    - `transitionalPackages`: `List.of("..infrastructure.out.persistence.jdbc..", "..shared.infrastructure.out.blocking..")`
    - `transitionalClassSimpleNames`: `List.of("DatabaseConfig", "SpringAiEmbeddingAdapter")`
  - Resultado: **todos** los nuevos adaptadores R2DBC en `com.shoplab.retrieval.infrastructure.out.persistence`, los casos
    de uso, el dominio y los controladores quedan bloqueados contra cualquier uso de `java.sql..`, `javax.sql..`,
    `org.springframework.jdbc..` y `BlockingCalls`.
  - Cuando LAB-139 migre búsqueda y retire `ChunkFilterSql` / `SpringAiEmbeddingAdapter` (y tras la release de
    convivencia se retire `..persistence.jdbc..` y `DatabaseConfig`), el servicio cambiará a
    `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway()` sin argumentos.

## D-8. Infraestructura (`shoplab-infra`) y entorno local (`shoplab-helpdesk`)

- **`shoplab-infra`**:
  - `apps/retrieval-service/base/kustomization.yaml` ya declara `R2DBC_URL=r2dbc:postgresql://postgres:5432/retrieval`
    (LAB-134).
  - Siguiendo ADR-0041 («El valor por defecto es `r2dbc`; antes de publicar la release, `shoplab-infra` fija `jdbc` en
    `dev`, de modo que activar es un solo commit»), se añade `SHOPLAB_PERSISTENCE_MODE=jdbc` en
    `apps/retrieval-service/base/kustomization.yaml` **antes** de fusionar y liberar `shoplab-retrieval-service`.
  - Así el despliegue automático de la nueva release en `dev` mantiene `jdbc` hasta que llegue su turno tras
    `eval → catalog → chat` y se complete LAB-139.
- **`shoplab-helpdesk`**:
  - `infra/docker-compose.yml` (`services.retrieval-service.environment`) declara hoy `POSTGRES_URL`, `POSTGRES_USER` y
    `POSTGRES_PASSWORD`, pero **no** `R2DBC_URL`.
  - Se añade `R2DBC_URL: r2dbc:postgresql://postgres:5432/retrieval` (y opcionalmente
    `SHOPLAB_PERSISTENCE_MODE: ${SHOPLAB_RETRIEVAL_PERSISTENCE_MODE:-r2dbc}` con defecto `r2dbc`) para que `make up`
    arranque `retrieval-service` en local con R2DBC, Ollama y `bge-m3`.

## D-9. Qué no se hace en LAB-138

- No se migran a R2DBC la búsqueda vectorial ni la búsqueda léxica/híbrida ni `ChunkFilterSql` ni
  `SpringAiEmbeddingAdapter` ni `PostgresqlConnection.cancelRequest()` (alcance de LAB-139).
- No se modifican migraciones Flyway (`V1`–`V8`), ni `shoplab-contracts`, ni `frontend/` (LAB-25), ni `ingest/`.
- No se activa `r2dbc` en `dev` (permanece en `jdbc` hasta el orden de activación de ADR-0041 y LAB-139).
- No se miden SLO globales de carga ni latencias extremo a extremo del chat (LAB-141); aquí solo se mide la comparación
  del lote de 500 chunks exigida por el criterio de aceptación de LAB-138.
