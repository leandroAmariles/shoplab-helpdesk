# Research: LAB-138

Comprobado el 2026-12-21 contra `origin/main` de `shoplab-retrieval-service` (`820bfa0`, Spring Boot 4.1.2, versión
`0.5.1`), `shoplab-service-template` (`5094189`, tras LAB-134 y LAB-135), `shoplab-infra` (`c0bb8e1`, `R2DBC_URL` ya
declarada en `apps/retrieval-service/base/kustomization.yaml`), `shoplab-helpdesk` (`760ea61`, `Makefile`) y el bytecode
de `org.postgresql:r2dbc-postgresql:1.1.3.RELEASE` y `org.springframework.boot:spring-boot-jdbc:4.1.2` en caché local.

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
  - Además, `JdbcLexicalSearchAdapter` (`LexicalSearchPort`) invoca los métodos estáticos de paquete
    `JdbcEmbeddingStoreAdapter.mapFilteredSearchResult(ResultSet)` y `JdbcCatalogChunkStoreAdapter.mapSearchResult(ResultSet)`
    y comparte `ChunkFilterSql` (que depende de `org.springframework.jdbc.core.namedparam.MapSqlParameterSource`,
    LAB-139); y `SpringAiEmbeddingAdapter` usa `BlockingCalls` porque `EmbeddingModel` de Spring AI 2.0 es síncrono.
- **Decisión confirmada por el coordinador**:
  - Separar los puertos de búsqueda en LAB-138:
    - Extraer `KnowledgeVectorSearchPort` (`search(...)` + `hasChunksFromOtherModels`) consumido por
      `SearchChunksUseCase`.
    - Extraer `ProductVectorSearchPort` (`searchProducts(...)`) consumido por `SearchProductsUseCase`.
    - Conservar `EmbeddingStorePort` únicamente con las operaciones de indexado (`DocumentEmbedder`) y
      `CatalogChunkStorePort` únicamente con las operaciones de escritura y `catalog_sync_run` (`SyncCatalogUseCase` y
      `GetCatalogSyncStatusUseCase`).
  - Mover todos los adaptadores JDBC existentes, los nuevos adaptadores JDBC de búsqueda
    (`JdbcKnowledgeVectorSearchAdapter` con `mapFilteredSearchResult`, `JdbcProductVectorSearchAdapter` con
    `mapSearchResult`), `JdbcLexicalSearchAdapter`, `ChunkFilterSql` y `VectorLiteral` al subpaquete aislado
    `com.shoplab.retrieval.infrastructure.out.persistence.jdbc` (conservando en el mismo paquete `..jdbc..` los dos
    mapeadores estáticos usados por `JdbcLexicalSearchAdapter`).
  - Crear los 5 adaptadores R2DBC de LAB-138 directamente en `com.shoplab.retrieval.infrastructure.out.persistence`
    (sin ninguna dependencia JDBC ni `BlockingCalls`):
    1. `R2dbcKnowledgeBaseAdapter` (`KnowledgeBasePort`)
    2. `R2dbcDocumentCatalogAdapter` (`DocumentCatalogPort`)
    3. `R2dbcEmbeddingStoreAdapter` (`EmbeddingStorePort`)
    4. `R2dbcIndexingLockAdapter` (`IndexingLockPort`)
    5. `R2dbcCatalogChunkStoreAdapter` (`CatalogChunkStorePort`)
- **Límite explícito con LAB-139 (decidido por el coordinador)**: quedan fuera de LAB-138 y pasan a **LAB-139** (el
  coordinador añadirá una nota a LAB-139 en Jira):
  - Migración a R2DBC de `KnowledgeVectorSearchPort`, `ProductVectorSearchPort` y `LexicalSearchPort` (incluidos
    `SET LOCAL hnsw.iterative_scan`, `SET LOCAL statement_timeout`, `PostgresqlConnection.cancelRequest()` y la prueba
    de plan HNSW).
  - Paso de `JdbcKnowledgeVectorSearchAdapter`, `JdbcProductVectorSearchAdapter` y `JdbcLexicalSearchAdapter` de beans
    siempre activos (en LAB-138) a beans condicionales (`@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")`)
    en LAB-139 para conservar la vuelta atrás de una release.
  - Reemplazo de `ChunkFilterSql` (`spring-jdbc`) y resolución de `SpringAiEmbeddingAdapter` (uso de `BlockingCalls`).
  - Activación de `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway()` sin exclusiones transitorias (solo
    posible tras LAB-139 y la retirada de los adaptadores JDBC de convivencia).

## D-2. Codificación de pgvector, nulos y escritura por lotes (`Statement.add()` / `unnest`) en `r2dbc-postgresql` 1.1.3

- **Hallazgo verificado en el bytecode de `r2dbc-postgresql-1.1.3.RELEASE.jar`**:
  - `io.r2dbc.postgresql.codec.VectorCodec` implementa `Codec<Vector>`:
    - `canEncode(Object)` devuelve `true` para `io.r2dbc.postgresql.codec.Vector` (`Vector.of(float[])`).
    - `canEncodeNull(Class<?>)` devuelve `true` para `Vector.class`, `float[].class` y `Float[].class`.
    - `encode(Object, int)` usa **`Format.FORMAT_BINARY`** (`VectorCodec.encodeBinary(ByteBuf, float[])`): envía
      4 100 bytes binarios para 1 024 floats (cabecera de 4 bytes + 1 024 × 4 bytes IEEE 754) con el OID real del tipo
      `vector`, evitando construir y analizar cadenas de ~10 KB como hacía `VectorLiteral` + `::public.vector`.
  - `io.r2dbc.postgresql.codec.VectorFloatCodec` codifica `float[]` también en binario, pero `canEncodeNull` devuelve
    `false`.
  - **Precisión sobre ADR-0041**: ADR-0041 menciona «`float[]`, o el tipo `Vector` para nulos». En LAB-138 se precisa
    usar `io.r2dbc.postgresql.codec.Vector.of(float[])` para **todos** los enlaces de vectores (y
    `bindNull(idx, Vector.class)` para nulos) porque selecciona inequívocamente `VectorCodec` en `FORMAT_BINARY` sin
    ningún riesgo de ambigüedad con `FloatArrayCodec` (`real[]`) ni necesidad de cast `::public.vector` en SQL.
  - **Nulos en `Statement.bind`**: a diferencia de `PreparedStatement.setString(i, null)` en JDBC, `Statement.bind(i, null)`
    en R2DBC lanza `IllegalArgumentException` síncrono. En `R2dbcKnowledgeBaseAdapter`, cualquier documento cuyo nombre
    no comience por `shipping-|returns-|warranty-|payments-|privacy-` (p. ej. los subidos desde LAB-25) produce
    `topic == null` y `docType == null`, y `chunk.section()` también puede ser `null`. Por tanto, `topic`, `type` y
    `section` **deben** enlazarse con `bindNull(idx, String.class)` cuando sean `null` para que `jsonb_strip_nulls`
    genere exactamente el mismo `jsonb` que JDBC.
  - `io.r2dbc.postgresql.PostgresqlStatement#add()` valida el `Binding` actual y añade un nuevo `Binding` vacío a la
    cola `ArrayDeque<Binding>`. Por tanto, en un bucle sobre `batch`:
    - Para cada fila `i` (`0 .. batch.size() - 1`): si `i > 0`, invocar `statement.add()` **antes** de enlazar los
      parámetros de la fila `i` (nunca dejar un `add()` colgando tras la última fila).
    - El `Statement` se crea con placeholders posicionales de PostgreSQL (`$1`, `$2`, ...) sobre la conexión activa de
      la transacción mediante `databaseClient.inConnectionMany(connection -> ...)` (o `inConnection`), participando en
      la transacción de `TransactionalOperator`.
    - Al ejecutar `Flux.from(statement.execute()).flatMap(result -> Mono.from(result.getRowsUpdated()))`, PostgreSQL
      pipelina todos los `Bind`/`Execute` del sublote sobre una sola conexión y devuelve un `Result` (con su
      `rowsUpdated`) por cada fila enlazada.
- **Tamaños de lote (invariantes conservados)**:
  - `R2dbcKnowledgeBaseAdapter.BATCH_SIZE = 500` (inserción de chunks de texto en `retrieval.chunk`).
  - `R2dbcEmbeddingStoreAdapter.BATCH_SIZE = 500` (actualización de vectores en `retrieval.chunk`).
  - `R2dbcCatalogChunkStoreAdapter.BATCH_SIZE = 200` (upsert de chunks de producto en `retrieval.chunk`).
  - Cualquier entrada superior al tamaño de lote se particiona en sublotes secuenciales (`Flux.fromIterable(batches).concatMap(...)`)
    de tamaño `<= BATCH_SIZE` dentro de la misma transacción.
- **Diseño y regla de decisión de la comparación de 500 chunks frente a JDBC (decidido por el coordinador)**:
  - **Qué se mide**: `saveEmbeddings` completo de cada adaptador (transacción + `FOR UPDATE` + escritura de 500 vectores
    de 1 024 dimensiones + `INDEXED`) sobre el mismo documento (restablecido a `PENDING` y sin vectores antes de cada
    medición, o sobre documentos equivalentes idénticos). Mide la operación real de cada adaptador del puerto (en JDBC
    incluye el salto a `boundedElastic` vía `BlockingCalls`, igual que en producción).
  - **Cómo se instancia el adaptador JDBC**: en el contexto por defecto (`shoplab.persistence.mode=r2dbc`) el bean
    `JdbcEmbeddingStoreAdapter` no existe (`@ConditionalOnProperty`). La prueba `BatchVectorWriteComparisonIntegrationTests`
    lo construye a mano con `new JdbcEmbeddingStoreAdapter(jdbcTemplate, transactionTemplate)` (constructor público).
  - **Criterio en CI vs evidencia local (`validation.md`)**:
    - En **CI** (`./mvnw verify`): calentamiento previo (p. ej. 2 iteraciones descartadas por adaptador) seguido de
      `>= 5` mediciones intercaladas (`R2DBC`, `JDBC`, ...), verificando: (1) integridad bit a bit de los 500 vectores y
      estado `INDEXED`; y (2) aserción con tolerancia documentada **`mediana R2DBC <= 1,25 × mediana JDBC`** para evitar
      falsos negativos por ruido de CPU en runners compartidos, imprimiendo las duraciones en consola.
    - En **local** (`validation.md`): evidencia estricta **`mediana R2DBC <= mediana JDBC`** con **`>= 7` iteraciones**
      medidas tras calentamiento, tabuladas en `validation.md`.
  - **Plan B adoptado (decisión del usuario, 29-12-2026)**: con `Statement.add()` por fila R2DBC perdía en local
    (≈ 1,7× el tiempo de JDBC), así que `saveEmbeddings` escribe los vectores con **una sentencia por sublote**
    `UPDATE retrieval.chunk c SET embedding = v.embedding, embedding_model = $3 FROM unnest($1::uuid[], $2::vector[]) AS v(id, embedding) WHERE c.id = v.id`,
    enlazando `UUID[]` y `io.r2dbc.postgresql.codec.Vector[]` (el códec binario de arrays de `r2dbc-postgresql` 1.1.3
    codifica `Vector[]`). Se conservan el tamaño de sublote (`<= 500`), la transacción corta con `FOR UPDATE` +
    comprobación de `updated_at` + `INDEXED`, y se comprueba `rowsUpdated == tamaño del sublote` (un chunk
    desaparecido o repetido actualiza menos filas: `setRollbackOnly()` y `false`). El criterio de Jira pasa de
    «`Statement.add()`/`bind` por fila» a «igual o menos tiempo que JDBC»; `Statement.add()` se conserva en la
    inserción de chunks de conocimiento y en el upsert de catálogo.
  - **Medición que motivó la decisión** (local, 500 chunks × 1 024 dimensiones, mismo documento y base, alternando
    adaptadores, 2 calentamientos; medianas en ms):

    | Variante | Corrida 1 (7 m.) | Corrida 2 (9 m.) | Corrida 3 (9 m.) | Razón vs JDBC |
    |---|---|---|---|---|
    | JDBC (`batchUpdate`) | 503 | 418 | 426 | 1,00 |
    | R2DBC `Statement.add()` ×500 (diseño original) | 792 | 746 | 694 | ≈ 1,6–1,8 |
    | R2DBC `unnest` con `Vector[]` (experimento, pool de la app + proxy) | 321 | 323 | — | ≈ 0,76 |

    Descartado como causa (ninguno cambia el resultado): proxy de observación (pool sin proxy 722 / 710 ms), tamaño de
    lote (100 frente a 500: 694–781 ms), binario frente a texto (747–834 ms) y `add()` frente a una ejecución por fila
    (725–807 ms). El sobrecoste es de sentencias individuales del driver.
  - **Medición con la implementación adoptada** (prueba de CI `BatchVectorWriteComparisonIntegrationTests`, 7 muestras;
    medianas en ms con otra carga en la máquina, por eso JDBC sale más lento que arriba): R2DBC 368 / 406 / 302 / 276
    frente a JDBC 768 / 860 / 736 / 623, razón 0,41–0,48.

## D-3. Guardado atómico por documento (ADR-0017) y liberación temprana de conexiones del pool

- **No retención de conexiones en `findDocuments` y `listDocuments`**:
  - Un `Flux` de R2DBC retiene su conexión del pool hasta que el consumidor completa o cancela. Si
    `R2dbcEmbeddingStoreAdapter.findDocuments` mantuviera abierta la consulta de cabeceras mientras `DocumentEmbedder`
    ejecuta `concatMap(process)` (llamadas a Ollama/LiteLLM de varios segundos por documento), una conexión quedaría
    ocupada toda la corrida (con `max-size: 10` y `max-acquire-time: 5s`, el margen es reducido). Lo mismo ocurriría en
    `R2dbcDocumentCatalogAdapter.listDocuments` frente a un cliente HTTP lento.
  - **Decisión**:
    - `R2dbcEmbeddingStoreAdapter.findDocuments` materializa las cabeceras de documentos con `.collectList()` (cerrando
      de inmediato la conexión) y luego aplica `.flatMapMany(Flux::fromIterable).concatMap(this::withChunks)` (donde
      cada `withChunks` también cierra su consulta antes de emitir `PendingDocument`).
    - `R2dbcDocumentCatalogAdapter.listDocuments` materializa la lista de resúmenes con `.collectList().flatMapMany(Flux::fromIterable)`
      (consistente además con `ListDocumentsUseCase`, que ya hace `collectList()` para contar métricas por estado).
    - Ambas conductas se verifican en pruebas dedicadas confirmando `r2dbc.pool.acquired == 0` con un consumidor
      pausado/lento.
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
       - Actualiza `retrieval.chunk` en sublotes `<= 500` con una sola sentencia por sublote
         `UPDATE retrieval.chunk c SET embedding = v.embedding, embedding_model = $3 FROM unnest($1::uuid[], $2::vector[]) AS v(id, embedding) WHERE c.id = v.id`,
         enlazando `bind(0, UUID[])`, `bind(1, Vector[])` (`Vector.of(vector.vector())`) y `bind(2, model)`.
       - Comprueba que el `rowsUpdated` del sublote es igual a su tamaño (si algún chunk desapareció o está repetido,
         llama a `status.setRollbackOnly()` y devuelve `Mono.just(false)`).
       - Ejecuta `UPDATE retrieval.document SET index_status = 'INDEXED', index_error = NULL, indexed_at = now() WHERE id = $1`
         y devuelve `Mono.just(true)`.
    3. Fuera de `transactionalOperator.execute(...)` (para que cualquier error técnico haga rollback antes de traducir),
       traduce `DataAccessException`, `R2dbcException` y `TransactionException` a
       `TechnicalException(ResponseCodeEnum.DATABASE_UNAVAILABLE, error)`.
  - `R2dbcEmbeddingStoreAdapter.markFailed(document, reason)`:
    - Ejecuta `UPDATE retrieval.document SET index_status = 'ERROR', index_error = $1, indexed_at = NULL WHERE id = $2 AND updated_at = $3`
      enlazando `OffsetDateTime.ofInstant(document.version(), ZoneOffset.UTC)`. No toca `retrieval.chunk`.

## D-4. Arriendo de `indexing_lock` (ADR-0033), `SmartLifecycle` sin `.block()` y concurrencia real

- **SQL sobre `retrieval.indexing_lock` (reloj exclusivo de PostgreSQL)**:
  - `ACQUIRE`:
    ```sql
    INSERT INTO retrieval.indexing_lock AS held (name, owner, locked_until)
    VALUES ($1, $2, now() + make_interval(secs => $3))
    ON CONFLICT (name) DO UPDATE SET owner = excluded.owner, locked_until = excluded.locked_until
    WHERE held.locked_until < now()
    ```
    (`rowsUpdated == 1L` indica adquisición exitosa; `0L` indica arriendo vigente de otro titular.)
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
- **TTL del arriendo (`CatalogProperties.lockTtl`)**:
  - `CatalogProperties.lockTtl` (`90s`, mínimo 30 s) existe hoy en la configuración pero ningún adaptador la lee
    (`JdbcIndexingLockAdapter` usa `DEFAULT_LEASE = Duration.ofSeconds(90)`).
  - **Decisión**: se deja `CatalogProperties.lockTtl` **sin cablear** en LAB-138 para no modificar el comportamiento ni
    ampliar alcance; `R2dbcIndexingLockAdapter` usa `DEFAULT_LEASE = Duration.ofSeconds(90)` en su constructor
    `@Autowired` y conserva el constructor público `R2dbcIndexingLockAdapter(DatabaseClient databaseClient, Duration lease)`
    (empleado por las pruebas de expiración de TTL corto).
- **Liberación en parada ordenada con `SmartLifecycle` sin `.block()`**:
  - `JdbcIndexingLockAdapter` usaba `@PreDestroy` síncrono. En R2DBC no se permite `.block()` en producción
    (`reactive-programming.md`), y `.subscribe()` en `@PreDestroy` competiría con el cierre del `ConnectionPool`.
  - **Decisión**: `R2dbcIndexingLockAdapter` implementa `SmartLifecycle`:
    - Mantiene un `AtomicBoolean running = new AtomicBoolean(false)`: `start()` la pone en `true` e `isRunning()`
      devuelve `running.get()` (requisito imprescindible de Spring para que invoque `stop(Runnable)` al cerrar el
      contexto).
    - `getPhase()` devuelve `Integer.MAX_VALUE - 100` para ejecutarse **antes** de que Spring cierre
      `ConnectionFactory` / `ConnectionPool`.
    - `stop(Runnable callback)` marca `running.set(false)`, libera de forma reactiva todos los `HeldLock` en `held`
      con `timeout(Duration.ofSeconds(5))`, absorbiendo errores (`onErrorResume`) y llamando siempre a `callback.run()`
      en `doFinally`, con **cero `.block()`**.
    - **Matiz documentado sobre la fase**: `Integer.MAX_VALUE - 100` se ejecuta tras el apagado ordenado del servidor
      web (`Integer.MAX_VALUE`), que solo espera a las peticiones HTTP en vuelo. Una sincronización de catálogo lanzada
      en segundo plano (`subscribe()` sin petición activa) podría seguir unos instantes con el arriendo ya liberado; es
      la misma limitación que ya tenía `@PreDestroy` en JDBC y sigue protegida por `renew` y `updated_at`.
    - La prueba de parada ordenada en `R2dbcIndexingLockAdapterIntegrationTests` cierra un **contexto de Spring real**
      (no llama a `stop` a mano) y verifica que la fila desaparece de `retrieval.indexing_lock`.
- **Prueba de concurrencia real con dos suscriptores paralelos**:
  - A diferencia de la prueba heredada `IndexingAcrossInstancesIntegrationTest` (que anida la segunda instancia dentro
    del primer lote con `.block()`), `R2dbcIndexingLockAdapterIntegrationTests` prueba concurrencia real:
    1. Nivel adaptador: dos suscripciones a `tryAcquire` lanzadas en `Schedulers.parallel()` y sincronizadas con una
       barrera (`CountDownLatch` / `CyclicBarrier`) -> exactamente 1 obtiene token y la otra completa vacía.
    2. Nivel flujo de indexado (`DocumentEmbedder`): dos suscriptores concurrentes sobre `DocumentEmbedder.run(PENDING)`
       lanzados en `Schedulers.parallel()` sincronizados con barrera, usando un `EmbeddingPort` instrumentado que espera
       lo suficiente (p. ej. `Mono.delay` o `Sinks.One`) para garantizar que ambos entran en `tryAcquire` a la vez y
       registra `AtomicInteger active` / `AtomicInteger maxConcurrent` -> `maxConcurrent == 1`, uno indexa y renueva
       antes de cada lote y el otro devuelve `IndexingSummary.skippedRun()`.

## D-5. Sincronización del catálogo con `Flux.expand` y renovación por lote (`SyncCatalogUseCase` + `R2dbcCatalogChunkStoreAdapter`)

- **Estado real del código actual (`SyncCatalogUseCase`)**:
  - `SyncCatalogUseCase` **ya es secuencial** (la página `N + 1` no se pide hasta terminar `N`) y **ya renueva el
    arriendo antes de cada página** (`processPage`).
  - Lo realmente nuevo que aporta LAB-138 es:
    1. Sustituir la recursión de `Mono` (`processPage -> processFetchedPage -> processPage(page + 1)`) por un **`Flux`
       con `expand` sobre `SyncProgress`** (más seguro que `Flux.range(...).concatMap(...).takeUntil(...)`, que puede
       construir de forma ansiosa el `Mono` de `fetchPage` antes de comprobar la condición de parada). Con `expand`, la
       invocación de `catalogClient.fetchPage(page + 1, pageSize)` solo ocurre cuando el estado resultante de procesar y
       persistir la página `page` indica `!completedAllPages && !reachedCap`.
    2. Añadir **renovación del arriendo `catalog_sync` antes de cada lote de 64 embeddings** en `embedAndSaveBatches`
       (hoy solo renueva por página de 200 productos, que son hasta 4 lotes de embeddings); si `renew` devuelve `false`,
       aborta sin escribir más chunks.
    3. Retirar `subscribeOn(Schedulers.boundedElastic())` de `startBackgroundRun` (ya no es necesario para persistencia
       R2DBC; nota explícita: `executeSync` seguirá llamando a `SpringAiEmbeddingAdapter`, que aún salta a
       `boundedElastic` para el cliente síncrono de Spring AI hasta que LAB-139 lo resuelva — M2).
  - La prueba de contrapresión en `SyncCatalogUseCaseTests` cuenta **invocaciones reales** a `catalogClient.fetchPage(...)`
    (no solo suscripciones), verificando que `fetchPage(N + 1)` nunca se invoca antes de completarse
    `upsertProductChunks` y `updateSyncProgress` de la página `N`.
- **SQL específico de `R2dbcCatalogChunkStoreAdapter`**:
  - `findExistingHashes(List<String> productIds, String embeddingModel)`: si `productIds.isEmpty()` devuelve
    `Mono.just(Map.of())`. Usa `WHERE source_type = 'PRODUCT' AND external_id = ANY($1) AND embedding IS NOT NULL AND embedding_model = $2`
    enlazando `productIds.toArray(String[]::new)`.
  - `touchSyncRunId(List<String> productIds, UUID runId)`: si `productIds.isEmpty()` devuelve `Mono.just(0)`. Usa
    `UPDATE retrieval.chunk SET sync_run_id = $1 WHERE source_type = 'PRODUCT' AND external_id = ANY($2)`.
  - `upsertProductChunks`: si `chunks.isEmpty()` devuelve `Mono.just(0)`. Valida `requireExpectedDimensions(chunks)`
    antes de abrir transacción. Dentro de `transactionalOperator`, particiona en sublotes `<= 200` y ejecuta
    `UPSERT_PRODUCT_CHUNK` con `Statement.bind(...)` + `Statement.add()` (solo para `i > 0`), enlazando el vector como
    `Vector.of(item.vector())` (sin `::public.vector`) y `metadata` como `String` con `CAST($5 AS jsonb)`.
  - `createSyncRun`: `max_products` puede ser `null` -> `bindNull("maxProducts", Integer.class)`.
  - `failSyncRun`: `error_code` y `error_detail` pueden ser `null` -> `bindNull(..., String.class)`.

## D-6. Convivencia dual `shoplab.persistence.mode=jdbc|r2dbc`, `DatabaseConfig` en producción y Flyway

- **Hallazgo verificado en bytecode de `spring-boot-jdbc-4.1.2.jar` (`DataSourceAutoConfiguration`)**:
  - `DataSourceAutoConfiguration` lleva `@ConditionalOnMissingBean(type = "io.r2dbc.spi.ConnectionFactory")` y es la
    clase que declara `@EnableConfigurationProperties(DataSourceProperties.class)` y registra
    `PropertiesJdbcConnectionDetails`.
  - Con `ConnectionFactory` presente en producción (sin `@ServiceConnection`), **no existen ni `DataSourceProperties`
    ni `JdbcConnectionDetails`** a menos que `DatabaseConfig` los registre por sí mismo.
- **Decisión para `DatabaseConfig`**:
  - Anotar `DatabaseConfig` con `@EnableConfigurationProperties(DataSourceProperties.class)` (de
    `org.springframework.boot.jdbc.autoconfigure.DataSourceProperties`) y recibir
    `ObjectProvider<JdbcConnectionDetails>` en el `@Bean DataSource`:
    - Si `JdbcConnectionDetails` está presente (pruebas con `@ServiceConnection`), construye `HikariDataSource` con su
      URL/usuario/contraseña.
    - Si está ausente (producción y pruebas sin `@ServiceConnection`), lo construye desde `DataSourceProperties`
      (`spring.datasource.*`).
  - Declarar explícitamente `JdbcTemplate`, `DataSourceTransactionManager` (`PlatformTransactionManager`),
    `TransactionTemplate` y `ModuleSchemaMigrator` (`@Bean(initMethod = "migrate")`).
  - Añadir una prueba de integración que arranque el contexto **sin `@ServiceConnection`** (propiedades `spring.datasource.*`
    y `spring.r2dbc.*` como en producción) verificando que `DataSource`, `ModuleSchemaMigrator`, `ConnectionFactory` y los
    adaptadores arrancan correctamente.
- **Coexistencia de gestores de transacción y orden Flyway**:
  - `R2dbcTransactionManager` (`ReactiveTransactionManager`) y `DataSourceTransactionManager`
    (`PlatformTransactionManager`) conviven sin colisión porque los adaptadores inyectan `TransactionalOperator` (R2DBC)
    o `TransactionTemplate` (JDBC) por constructor y nunca usan `@Transactional` sin calificador.
  - `ModuleSchemaMigrator` corre como `initMethod = "migrate"` en creación de contexto; los adaptadores declaran
    `@DependsOn("moduleSchemaMigrator")`, y `FlywayBeforePoolIntegrationTests` valida sobre una base vacía sin
    extensión `vector` que la migración termina antes de abrirse conexiones del pool R2DBC (`initial-size: 2`).
- **Selección de modo (`shoplab.persistence.mode`)**:
  - Los 5 adaptadores R2DBC en `..persistence`:
    `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`.
  - Los 5 adaptadores JDBC equivalentes en `..persistence.jdbc`:
    `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")`.
  - Los 3 adaptadores JDBC de búsqueda en `..persistence.jdbc` (`JdbcKnowledgeVectorSearchAdapter`,
    `JdbcProductVectorSearchAdapter`, `JdbcLexicalSearchAdapter`): siempre activos en LAB-138; pasarán a condicionales
    (`havingValue = "jdbc"`) en LAB-139.
- **Salud (`readiness`)**:
  - `management.endpoint.health.group.readiness.include: readinessState,r2dbc,db` mientras convivan `ConnectionFactory` y
    `DataSource` (pasará a `readinessState,r2dbc` al retirar JDBC tras LAB-139).

## D-7. Dependencias, observabilidad, CVE `scram` 3.3, BlockHound y ArchUnit (LAB-134 + LAB-135)

- **Dependencias en `shoplab-retrieval-service/pom.xml` (decidido por el coordinador)**:
  - Producción (BOM 4.1.2, sin `<version>`): `spring-boot-starter-data-r2dbc`, `org.postgresql:r2dbc-postgresql`
    (alcance `compile`), `io.r2dbc:r2dbc-pool`, `io.r2dbc:r2dbc-proxy` y `spring-boot-starter-opentelemetry`
    (`management.otlp.metrics.export.enabled: false`; sin declarar endpoint OTLP).
  - **Motivo (decidido por el coordinador)**: la plantilla fija el stack R2DBC estándar (LAB-134 SC-003) para que migrar
    un servicio no exija decidir nada (unificado al alza en todos los servicios, incluido `eval-service` en LAB-136);
    `retrieval-service` además lo necesita para desenvolver proxy y pool en `PostgresqlConnection.cancelRequest()`
    (LAB-139, ver `specs/LAB-134-r2dbc-service-template/research.md`), evitando introducir el proxy más tarde.
  - Fijación de seguridad (desviación LAB-134): `com.ongres.scram:scram-client` y `scram-common` en `3.3`
    (`CVE-2026-53712`).
  - Pruebas (BOM 4.1.2, ámbito `test`): `spring-boot-testcontainers`, `testcontainers-r2dbc` e
    `io.opentelemetry:opentelemetry-sdk-testing` (usada en `R2dbcObservabilityAndCorrelationIntegrationTests` para
    verificar spans `query` de `r2dbc-proxy`).
- **Observabilidad y correlación con OpenTelemetry**:
  - `retrieval-service` maneja hoy `traceparent` manualmente (`RequestIdFilter` y el filtro `WebClient` de
    `CatalogConfiguration`). Al entrar `spring-boot-starter-opentelemetry`, `WebClient` autoinstrumentado puede emitir
    su propia cabecera `traceparent`.
  - Se añade `R2dbcObservabilityAndCorrelationIntegrationTests` para verificar: (1) emisión real de spans `query` de `r2dbc-proxy`
    con `InMemorySpanExporter` (muestreo `1.0` en la prueba); (2) hacia `catalog-service` (WireMock) sale exactamente
    **una** cabecera `traceparent` (ajustando el filtro manual de `CatalogConfiguration` si fuera necesario para no
    duplicarla); y (3) `requestId` sigue presente en el MDC tras cruzar operadores R2DBC.
- **Base de pruebas reactivas y presupuesto de conexiones (LAB-135)**:
  - `SharedPostgres` (`pgvector/pgvector:0.8.7-pg16`, `MAX_CONNECTIONS = 600`) ahora atiende Hikari y el pool R2DBC por
    cada contexto de Spring. Para no agotar conexiones, `SharedPostgres.Initializer` fija `spring.r2dbc.pool.max-size=3`
    (además de `spring.r2dbc.url/username/password`) y en verificación se revisa el número de contextos abiertos.
  - `TestDatabaseConfiguration` copia `R2dbcProperties.getProperties()` vía `ConnectionFactoryOptionsBuilderCustomizer`
    (preservando `schema: retrieval,public`) y `ReactivePersistenceIntegrationTestBase` declara el campo estático
    `@ServiceConnection(type = {R2dbcConnectionDetails.class, JdbcConnectionDetails.class})`.
- **BlockHound**:
  - `HelpdeskBlockHoundIntegration` conserva sus dos permisos no JDBC existentes (`MimeTypeUtils#generateMultipartBoundary`,
    `JvmBuiltInsPackageFragmentProvider#findPackage`) y añade únicamente `sun.security.provider.NativePRNG$RandomIO#implNextBytes`
    (LAB-135, SCRAM en Linux).
  - **Advertencia explícita**: `RequestIdFilter.newRequestId()` evita `UUID.randomUUID()` precisamente para no bloquear
    el bucle de eventos; permitir `NativePRNG$RandomIO#implNextBytes` debilita esa detección para futuros usos de
    `UUID.randomUUID()`, por lo que este permiso **no debe ampliarse** ni deben introducirse llamadas a
    `UUID.randomUUID()` en rutas reactivas.
  - Cero permisos JDBC y cero comodines, verificado con prueba unitaria sobre `HelpdeskBlockHoundIntegration`, prueba
    negativa JDBC real en `Schedulers.parallel()` (`BlockingOperationError`) y prueba positiva R2DBC.
- **ArchUnit**:
  - Dos reglas en `ArchitectureTests`:
    1. `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(List.of("..infrastructure.out.persistence.jdbc..", "..shared.infrastructure.out.blocking.."), List.of("DatabaseConfig", "SpringAiEmbeddingAdapter"))`
       (adoptada de LAB-135).
    2. Regla propia: ninguna clase fuera de `..infrastructure.out.persistence.jdbc..` puede depender de
       `..infrastructure.out.persistence.jdbc..` (cierra cualquier filtración de `VectorLiteral` u otros helpers JDBC
       hacia los adaptadores R2DBC o el cableado).
  - **Reconocimiento explícito de desviación temporal frente a ADR-0041 §5**: ADR-0041 §5 establece que `BlockingCalls`
    permanece «solo en el adaptador JDBC» durante la convivencia. En `retrieval-service`, `SpringAiEmbeddingAdapter`
    (adaptador de embeddings, no de persistencia) mantiene temporalmente `BlockingCalls` hasta **LAB-139** (decidido
    por el coordinador; el coordinador añadirá la nota correspondiente a LAB-139 en Jira). Al completarse LAB-139 y
    retirarse JDBC, `BlockingCalls` desaparece y se activa `noJdbcOutsideFlyway()` sin argumentos.

## D-8. Infraestructura (`shoplab-infra`) y entorno local (`shoplab-helpdesk`)

- **`shoplab-infra`**:
  - `apps/retrieval-service/base/kustomization.yaml` ya declara `R2DBC_URL=r2dbc:postgresql://postgres:5432/retrieval`
    (LAB-134).
  - Siguiendo ADR-0041, se añade `SHOPLAB_PERSISTENCE_MODE=jdbc` en `apps/retrieval-service/base/kustomization.yaml`
    **antes** de fusionar y liberar `shoplab-retrieval-service`.
  - **Nota de `readiness` en `dev`**: al incluirse `r2dbc` en `management.endpoint.health.group.readiness.include`
    también en modo `jdbc`, el pool R2DBC debe conectar correctamente en `dev` usando `R2DBC_URL` (ya declarada en
    LAB-134) y `POSTGRES_PASSWORD`; se dejará comprobado en `validation.md`.
- **`shoplab-helpdesk` (`make up-all` vs `make up`)**:
  - Comprobado en `Makefile:64-72`: `make up` levanta PostgreSQL + Ollama y el **clúster local de `dev`**
    (`shoplab-infra`), que correrá `retrieval-service` en modo **`jdbc`** por el pin de `shoplab-infra` hasta LAB-142
    (no se salta el pin). El entorno completo con Docker Compose es **`make up-all`**.
  - **Decisión del coordinador**: la verificación local de LAB-138 (Ollama + `bge-m3` con `retrieval-service` en modo
    `r2dbc`) se realiza con **`make up-all`**.
  - **Invariante de commit en `shoplab-helpdesk/infra/docker-compose.yml`**: la imagen actual (`v0.5.1`) ignora
    `R2DBC_URL`; por tanto, añadir `R2DBC_URL: r2dbc:postgresql://postgres:5432/retrieval` (y
    `SHOPLAB_PERSISTENCE_MODE: ${SHOPLAB_RETRIEVAL_PERSISTENCE_MODE:-r2dbc}`) y actualizar `RETRIEVAL_IMAGE` al tag de
    la nueva release deben ir **en el mismo commit**.

## D-9. Qué no se hace en LAB-138

- No se migran a R2DBC la búsqueda vectorial ni la búsqueda léxica/híbrida ni `ChunkFilterSql` ni
  `SpringAiEmbeddingAdapter` ni `PostgresqlConnection.cancelRequest()` (pasan a LAB-139).
- No se cablea `CatalogProperties.lockTtl` (se mantiene el comportamiento actual con 90 s por defecto).
- No se modifican migraciones Flyway (`V1`–`V8`), ni `shoplab-contracts`, ni `frontend/` (LAB-25), ni `ingest/`.
- No se activa `r2dbc` en `dev` ni en `make up` (permanecen en `jdbc` hasta el orden de activación de ADR-0041 / LAB-142).
- No se miden SLO globales de carga ni latencias extremo a extremo del chat (LAB-141).
