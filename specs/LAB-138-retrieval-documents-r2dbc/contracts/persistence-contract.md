# Contrato de persistencia, puertos y configuración: LAB-138

Este contrato define las fronteras internas y de configuración introducidas por LAB-138 en `shoplab-retrieval-service`,
`shoplab-infra` y `shoplab-helpdesk`. **No cambia ningún contrato HTTP, DTO REST, esquema OpenAPI ni `shoplab-contracts`.**

## 1. Contratos HTTP preservados sin cambios

| Endpoint | Caso de uso | Contrato esperado |
| --- | --- | --- |
| `POST /api/documents` | `IngestDocumentUseCase` -> `KnowledgeBasePort` | `201 Created` (nuevo) o `200 OK` (reemplazado), `DocumentUploadResponse`; errores `413`, `415`, `422`, `502`, `503` con códigos `SLHD_*` sin cambios |
| `GET /api/documents` | `ListDocumentsUseCase` -> `DocumentCatalogPort` | `200 OK`, flujo `DocumentSummaryResponse` ordenado por `updated_at DESC, id`, solo conocimiento (pantalla LAB-25) |
| `POST /api/knowledge/catalog/sync` | `SyncCatalogUseCase` -> `CatalogChunkStorePort`, `IndexingLockPort` | `202 Accepted` (`CatalogSyncStatusResponse`), `409 Conflict` (`SLHD_RETR_00012`) si hay corrida activa, `422` (`SLHD_RETR_00013`) si `maxProducts < 1` |
| `GET /api/knowledge/catalog/sync/status` | `GetCatalogSyncStatusUseCase` -> `CatalogChunkStorePort`, `IndexingLockPort` | `200 OK`, reconciliando huérfanas `RUNNING` cuando expira `catalog_sync` |
| `GET /api/knowledge/search` y `GET /api/knowledge/products/search` | `SearchChunksUseCase`, `SearchProductsUseCase` | Sin cambios; continúan respaldados por JDBC hasta LAB-139 |

## 2. Separación de puertos de salida (`application/port/out`) y frontera LAB-138 / LAB-139

| Puerto | Métodos | Implementación `mode=r2dbc` (defecto) | Implementación `mode=jdbc` (vuelta atrás) | Alcance |
| --- | --- | --- | --- | --- |
| `KnowledgeBasePort` | `replaceDocument` | `R2dbcKnowledgeBaseAdapter` (`..persistence`) | `JdbcKnowledgeBaseAdapter` (`..persistence.jdbc`) | LAB-138 |
| `DocumentCatalogPort` | `listDocuments` | `R2dbcDocumentCatalogAdapter` (`..persistence`) | `JdbcDocumentCatalogAdapter` (`..persistence.jdbc`) | LAB-138 |
| `EmbeddingStorePort` | `findDocuments`, `saveEmbeddings`, `markFailed` | `R2dbcEmbeddingStoreAdapter` (`..persistence`) | `JdbcEmbeddingStoreAdapter` (`..persistence.jdbc`) | LAB-138 |
| `IndexingLockPort` | `tryAcquire`, `renew`, `release`, `isHeld` | `R2dbcIndexingLockAdapter` (`..persistence`) | `JdbcIndexingLockAdapter` (`..persistence.jdbc`) | LAB-138 |
| `CatalogChunkStorePort` | `findCatalogDocumentId`, `findExistingHashes`, `touchSyncRunId`, `upsertProductChunks`, `deleteStaleProducts`, `*SyncRun*`, `reconcileOrphanRunningRuns` | `R2dbcCatalogChunkStoreAdapter` (`..persistence`) | `JdbcCatalogChunkStoreAdapter` (`..persistence.jdbc`) | LAB-138 |
| `KnowledgeVectorSearchPort` *(extraído)* | `search(...)`, `hasChunksFromOtherModels` | `JdbcKnowledgeVectorSearchAdapter` (`..persistence.jdbc`, siempre activo hasta LAB-139) | `JdbcKnowledgeVectorSearchAdapter` (`..persistence.jdbc`) | LAB-139 |
| `ProductVectorSearchPort` *(extraído)* | `searchProducts(...)` | `JdbcProductVectorSearchAdapter` (`..persistence.jdbc`, siempre activo hasta LAB-139) | `JdbcProductVectorSearchAdapter` (`..persistence.jdbc`) | LAB-139 |
| `LexicalSearchPort` | `searchKnowledge`, `searchProducts` | `JdbcLexicalSearchAdapter` (`..persistence.jdbc`, siempre activo hasta LAB-139) | `JdbcLexicalSearchAdapter` (`..persistence.jdbc`) | LAB-139 |

**Herencia explícita para LAB-139**: en LAB-139 los tres adaptadores JDBC de búsqueda pasarán a condicionales
(`@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")`) al añadirse sus homólogos R2DBC,
y además LAB-139 absorberá `ChunkFilterSql` (`spring-jdbc`) y `SpringAiEmbeddingAdapter` (`BlockingCalls`) para poder
retirar `BlockingCalls` al terminar la convivencia.

## 3. Contrato de los adaptadores R2DBC

1. **Sin `BlockingCalls` ni `.block()`**: todos los adaptadores en `com.shoplab.retrieval.infrastructure.out.persistence`
   son reactivos de extremo a extremo. `R2dbcIndexingLockAdapter` implementa `SmartLifecycle` (`isRunning() == true` tras
   `start()`, `stop(Runnable)` asíncrono con fase `Integer.MAX_VALUE - 100` y timeout `5s`, sin `.block()`) y conserva
   el constructor público con `Duration lease` (con `CatalogProperties.lockTtl` sin cablear).
2. **Transacciones y liberación temprana de conexiones**:
   - `R2dbcKnowledgeBaseAdapter.replaceDocument`, `R2dbcEmbeddingStoreAdapter.saveEmbeddings` y
     `R2dbcCatalogChunkStoreAdapter.upsertProductChunks` usan `TransactionalOperator` explícito. Las transacciones de
     `saveEmbeddings` nunca engloban llamadas a `EmbeddingPort`.
   - `R2dbcEmbeddingStoreAdapter.findDocuments` materializa cabeceras con `collectList()` antes de `concatMap`, y
     `R2dbcDocumentCatalogAdapter.listDocuments` materializa filas con `collectList()` antes de emitir el `Flux`,
     evitando retener conexiones del pool durante llamadas lentas al modelo o consumidores HTTP lentos.
3. **Lotes, nulos y pgvector**:
   - Chunks de conocimiento y de producto: lotes escritos con `Connection.createStatement(sql)` + `Statement.bind(...)` +
     `Statement.add()` (llamando a `add()` entre filas `i > 0`, nunca tras la última) mediante `DatabaseClient.inConnection`
     / `inConnectionMany`. Vectores de `saveEmbeddings`: una sola sentencia `UPDATE ... FROM unnest($1::uuid[], $2::vector[])`
     por sublote (`UUID[]` y `Vector[]` binarios) con comprobación `rowsUpdated == tamaño del sublote`.
   - Tamaño máximo de sublote: `500` para chunks de conocimiento (inserción y actualización de vectores), `200` para
     chunks de producto.
   - En `R2dbcKnowledgeBaseAdapter`, `topic`, `docType` (`type`) y `chunk.section()` se enlazan con
     `bindNull(idx, String.class)` cuando son nulos para que `jsonb_strip_nulls` conserve el mismo `jsonb` que JDBC.
   - Vectores enlazados con `io.r2dbc.postgresql.codec.Vector.of(float[])` (`FORMAT_BINARY`, sin `::public.vector`,
     evitando ambigüedad con `real[]`); dimensión validada (`1024`) antes de abrir transacción
     (`TechnicalException(EMBEDDING_DIMENSION_MISMATCH)`).
   - Rendimiento de lote de 500 chunks (`saveEmbeddings` completo frente a `new JdbcEmbeddingStoreAdapter(jdbcTemplate, transactionTemplate)`):
     CI exige `mediana R2DBC <= 1,25 × mediana JDBC` (`>= 5` muestras tras calentar; la prueba usa 7) y `validation.md`
     registra la evidencia local estricta `mediana R2DBC <= mediana JDBC` (`>= 7` iteraciones). Con `Statement.add()` por
     fila R2DBC medía ≈ 1,7× JDBC; por decisión del usuario del 29-12-2026 los vectores se escriben con `unnest`
     (≈ 0,4–0,5× JDBC) y el criterio de Jira pasa de «`Statement.add()`/`bind` por fila» a «igual o menos tiempo que JDBC».
4. **Traducción de errores**: todo `DataAccessException`, `R2dbcException` o `TransactionException` se traduce a
   `TechnicalException(ResponseCodeEnum.DATABASE_UNAVAILABLE, cause)`; nunca se importa ni devuelve `ResponseEntity`.
5. **Contrapresión del catálogo (`SyncCatalogUseCase`)**:
   - Flujo `Flux` basado en `expand` sobre `SyncProgress`: no invoca `fetchPage(N + 1)` hasta completar la escritura de
     la página `N`.
   - Renovación del arriendo `catalog_sync` antes de cada página y antes de cada lote de 64 embeddings.

## 4. Contrato de configuración y entornos

| Propiedad / Variable | Valor por defecto | `shoplab-infra` (`dev` / `make up`) | `shoplab-helpdesk/infra/docker-compose.yml` (`make up-all`) |
| --- | --- | --- | --- |
| `shoplab.persistence.mode` / `SHOPLAB_PERSISTENCE_MODE` | `r2dbc` | **`jdbc`** (fijado antes de publicar la release, ADR-0041; `make up` sigue en `jdbc` hasta LAB-142) | `r2dbc` (por defecto; sobrescribible con `SHOPLAB_RETRIEVAL_PERSISTENCE_MODE`) |
| `spring.r2dbc.url` / `R2DBC_URL` | `r2dbc:postgresql://localhost:5432/retrieval` | `r2dbc:postgresql://postgres:5432/retrieval` (ya en `main`, LAB-134) | `r2dbc:postgresql://postgres:5432/retrieval` (añadido en el **mismo commit** que el bump de `RETRIEVAL_IMAGE`) |
| `spring.r2dbc.properties.schema` | `retrieval,public` | heredado | heredado |
| `spring.r2dbc.pool.*` | `initial-size: 2`, `max-size: 10`, `max-idle-time: 10m`, `max-acquire-time: 5s`, `validation-query: SELECT 1` | heredado / ajustable por env | heredado |
| `management.endpoint.health.group.readiness.include` | `readinessState,r2dbc,db` (convivencia) | heredado (`r2dbc` también debe conectar en `dev` en modo `jdbc`) | heredado |
| `management.otlp.metrics.export.enabled` | `false` (métricas OTLP apagadas; las trazas solo se exportan si se configura un endpoint OTLP, que ningún entorno define) | heredado | heredado |

**Cableado de `DatabaseConfig`**: lleva su propio `@EnableConfigurationProperties(DataSourceProperties.class)` e inyecta
`ObjectProvider<JdbcConnectionDetails>` para arrancar en producción sin `DataSourceAutoConfiguration` (que se desactiva
al existir `ConnectionFactory`).

## 5. Contrato de guardias de arquitectura, observabilidad y pruebas (LAB-135)

- **BlockHound**: cero excepciones JDBC y cero comodines; `HelpdeskBlockHoundIntegration` solo contiene los dos permisos
  no JDBC ya existentes más `sun.security.provider.NativePRNG$RandomIO#implNextBytes` (LAB-135, SCRAM en Linux; sin
  ampliar el permiso ni introducir `UUID.randomUUID()` en rutas reactivas).
- **ArchUnit**:
  1. `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(List.of("..infrastructure.out.persistence.jdbc..", "..shared.infrastructure.out.blocking.."), List.of("DatabaseConfig", "SpringAiEmbeddingAdapter"))`
     (pasa a `noJdbcOutsideFlyway()` sin argumentos únicamente tras LAB-139 y la retirada del modo `jdbc`).
  2. Regla propia: ninguna clase fuera de `..infrastructure.out.persistence.jdbc..` puede depender de
     `..infrastructure.out.persistence.jdbc..`.
- **Observabilidad y correlación**: spans `query` de `r2dbc-proxy` verificados con `InMemorySpanExporter`, una única cabecera
  `traceparent` hacia `catalog-service` (sin duplicación con el filtro manual) y `requestId` presente en el MDC tras
  operaciones R2DBC.
