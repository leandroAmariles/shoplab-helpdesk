# Research: LAB-139

Comprobado el 2026-12-29 contra `origin/main` de `shoplab-retrieval-service` (`767a79c`, tras LAB-138, Spring Boot
4.1.2), `shoplab-eval-service` (`57f6431`, LAB-136), `shoplab-infra` (`65b52ed`, pin `jdbc` + `R2DBC_URL` de
`retrieval-service`), `shoplab-eval` (`origin/main`), `shoplab-helpdesk` (`10a2e1d`) y el bytecode local de
`r2dbc-proxy` 1.1.7, `r2dbc-pool` 1.0.2, `r2dbc-postgresql` 1.1.3 y `spring-ai-openai` 2.0.2. Lo marcado **A comprobar**
es una hipótesis que la implementación verifica con prueba o medición real antes de apoyarse en ella.

El [patrón de LAB-136](../LAB-136-eval-service-r2dbc/contracts/migration-pattern.md) y lo ya fusionado en
[LAB-138](../LAB-138-retrieval-documents-r2dbc/) se reutilizan sin reinventar (`spring.r2dbc.*`, `scram` 3.3,
`r2dbc-proxy` + `spring-boot-starter-opentelemetry` con OTLP apagado, `R2dbcPersistenceErrors`, `TestDatabaseConfiguration`,
`ReactivePersistenceIntegrationTestBase`). Aquí se recogen únicamente las decisiones propias de LAB-139.

## D-1. Estado de partida tras LAB-138 (`shoplab-retrieval-service` `767a79c`)

- **Ya migrado a R2DBC en LAB-138** (`..infrastructure.out.persistence`, condicional `mode=r2dbc, matchIfMissing=true`):
  `R2dbcKnowledgeBaseAdapter`, `R2dbcDocumentCatalogAdapter`, `R2dbcEmbeddingStoreAdapter` (con `unnest`),
  `R2dbcIndexingLockAdapter`, `R2dbcCatalogChunkStoreAdapter` y `R2dbcDemand`.
- **Pendiente para LAB-139**:
  1. Tres adaptadores JDBC de búsqueda siempre activos en `..infrastructure.out.persistence.jdbc`:
     `JdbcKnowledgeVectorSearchAdapter` (`KnowledgeVectorSearchPort`), `JdbcProductVectorSearchAdapter`
     (`ProductVectorSearchPort`) y `JdbcLexicalSearchAdapter` (`LexicalSearchPort`), junto con `ChunkFilterSql`
     (`MapSqlParameterSource` de `spring-jdbc`) y `VectorLiteral`.
  2. `SpringAiEmbeddingAdapter` (`EmbeddingPort` en `..infrastructure.out.embedding`), único llamador de `BlockingCalls`
     fuera de `..persistence.jdbc..` porque `OpenAiEmbeddingModel` de Spring AI 2.0.2 envuelve el cliente síncrono
     `com.openai.client.OpenAIClient` (verificado en `spring-ai-openai-2.0.2-sources.jar`).
  3. `DatabaseConfig` sigue exponiendo `HikariDataSource`, `JdbcTemplate`, `DataSourceTransactionManager` y
     `TransactionTemplate` en ambos modos, y `application.yml` mantiene `readinessState,r2dbc,db`, porque los tres
     adaptadores de búsqueda aún requerían JDBC en modo `r2dbc`.
  4. **Sin servidor MCP**: `git grep -i mcp` en `shoplab-retrieval-service` `767a79c` devuelve vacío; `specs/LAB-129`
     FR-025 lo excluyó y `docs/mapa-servicios.md` lo lista como pendiente.

## D-2. Adaptadores R2DBC de búsqueda, filtros sin `spring-jdbc` y códec pgvector

- **Decisión**: crear tres adaptadores R2DBC en `com.shoplab.retrieval.infrastructure.out.persistence` (mismo paquete que
  los cinco de LAB-138), anotados con `@Component`, `@DependsOn("moduleSchemaMigrator")` y
  `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`:
  - `R2dbcKnowledgeVectorSearchAdapter` (`KnowledgeVectorSearchPort`): `search(float[], String, int)`,
    `search(float[], String, int, MetadataFilterCriteria)` y `hasChunksFromOtherModels(String)`.
  - `R2dbcProductVectorSearchAdapter` (`ProductVectorSearchPort`): `searchProducts(float[], String, int)` y
    `searchProducts(float[], String, int, MetadataFilterCriteria)`.
  - `R2dbcLexicalSearchAdapter` (`LexicalSearchPort`): `searchKnowledge(...)` y `searchProducts(...)`.
- **Constructor de filtros compartido sin `spring-jdbc`**: crear `R2dbcChunkFilterSql` (paquete-privada en
  `..infrastructure.out.persistence`) que construye predicados con placeholders posicionales (`$1`, `$2`, ...) y una lista
  ordenada de argumentos (`List<Object>`), aplicando exactamente los mismos filtros que `ChunkFilterSql` (ADR-0017 y
  LAB-36):
  - `source_type`: insertado como literal `'KNOWLEDGE'` o `'PRODUCT'` directamente desde el enum `ChunkSourceType`
    (nunca entrada de usuario) en lugar de parámetro enlazado `$n`, garantizando que el planificador de PostgreSQL
    empareje los índices parciales HNSW incluso en planes genéricos de sentencias preparadas.
  - `KNOWLEDGE`: `d.source_type = 'KNOWLEDGE'`, `c.metadata ->> 'topic' = ANY($n)` enlazando `String[]` (reemplaza
    `IN (:topics)` de Spring JDBC), `c.metadata ->> 'type' = $n`.
  - `PRODUCT`: `category` / `category_en` con `lower(replace(COALESCE(...), '_', ' ')) = lower(replace($n, '_', ' '))`,
    `minPrice`/`maxPrice` con `jsonb_typeof(... -> 'reference_price') = 'number'` y cast `::numeric`, `inStock` con
    `jsonb_typeof(... -> 'in_stock') = 'boolean'` y cast `::boolean`.
  - `ChunkFilterSql` y `VectorLiteral` se quedan aislados dentro de `..persistence.jdbc..` para el modo `jdbc` hasta
    LAB-142.
- **Acceso R2DBC (`ConnectionFactory` vs `DatabaseClient`)**: las consultas de búsqueda cancelables se ejecutan vía
  `R2dbcCancellableSearch` sobre `ConnectionFactory.create()` + `Connection.createStatement` (necesario para mantener
  `r2dbc-proxy`, desenvolver `Wrapped` y ejecutar `cancelRequest()`), mientras `hasChunksFromOtherModels` usa
  `DatabaseClient` directamente.
- **Mapeo de filas común**: extraer `R2dbcSearchRowMapper` (paquete-privada en `..infrastructure.out.persistence`) para
  mapear `io.r2dbc.spi.Readable` a `SearchResult` (incluido el formato de título y sección de producto cuando
  `source_type = 'PRODUCT'`) y `ProductSearchResult`, compartido entre las ramas vectorial y léxica sin depender de
  `..persistence.jdbc..`.
- **Tipo `vector` (LAB-133 / ADR-0041)**: todas las consultas vectoriales y la léxica con vector envían
  `io.r2dbc.postgresql.codec.Vector.of(queryVector)` (codificación binaria `FORMAT_BINARY`, sin cast `::public.vector`) y
  validan dimensión `1024` antes de adquirir conexión (`TechnicalException(EMBEDDING_DIMENSION_MISMATCH)`). En la rama
  léxica degradada (`queryVector == null`), se proyecta `CAST(0.0 AS double precision) AS score` sin tocar `c.embedding`.

## D-3. `SET LOCAL` (`hnsw.ef_search`, `hnsw.iterative_scan`, `statement_timeout`) y aislamiento

- **Decisión (confirmada por el coordinador, Q5)**: introducir `RetrievalSearchProperties`
  (`@ConfigurationProperties("shoplab.retrieval.search")`, registrada en `RetrievalEmbeddingConfig`) con
  `hnswEfSearch` (`shoplab.retrieval.search.hnsw-ef-search`, entero validado `1..1000`, valor por defecto `40` = defecto
  de pgvector).
- **Aplicación por transacción (sentencias `SET LOCAL` literales desde valores validados)**:
  - En cada búsqueda vectorial (conocimiento y producto), dentro de la transacción de la consulta:
    - `SET LOCAL hnsw.iterative_scan = relaxed_order`
    - `SET LOCAL hnsw.ef_search = <valor>` (entero validado `1..1000` de `RetrievalSearchProperties`, nunca entrada HTTP)
    - `SET LOCAL statement_timeout = <branchTimeoutMs>` (milisegundos positivos de `RetrievalHybridProperties.branchTimeout()`, ADR-0041)
  - En cada búsqueda léxica, dentro de su transacción:
    - `SET LOCAL statement_timeout = <branchTimeoutMs>`
  - `hasChunksFromOtherModels` es una consulta puntual de comprobación sin HNSW y usa `DatabaseClient` directo.
  - Se descarta `set_config(..., true)` (su segundo argumento es `text`, no aporta ventaja aquí y `SET LOCAL` literal
    cumple exactamente el criterio y la evidencia ya probada en LAB-133).
- **Diferencia declarada en modo `VECTOR` y relación con `HybridSearchExecutor.timed`**:
  - En JDBC actual, el modo `VECTOR` no tenía timeout SQL (solo la rama léxica fijaba `queryTimeout`). Con `SET LOCAL
    statement_timeout = <branchTimeoutMs>` (5 s por defecto), el modo `VECTOR` en R2DBC pasa a fallar con `503`
    (`DATABASE_UNAVAILABLE`) si supera los 5 s (coherente con ADR-0041; diferencia declarada frente a `jdbc`).
  - En modo `HYBRID`, `HybridSearchExecutor.timed` envuelve cada rama con `.timeout(branchTimeout)` desde antes de
    adquirir la conexión, por lo que vence **antes** que `SET LOCAL statement_timeout`: dispara la cancelación en
    PostgreSQL y produce `TimeoutException` (`LEXICAL_TIMEOUT` si falla la léxica), no `DATABASE_UNAVAILABLE`.
- **Prueba de aislamiento sin falso fallo en sesiones nuevas**: tras descartar una conexión por cancelación, una sesión
  PostgreSQL nueva aún no ha cargado la librería `vector`, por lo que `SHOW hnsw.ef_search` lanzaría `unrecognized
  configuration parameter`. Las pruebas sobre pool de tamaño `1` comprueban el aislamiento con un `ef_search` distinto
  de `40` (p. ej. `64`) y leen `current_setting('hnsw.ef_search', true)`, `current_setting('hnsw.iterative_scan', true)`
  y `current_setting('statement_timeout', true)` tras éxito, error y cancelación.

## D-4. Cancelación real en PostgreSQL (`pool → proxy → driver`) y prueba con `pg_stat_activity`

- **Hallazgo verificado en bytecode** (`r2dbc-proxy-1.1.7.RELEASE.jar`, `JdkProxyFactory.wrapConnection`; LAB-134 D-12 y
  LAB-137 D-3):
  - En Spring Boot 4.1.2, el orden real de envoltorios es `PooledConnection` (`r2dbc-pool`) → proxy JDK de `r2dbc-proxy`
    → `PostgresqlConnection` (`r2dbc-postgresql`).
  - Tanto `PooledConnection` como el proxy de `r2dbc-proxy` implementan `io.r2dbc.spi.Wrapped`.
  - Un bucle `while (current instanceof Wrapped<?> wrapped)` (con guarda `next != current`) alcanza
    `PostgresqlConnection`.
- **Decisión (reutilizando LAB-137 D-3)**: encapsular el patrón en un ayudante común `R2dbcCancellableSearch` en
  `..infrastructure.out.persistence`, usado por los tres adaptadores de búsqueda (`R2dbcKnowledgeVectorSearchAdapter`,
  `R2dbcProductVectorSearchAdapter` y `R2dbcLexicalSearchAdapter`):
  1. Adquiere la conexión envuelta con `Mono.usingWhen(Mono.from(connectionFactory.create()), ...)`, de modo que las
     sentencias pasan por `r2dbc-proxy` (manteniendo spans y métricas `r2dbc.query` sin valores de parámetros).
  2. Dentro de `resourceClosure`: `beginTransaction()` → `SET LOCAL` (HNSW + `statement_timeout`) → ejecuta el `SELECT` y
     recolecta filas con `.collectList()`.
  3. Terminación normal (`asyncComplete`): `rollbackTransaction().onErrorComplete().then(Mono.from(conn.close()))` (son
     lecturas: `rollback` cierra `SET LOCAL` y devuelve la conexión sana al pool).
  4. Error (`asyncError`): `rollbackTransaction().onErrorComplete().then(Mono.from(conn.close()).onErrorComplete())`.
  5. Cancelación (`asyncCancel`): desenvuelve hasta `PostgresqlConnection`, ejecuta
     `pg.cancelRequest().timeout(Duration.ofSeconds(2)).onErrorComplete()` (`cancelRequest()` abre una conexión TCP
     nueva: sin timeout, un cuelgue impediría llegar a `pg.close()`), luego
     `pg.close().timeout(Duration.ofSeconds(2)).onErrorComplete()` (cierra la conexión física para eliminar toda carrera
     de que una cancelación tardía alcance a la sentencia siguiente), y por último
     `Mono.from(conn.close()).onErrorComplete()` (el pool valida y destruye/invalida la referencia muerta, devolviendo
     el slot al pool).
  6. La traducción de errores con `R2dbcPersistenceErrors.translate(...)` envuelve por fuera de `Mono.usingWhen`.
- **A comprobar (verificación determinista con `pg_stat_activity`)**:
  1. Que `Wrapped.unwrap()` llega realmente a `PostgresqlConnection` con `r2dbc-pool` + `r2dbc-proxy` activos en el
     contexto completo de Spring Boot de `retrieval-service`, y que el span `r2dbc.query` sigue emitiéndose.
  2. **Cómo verificar la cancelación con `pg_stat_activity` sin azar**: una conexión auxiliar abre una transacción y
     toma `LOCK TABLE retrieval.chunk IN ACCESS EXCLUSIVE MODE` (y en otro caso `retrieval.chunk_lexical`); se lanza la
     búsqueda R2DBC (vectorial o léxica) en paralelo; se espera con Awaitility a que `pg_stat_activity` muestre esa
     consulta activa esperando el bloqueo (`state = 'active'`, `wait_event_type = 'Lock'`, filtrando por la consulta o
     `application_name`); se cancela el suscriptor; y se comprueba con Awaitility (`< 2 s`) que **desaparece de
     `pg_stat_activity` mientras la transacción bloqueante sigue abierta** y que `r2dbc.pool.acquired == 0`.
  3. **Reutilización segura**: sobre un pool acotado (`max-size = 1` o `2`), ejecutar `>= 50` ciclos de cancelar una
     búsqueda retenida o lenta y lanzar enseguida una consulta normal, comprobando que `0` sentencias posteriores resultan
     canceladas y `r2dbc.pool.acquired == 0`.
  4. **Extremo a extremo HTTP**: cortar una petición real `GET /api/knowledge/search` en modo `VECTOR` y en modo `HYBRID`
     con la tabla bloqueada y comprobar que las consultas de la(s) rama(s) desaparecen de `pg_stat_activity` con el
     bloqueo aún puesto.

## D-5. Índices HNSW parciales y `EXPLAIN` (LAB-133 + LAB-36)

- **Índices existentes (`V6`, `V8`)**:
  - `chunk_knowledge_embedding_hnsw_idx`: `ON retrieval.chunk USING hnsw (embedding public.vector_cosine_ops) WHERE source_type = 'KNOWLEDGE' AND embedding IS NOT NULL`.
  - `chunk_product_embedding_hnsw_idx`: `ON retrieval.chunk USING hnsw (embedding public.vector_cosine_ops) WHERE source_type = 'PRODUCT' AND embedding IS NOT NULL`.
  - `chunk_lexical_tsv_gin_idx`: `ON retrieval.chunk_lexical USING gin (content_tsv)`.
- **Hallazgo de LAB-133**: con pocos fragmentos de prueba, PostgreSQL ignora HNSW y elige `Seq Scan` o `Bitmap Index Scan`
  + `Sort`.
- **Decisión**: las pruebas de plan (`R2dbcVectorSearchPlanIntegrationTests`) ejecutan `EXPLAIN (FORMAT TEXT)` sobre el
  SQL real generado por los adaptadores R2DBC (enlazando `Vector.of(...)`) tras `VACUUM ANALYZE retrieval.chunk`:
  - **Vectorial (HNSW)**: dentro de una transacción con `SET LOCAL enable_seqscan = off; SET LOCAL enable_bitmapscan =
    off; SET LOCAL enable_sort = off;`, verificando `Index Scan using chunk_knowledge_embedding_hnsw_idx` (conocimiento
    sin filtros y filtrado) e `Index Scan using chunk_product_embedding_hnsw_idx` (catálogo sin filtros, filtrado y
    `GET /api/knowledge/search?sourceType=PRODUCT` sobre el adaptador de conocimiento).
  - **Léxica (GIN)**: dentro de una transacción con **únicamente `SET LOCAL enable_seqscan = off`** (GIN en PostgreSQL
    no implementa `amgettuple`, solo `Bitmap Index Scan`: apagar `enable_bitmapscan` impediría usar el índice),
    verificando que el plan usa `chunk_lexical_tsv_gin_idx` (y no `chunk_lexical_pkey`).

## D-6. Embeddings reactivos con `WebClient` y retirada de `spring-ai-starter-model-openai` (Q1 del coordinador)

- **Auditoría verificada en `origin/main` (`767a79c`)**:
  - `git grep -E "springframework\.ai|com\.openai|spring-ai"` confirma que **solo** `SpringAiEmbeddingAdapter.java`,
    `SpringAiEmbeddingAdapterTests.java` y `pom.xml` usan Spring AI / `openai-java` (en `ArchitectureTests` solo existe
    el literal de cadena `"org.springframework.ai.."` en una regla de dominio, que no requiere la dependencia).
  - Ninguna otra clase ni autoconfiguración del servicio depende de `spring-ai-starter-model-openai` ni de `spring-ai-bom`.
- **Decisión (Q1 del coordinador)**:
  - Reemplazar `SpringAiEmbeddingAdapter` por `WebClientEmbeddingAdapter` (`EmbeddingPort`) en
    `com.shoplab.retrieval.infrastructure.out.embedding`, apoyado en `OpenAiEmbeddingClientProperties`
    (`@ConfigurationProperties("spring.ai.openai")`, conservando exactamente `base-url`, `api-key`, `timeout` y
    `embedding.model`, sin tocar variables de entorno de `dev` ni compose) y un `WebClient` configurado con:
    - **`maxInMemorySize` explícito y acotado (`16 * 1024 * 1024` = 16 MiB)**, siguiendo el mismo patrón de
      `RetrievalIngestConfig` (`codecs.defaultCodecs().maxInMemorySize(...)`). Motivo crítico: el defecto de Spring
      (256 KiB) falla con `DataBufferLimitException` en lotes reales de 16 chunks (indexado) y 64 productos (catálogo:
      64 × 1 024 floats en JSON ocupan ~800 KiB–1,2 MiB), y como `WebClientEmbeddingAdapter` está activo en ambos modos
      (`jdbc` y `r2dbc`), el pin `jdbc` de `dev` no protege contra ese fallo;
    - `ReactorClientHttpConnector` (`HttpClient.create().responseTimeout(timeout)`) **más** `.timeout(timeout)` en el
      `Mono` como límite total de la operación (no solo tiempo hasta el primer byte);
    - `Authorization: Bearer <api-key>`, `x-shoplab-request-id` leído desde `GatewayHeaders.REQUEST_ID_CONTEXT_KEY`
      (`shoplab.gateway.requestId`, igual que `SpringAiEmbeddingAdapter`, **no** `RequestIdFilter.MDC_KEY`), y
      `traceparent` manual solo cuando `ObjectProvider<Tracer>` sea `NOOP` (mismo criterio que `CatalogConfiguration`
      para no duplicarla con OTel).
  - Paridad completa de comportamiento: lista vacía → `Mono.just(List.of())` sin llamada HTTP; DTOs explícitos (sin
    `Map<String, Object>`) `{model, input, user}` y `{data: [{index, embedding}]}` ordenada por `index`; validación de
    conteo y 1 024 dimensiones (`EMBEDDING_DIMENSION_MISMATCH`); log `WARN` con `status`, `type` y `code` del gateway
    (sin `error.message` ni texto consultado); `error.type == "budget_exceeded"` → `EMBEDDING_BUDGET_EXCEEDED`; HTTP
    `401/403/404/429/5xx` o `WebClientRequestException`/`IOException`/`TimeoutException` → `EMBEDDING_SERVICE_UNAVAILABLE`;
    resto → `EMBEDDING_SERVICE_FAILED`.
  - Retirar `spring-ai-starter-model-openai`, `spring-ai-bom` y `<spring-ai.version>` de
    `shoplab-retrieval-service/pom.xml` tras confirmar con `./mvnw verify` que nada más los usa. Con ello dejan de
    emitirse las observaciones/métricas `gen_ai.*` de Spring AI (verificado con `git grep -i gen_ai` en
    `shoplab-helpdesk/infra/` y `shoplab-infra`: ningún panel ni alerta depende de ellas).
  - **A comprobar**: si al retirar `spring-ai-starter-model-openai` (que arrastraba `openai-java` / `kotlin-reflect`)
    puede retirarse también el permiso `JvmBuiltInsPackageFragmentProvider#findPackage` de
    `HelpdeskBlockHoundIntegration` sin fallos en toda la suite.
  - Registrar una nota breve y datada en `shoplab-helpdesk/docs/adr/0017-embeddings-solo-en-retrieval.md` explicando que
    en LAB-139 (2026-12-29) `EmbeddingPort` en `retrieval-service` pasa de `Spring AI EmbeddingModel` síncrono a
    `WebClient` reactivo contra el mismo endpoint OpenAI-compatible del gateway (sin reescribir el ADR).

## D-7. `DatabaseConfig`, `JdbcPersistenceConfig`, `PersistenceProperties`, ArchUnit y pruebas sin `DataSource` (Q3 y Q4)

- **Alineación exacta con LAB-136 (`shoplab-eval-service` `57f6431` y `migration-pattern.md` §1–§3)**:
  - `PersistenceProperties` (`config/PersistenceProperties.java`, registrada en `RetrievalEmbeddingConfig`): valida
    `shoplab.persistence.mode=jdbc|r2dbc` (defecto `r2dbc`, case-insensitive, falla al arrancar nombrando la propiedad) y
    se registra el modo activo al arrancar.
  - `DatabaseConfig` (`shared/config/DatabaseConfig.java`): `@EnableConfigurationProperties(DataSourceProperties.class)`,
    crea `DriverManagerDataSource` privado sin pool (usando `ObjectProvider<JdbcConnectionDetails>` si existe vía
    `@ServiceConnection` y `DataSourceProperties` en producción), llama a `migrator.migrate()` dentro de
    `moduleSchemaMigrator(...)` y **no expone ningún bean `DataSource`**.
  - `JdbcPersistenceConfig` (`infrastructure/out/persistence/jdbc/JdbcPersistenceConfig.java`):
    `@ConditionalOnProperty(prefix = "shoplab.persistence", name = "mode", havingValue = "jdbc")`, declara
    `HikariDataSource` (usando `ObjectProvider<JdbcConnectionDetails>` + `DataSourceProperties`), `JdbcTemplate`,
    `DataSourceTransactionManager` y `TransactionTemplate`.
  - `application.yml`: `management.endpoint.health.group.readiness.include: readinessState,r2dbc` (sin `db`).
  - Los 3 adaptadores JDBC de búsqueda (`JdbcKnowledgeVectorSearchAdapter`, `JdbcProductVectorSearchAdapter`,
    `JdbcLexicalSearchAdapter`) reciben `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")`.
- **Auditoría exacta de pruebas impactadas al desaparecer `DataSource`/`JdbcTemplate` en modo `r2dbc`**:
  - Añadir `shoplab.persistence.mode=jdbc`: `JdbcFilteredVectorStoreIntegrationTests`,
    `JdbcHybridFilteredIntegrationTests`, `JdbcLexicalSearchAdapterIntegrationTests`.
  - Actualizar `ServiceHttpBehaviourTests`: `$.components.db.status` → `$.components.r2dbc.status`.
  - Pasar siembra/limpieza de `JdbcTemplate` a `DatabaseClient` (o `DriverManagerDataSource` local no-bean donde se
    compare con JDBC o se prueben migraciones):
    - `CatalogFlowIntegrationTests`, `DocumentUploadIntegrationTests`, `EmbeddingFlowIntegrationTests`,
      `IndexingAcrossInstancesIntegrationTest`, `IngestDocumentFlowIntegrationTests`
    - `FlywayBeforePoolIntegrationTests`, `PersistenceModeRollbackIntegrationTests` (`ProductionWiring` afirma
      `context.getBeanNamesForType(DataSource.class).length == 0` y los 8 adaptadores R2DBC; `JdbcMode` afirma los 8
      adaptadores JDBC)
    - `R2dbcCatalogChunkStoreAdapterIntegrationTests`, `R2dbcDocumentCatalogAdapterIntegrationTests`,
      `R2dbcEmbeddingStoreAdapterIntegrationTests`, `R2dbcIndexingLockAdapterIntegrationTests`,
      `R2dbcKnowledgeBaseAdapterIntegrationTests`
    - `BatchVectorWriteComparisonIntegrationTests` (construye un `DriverManagerDataSource` / `HikariDataSource` local con
      `SharedPostgres.instance()` para su `JdbcEmbeddingStoreAdapter`, sin depender de bean `DataSource`)
    - Pruebas de esquema (`schema/RetrievalSchema*IntegrationTests`, `RetrievalMigrationWithoutVectorExtensionTests`):
      revisar si inyectan `JdbcTemplate` y migrarlas a `DatabaseClient` o `DriverManagerDataSource` local.
    - `support/HybridCorpusFixtures.java`: hoy acepta solo `JdbcTemplate`; añadir sobrecarga con `DatabaseClient` (o
      ayudante equivalente) para sembrar y limpiar las pruebas híbridas R2DBC y de paridad sin depender de un bean
      `JdbcTemplate`.
  - **Lección de LAB-138 (incidente `localhost:5432`)**: toda prueba que levante un contexto manual (`SpringApplication`,
    `@SpringBootTest` sin `@ServiceConnection`) pasa `spring.datasource.*` y `spring.r2dbc.*` de
    `SharedPostgres.instance()` explícitamente.
- **ArchUnit (Q3 del coordinador)**:
  - `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(List.of("..infrastructure.out.persistence.jdbc..", "..shared.infrastructure.out.blocking.."), List.of("DatabaseConfig"))` — retirada la exclusión `SpringAiEmbeddingAdapter`.
  - Se conserva la regla que prohíbe a clases fuera de `..infrastructure.out.persistence.jdbc..` depender de ese paquete.
  - Se añade regla prohibiendo `reactor.core.scheduler.Schedulers` en `..infrastructure.out.persistence` (fuera de
    `..jdbc..`) y en `..infrastructure.out.embedding..`.
- **MCP (Q2 del coordinador)**: N/A, sin servidor MCP en `retrieval-service` (LAB-129 FR-025).

## D-8. Comparación de métricas LAB-28 (`recall@k`, `MRR`) — A comprobar

- **Herramienta existente en `shoplab-eval` (verificada en `constants.py`, `search_client.py` y `compare.py`)**:
  - `python -m shoplab_eval retrieval` consulta `GET /api/knowledge/search` y `GET /api/documents` (ADR-0024) y escribe
    `retrieval-summary.csv` y `retrieval-detail.csv` deterministas (sin marcas de tiempo).
  - **Requisito `--kb`**: `constants.py` calcula `REPO_ROOT = Path(__file__).resolve().parents[3]`, que en el repo
    extraído `shoplab-eval` apunta fuera de `shoplab-helpdesk` (donde no existe `data/kb`), por lo que **todos** los
    comandos requieren `--kb ../shoplab-helpdesk/data/kb`.
  - **Detección de degradación silenciosa**: `search_client.py` solo lee `model`, `source` y `score` e ignora
    `degraded`. Por tanto, cada pasada en modo `hybrid` debe comprobar explícitamente en
    `http://localhost:8082/actuator/prometheus` que `retrieval_search_hybrid_degraded_total` no existe o es `0` (cualquier
    incremento invalida la pasada).
  - **`compare` no aplica a `retrieval`**: verificado en `compare.py` que `shoplab-eval compare` solo lee
    `quality-summary.csv` (LAB-85). La comparación de `retrieval` se hace directamente sobre `retrieval-summary.csv` y
    un `diff` de `retrieval-detail.csv` (ambos deterministas).
  - **Cobertura del cambio de cliente de embeddings**: como `WebClientEmbeddingAdapter` está activo en ambos modos
    (`jdbc` y `r2dbc`) de la nueva imagen, comparar solo `jdbc` vs `r2dbc` de la nueva imagen no mide el cambio desde
    `SpringAiEmbeddingAdapter`. Por eso se ejecuta también una pasada baseline con la imagen anterior (`v0.5.1` o la
    release de LAB-138, antes de LAB-139) sobre el mismo volumen indexado — o se verifica igualdad bit a bit de los
    vectores devueltos frente a Ollama/LiteLLM.
- **Procedimiento de comparación en el mismo PR (`validation.md`)**:
  1. Verificar los 24 documentos de `data/kb` en estado `INDEXED` con `bge-m3` sobre el volumen de `postgres` (sin
     reindexar entre pasadas).
  2. Ejecutar las cuatro mediciones (`golden.jsonl` en `vector` y `hybrid`, y `golden-lexical.jsonl --focused` en
     `vector` y `hybrid`) con `--kb ../shoplab-helpdesk/data/kb --k 1,3,5 --depth 50 --no-save` en:
     - **Baseline anterior** (imagen previa a LAB-139 en `jdbc` con `SpringAiEmbeddingAdapter`);
     - **Nueva release en `jdbc`** (`SHOPLAB_RETRIEVAL_PERSISTENCE_MODE=jdbc`);
     - **Nueva release en `r2dbc`** (`SHOPLAB_RETRIEVAL_PERSISTENCE_MODE=r2dbc`).
  3. Confirmar `retrieval_search_hybrid_degraded_total == 0` en cada pasada `hybrid`, ejecutar `diff` entre los
     `retrieval-detail.csv` y registrar las tablas (`hit@1/3/5`, `recall@1/3/5`, `MRR`, `delta >= 0.0000`), comandos y
     fecha en `specs/LAB-139-retrieval-search-r2dbc/validation.md` en el mismo PR de `shoplab-helpdesk`.
- **Entornos y merge (Q4 del coordinador)**:
  - `shoplab-infra` (`65b52ed`) ya fija `SHOPLAB_PERSISTENCE_MODE=jdbc` y `R2DBC_URL` para `retrieval-service`: **no hay
    PR en `shoplab-infra`**.
  - **Versión de release y coordinación con LAB-138**: el último tag publicado de `shoplab-retrieval-service` es `v0.5.1`
    (LAB-138 aún no ha cortado release en GitHub), por lo que LAB-139 puede salir en `v0.6.0` o `v0.7.0` según el orden
    de release-please. Antes de editar `shoplab-helpdesk/infra/docker-compose.yml` en T021, comprobar si el PR de cierre
    de LAB-138 ya añadió `R2DBC_URL`.
  - Orden de merge de implementación: `1) shoplab-retrieval-service (+ release)` → `2) shoplab-helpdesk` (`compose`, nota
    datada en `docs/adr/0017-embeddings-solo-en-retrieval.md`, `validation.md` con métricas LAB-28 y cierre de `tasks.md`).
  - Verificación de entorno: `make up-all` (compose local en `r2dbc` con Ollama y `bge-m3`) y `make up` (clúster en
    `jdbc` hasta LAB-142), sin pasadas extra.
