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
| `KnowledgeVectorSearchPort` *(extraído)* | `search(...)`, `hasChunksFromOtherModels` | `JdbcKnowledgeVectorSearchAdapter` (`..persistence.jdbc`) | `JdbcKnowledgeVectorSearchAdapter` (`..persistence.jdbc`) | LAB-139 |
| `ProductVectorSearchPort` *(extraído)* | `searchProducts(...)` | `JdbcProductVectorSearchAdapter` (`..persistence.jdbc`) | `JdbcProductVectorSearchAdapter` (`..persistence.jdbc`) | LAB-139 |
| `LexicalSearchPort` | `searchKnowledge`, `searchProducts` | `JdbcLexicalSearchAdapter` (`..persistence.jdbc`) | `JdbcLexicalSearchAdapter` (`..persistence.jdbc`) | LAB-139 |

## 3. Contrato de los adaptadores R2DBC

1. **Sin `BlockingCalls` ni `.block()`**: todos los adaptadores en `com.shoplab.retrieval.infrastructure.out.persistence`
   son reactivos de extremo a extremo. La liberación de arriendos al apagar en `R2dbcIndexingLockAdapter` usa
   `SmartLifecycle.stop(Runnable)` asíncrono.
2. **Transacciones**: `R2dbcKnowledgeBaseAdapter.replaceDocument`, `R2dbcEmbeddingStoreAdapter.saveEmbeddings` y
   `R2dbcCatalogChunkStoreAdapter.upsertProductChunks` usan `TransactionalOperator` explícito. Las transacciones de
   `saveEmbeddings` nunca engloban llamadas a `EmbeddingPort`.
3. **Lotes y pgvector**:
   - Lotes escritos con `Connection.createStatement(sql)` + `Statement.bind(...)` + `Statement.add()` (llamando a `add()`
     entre filas, nunca tras la última) mediante `DatabaseClient.inConnection` / `inConnectionMany`.
   - Tamaño máximo de sublote: `500` para chunks de conocimiento (inserción y actualización de vectores), `200` para
     chunks de producto.
   - Vectores enlazados con `io.r2dbc.postgresql.codec.Vector.of(float[])` (`FORMAT_BINARY`, sin `::public.vector`);
     dimensión validada (`1024`) antes de abrir transacción (`TechnicalException(EMBEDDING_DIMENSION_MISMATCH)`).
4. **Traducción de errores**: todo `DataAccessException`, `R2dbcException` o `TransactionException` se traduce a
   `TechnicalException(ResponseCodeEnum.DATABASE_UNAVAILABLE, cause)`; nunca se importa ni devuelve `ResponseEntity`.
5. **Contrapresión del catálogo (`SyncCatalogUseCase`)**:
   - Flujo `Flux` paginado con `prefetch = 1` / `concatMap(..., 1)`: no pide la página `N+1` hasta completar la escritura
     de la página `N`.
   - Renovación del arriendo `catalog_sync` antes de cada página y antes de cada lote de embeddings.

## 4. Contrato de configuración y entornos

| Propiedad / Variable | Valor por defecto | `shoplab-infra` (`dev`) | `shoplab-helpdesk/infra/docker-compose.yml` (local) |
| --- | --- | --- | --- |
| `shoplab.persistence.mode` / `SHOPLAB_PERSISTENCE_MODE` | `r2dbc` | **`jdbc`** (fijado antes de publicar la release, ADR-0041) | `r2dbc` (por defecto; sobrescribible con `SHOPLAB_RETRIEVAL_PERSISTENCE_MODE`) |
| `spring.r2dbc.url` / `R2DBC_URL` | `r2dbc:postgresql://localhost:5432/retrieval` | `r2dbc:postgresql://postgres:5432/retrieval` (ya en `main`, LAB-134) | `r2dbc:postgresql://postgres:5432/retrieval` (añadido en LAB-138) |
| `spring.r2dbc.properties.schema` | `retrieval,public` | heredado | heredado |
| `spring.r2dbc.pool.*` | `initial-size: 2`, `max-size: 10`, `max-idle-time: 10m`, `max-acquire-time: 5s`, `validation-query: SELECT 1` | heredado / ajustable por env | heredado |
| `management.endpoint.health.group.readiness.include` | `readinessState,r2dbc,db` (convivencia) | heredado | heredado |
| `management.otlp.metrics.export.enabled` | `false` (trazas OTLP sin endpoint -> apagadas) | heredado | heredado |

## 5. Contrato de guardias de arquitectura y pruebas (LAB-135)

- **BlockHound**: cero excepciones JDBC y cero comodines; `HelpdeskBlockHoundIntegration` solo contiene los dos permisos
  no JDBC ya existentes más `sun.security.provider.NativePRNG$RandomIO#implNextBytes` (LAB-135, SCRAM en Linux).
- **ArchUnit**: `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(List.of("..infrastructure.out.persistence.jdbc..", "..shared.infrastructure.out.blocking.."), List.of("DatabaseConfig", "SpringAiEmbeddingAdapter"))`.
  Pasa a `noJdbcOutsideFlyway()` sin argumentos únicamente tras LAB-139 y la retirada del modo `jdbc`.
